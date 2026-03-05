import io
import os
import uuid
import yaml
import time
import logging
from typing import Optional, Dict, Any, Tuple, List

import requests
import trimesh

from ...common.schemas import PartManifest, Feature, Tolerance

# -------- logging --------
log = logging.getLogger("vfaas")
if not log.handlers:
    h = logging.StreamHandler()
    fmt = logging.Formatter("[%(levelname)s] %(message)s")
    h.setFormatter(fmt)
    log.addHandler(h)
log.setLevel(logging.INFO)

# -------- config --------
GEOM_SVC_URL = os.environ.get("VFASS_STEP_URL", "http://localhost:9000/analyze")
STOCK_CFG_PATH = os.environ.get("STOCK_CFG_PATH", "config/stock.yaml")

# simple material density table (g/cm^3)
_MATERIAL_DENSITY: Dict[str, float] = {
    # Aluminum
    "Al6061": 2.70,
    "Al7075": 2.81,
    # Stainless Steel
    "SS304": 8.00,
    "SS316": 8.03,
    "303SS": 8.03,
    # Titanium
    "Ti6Al4V": 4.43,
    # Brass
    "Brass": 8.50,
    # Ductile Iron
    "DuctileIron_65-45-12": 7.10,
    # Syntactic Foam (representative midpoint — use density_override for exact grade)
    "SyntacticFoam_LD": 0.42,
    "SyntacticFoam_MD": 0.52,
    "SyntacticFoam_HD": 0.65,
}

# -------- helpers --------
def _infer_material_class(material: str) -> str:
    mat_lower = material.lower()
    if "foam" in mat_lower or "syntactic" in mat_lower:
        return "foam"
    return "metal"

def _infer_part_category(material_class: str, part_category: Optional[str] = None) -> str:
    if part_category:
        return part_category
    if material_class == "foam":
        return "foam_structure"
    return "general_cnc"

def _mass_from_volume_mm3(volume_mm3: float, material: str, density_override: Optional[float] = None) -> float:
    """Compute mass (kg) from volume (mm^3) and a rough density lookup (g/cm^3)."""
    cm3 = max(volume_mm3, 0.0) / 1000.0  # mm^3 -> cm^3
    if density_override and density_override > 0:
        density = density_override
    else:
        density = _MATERIAL_DENSITY.get(material, _MATERIAL_DENSITY["Al6061"])
    grams = cm3 * density
    return grams / 1000.0  # kg

def _load_stock_cfg(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        log.warning(f"stock config not loaded ({path}): {e}")
        return {}

def _pick_stock_block(bx: float, by: float, bz: float, cfg_path: str = STOCK_CFG_PATH) -> Tuple[List[float], float]:
    """
    Choose the smallest stock block that fits the bbox with clearance.
    Sort dims for fit test, then return as XYZ-ish (largest first).
    """
    cfg = _load_stock_cfg(cfg_path)
    clr = float(cfg.get("clearance_mm") or 0.0)
    need = sorted([bx + 2 * clr, by + 2 * clr, bz + 2 * clr])
    best = None

    for dims in (cfg.get("blocks") or []):
        blk = sorted([float(dims[0]), float(dims[1]), float(dims[2])])
        if all(need[i] <= blk[i] for i in range(3)):
            if best is None or (blk[0] * blk[1] * blk[2] < best[0] * best[1] * best[2]):
                best = blk

    # fallback: use bbox+clearance (unsorted)
    if not best:
        best = need

    # return largest→smallest to roughly align axes
    best = list(sorted(best, reverse=True))
    return best, best[0] * best[1] * best[2]

def _parse_mesh_like(
    customer_id: str, material: str, file_bytes: bytes, file_type_hint: Optional[str],
    density_override: Optional[float] = None, material_class: Optional[str] = None,
    part_category: Optional[str] = None,
) -> Optional[PartManifest]:
    """Parse mesh formats (STL/OBJ) with trimesh."""
    mc = material_class or _infer_material_class(material)
    pc = _infer_part_category(mc, part_category)
    try:
        mesh = trimesh.load(io.BytesIO(file_bytes), file_type=file_type_hint)
        if mesh.is_empty:
            log.warning("trimesh: empty mesh")
            return None

        # Axis-aligned bbox
        ext = mesh.bounding_box.extents
        bbox = (float(ext[0]), float(ext[1]), float(ext[2]))

        # Volume (prefer watertight; else convex hull)
        if mesh.is_watertight and mesh.volume and mesh.volume > 0:
            part_vol = float(mesh.volume)
        else:
            part_vol = float(mesh.convex_hull.volume)

        convex_vol = float(mesh.convex_hull.volume)
        mass = _mass_from_volume_mm3(part_vol, material, density_override=density_override)

        # Real stock selection (with clearance/cfg)
        bx, by, bz = float(bbox[0]), float(bbox[1]), float(bbox[2])
        block_dims, block_vol = _pick_stock_block(bx, by, bz)

        return PartManifest(
            part_id=str(uuid.uuid4()),
            customer_id=customer_id,
            material=material,
            bbox_mm=[bx, by, bz],
            mass_est_kg=mass,
            features=[],  # feature extraction later for meshes
            tolerances=[],
            block_dims_mm=block_dims,
            block_volume_mm3=block_vol,
            part_volume_mm3=part_vol,
            convex_hull_volume_mm3=convex_vol,
            shrinkwrap_volume_mm3=0.0,  # placeholder
            surface_area_mm2=0.0,        # not computed for mesh path (optional)
            density_override_g_cm3=density_override,
            material_class=mc,
            part_category=pc,
        )
    except Exception as e:
        log.exception(f"trimesh parse failed: {e}")
        return None

# -------- main entry --------
def parse_cad(
    customer_id: str, material: str, filename: str, file_bytes: bytes,
    density_override: Optional[float] = None, material_class: Optional[str] = None,
    part_category: Optional[str] = None,
) -> PartManifest:
    """
    Unified CAD ingest:
      - STEP/STP via microservice (OpenCascade) -> bbox + volume + convex hull + surface area + holes
      - STL/OBJ via trimesh
      - fallback stub (keeps pipeline alive)
    """
    mc = material_class or _infer_material_class(material)
    pc = _infer_part_category(mc, part_category)
    name = (filename or "").lower()
    log.info(f"parse_cad: filename={filename!r}, bytes={len(file_bytes)}, material_class={mc}")

    # --- STEP path via microservice with small retry/backoff ---
    if name.endswith(".step") or name.endswith(".stp"):
        log.info("parse_cad: using STEP microservice")
        try:
            files = {"file": (filename, io.BytesIO(file_bytes), "application/octet-stream")}
            backoffs = [0.0, 0.3, 0.6]  # seconds
            last_err = None
            for delay in backoffs:
                if delay:
                    time.sleep(delay)
                try:
                    r = requests.post(GEOM_SVC_URL, files=files, timeout=20)
                    r.raise_for_status()
                    g: Dict[str, Any] = r.json() if r.content else {}

                    bbox = g.get("bbox_mm") or [0.0, 0.0, 0.0]
                    pv = float(g.get("part_volume_mm3") or 0.0)
                    convex_vol = float(g.get("convex_hull_volume_mm3") or pv)
                    surface_area = float(g.get("surface_area_mm2") or 0.0)

                    bx, by, bz = float(bbox[0]), float(bbox[1]), float(bbox[2])
                    mass = _mass_from_volume_mm3(pv, material, density_override=density_override)

                    # holes → features[]
                    holes = g.get("holes") or []
                    features: List[Feature] = []
                    for h in holes:
                        try:
                            d = float(h.get("diameter_mm", 0.0))
                            L = float(h.get("depth_mm", 0.0))
                            if d > 0 and L > 0:
                                features.append(Feature(type="hole", params={"diameter_mm": d, "depth_mm": L}))
                        except Exception:
                            pass

                    # stock selection
                    block_dims, block_vol = _pick_stock_block(bx, by, bz)

                    return PartManifest(
                        part_id=str(uuid.uuid4()),
                        customer_id=customer_id,
                        material=material,
                        bbox_mm=[bx, by, bz],
                        mass_est_kg=mass,
                        features=features,
                        tolerances=[],
                        block_dims_mm=block_dims,
                        block_volume_mm3=block_vol,
                        part_volume_mm3=pv,
                        convex_hull_volume_mm3=convex_vol,
                        shrinkwrap_volume_mm3=0.0,     # approximated downstream via alpha if needed
                        surface_area_mm2=surface_area,  # optional schema field
                        density_override_g_cm3=density_override,
                        material_class=mc,
                        part_category=pc,
                    )
                except Exception as e:
                    last_err = e
                    log.warning(f"STEP call attempt failed; will retry if possible: {e}")
            log.error(f"STEP microservice call failed after retries: {last_err}")
        except Exception as e:
            log.exception(f"STEP microservice wrapper failed: {e}")
        # fall through to mesh handlers / stub

    # --- STL/OBJ via trimesh ---
    if name.endswith(".stl"):
        log.info("parse_cad: using STL handler")
        part = _parse_mesh_like(customer_id, material, file_bytes, "stl",
                               density_override=density_override, material_class=mc,
                               part_category=pc)
        if part:
            return part

    if name.endswith(".obj"):
        log.info("parse_cad: using OBJ handler")
        part = _parse_mesh_like(customer_id, material, file_bytes, "obj",
                               density_override=density_override, material_class=mc,
                               part_category=pc)
        if part:
            return part

    # --- Final fallback stub (ensures pipeline never breaks) ---
    log.info("parse_cad: using STUB fallback")
    return PartManifest(
        part_id=str(uuid.uuid4()),
        customer_id=customer_id,
        material=material,
        bbox_mm=[120.0, 80.0, 30.0],
        mass_est_kg=1.2,
        features=[Feature(type="hole", params={"diameter_mm": 8.0, "depth_mm": 20.0})],
        tolerances=[Tolerance(type="flatness", value=0.05)],
        block_dims_mm=[120.0, 80.0, 30.0],
        block_volume_mm3=120.0 * 80.0 * 30.0,
        part_volume_mm3=25000.0,
        convex_hull_volume_mm3=25000.0,
        shrinkwrap_volume_mm3=0.0,
        surface_area_mm2=0.0,
        density_override_g_cm3=density_override,
        material_class=mc,
        part_category=pc,
    )

import os, yaml
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Dict, List

from simpleeval import EvalWithCompoundTypes

_RULES_CACHE: Dict[str, Dict[str, Any]] = {}  # path -> {"mtime":float, "data":dict}

def load_rules(path: str) -> Dict[str, Any]:
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = 0.0
    cached = _RULES_CACHE.get(path)
    if not cached or cached["mtime"] != mtime:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        _RULES_CACHE[path] = {"mtime": mtime, "data": data}
    return _RULES_CACHE[path]["data"]


@dataclass
class RuleContext:
    # flattened variables available to rule expressions
    bbox_x: float
    bbox_y: float
    bbox_z: float
    bbox_max: float
    bbox_min: float
    volume: float
    block_volume: float
    fill_ratio: float
    mass_kg: float
    material: str
    material_class: str
    part_category: str
    feature_counts: Dict[str, int]
    holes: List[Dict[str, float]]

def build_context(part) -> RuleContext:
    bbox = part.bbox_mm or [0,0,0]
    bx, by, bz = float(bbox[0]), float(bbox[1]), float(bbox[2])
    block_vol = float(part.block_volume_mm3 or 0.0)
    vol = float(part.part_volume_mm3 or 0.0)
    fill = (vol / block_vol) if block_vol > 0 else 1.0

    # Normalize features for rule access
    feature_counts: Dict[str, int] = {}
    holes: List[Dict[str, float]] = []
    for f in (part.features or []):
        feature_counts[f.type] = feature_counts.get(f.type, 0) + 1
        if f.type == "hole":
            holes.append({
                "diameter_mm": float(f.params.get("diameter_mm", 0.0)),
                "depth_mm": float(f.params.get("depth_mm", 0.0)),
            })

    return RuleContext(
        bbox_x=bx, bbox_y=by, bbox_z=bz,
        bbox_max=max(bx, by, bz), bbox_min=min(bx, by, bz),
        volume=vol, block_volume=block_vol, fill_ratio=fill,
        mass_kg=float(part.mass_est_kg or 0.0),
        material=str(part.material or "Unknown"),
        material_class=str(getattr(part, "material_class", "metal")),
        part_category=str(getattr(part, "part_category", "general_cnc")),
        feature_counts=feature_counts,
        holes=holes,
    )

_SAFE_FUNCS = {"len": len, "max": max, "min": min, "abs": abs}

def _safe_eval(expr: str, scope: Dict[str, Any]) -> bool:
    """AST-sandboxed expression evaluator (simpleeval). No imports/lambdas/exec."""
    evaluator = EvalWithCompoundTypes(names=scope, functions=_SAFE_FUNCS)
    return bool(evaluator.eval(expr))

def evaluate_rules(part, rules_doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    globs_raw = rules_doc.get("globals", {}) or {}
    globs = SimpleNamespace(**globs_raw)
    checks = rules_doc.get("checks", []) or []
    ctx = build_context(part)

    # Base scope exposed to rule expressions
    scope = {
        "globals": globs,
        "bbox_x": ctx.bbox_x, "bbox_y": ctx.bbox_y, "bbox_z": ctx.bbox_z,
        "bbox_max": ctx.bbox_max, "bbox_min": ctx.bbox_min,
        "volume": ctx.volume, "block_volume": ctx.block_volume,
        "fill_ratio": ctx.fill_ratio, "mass_kg": ctx.mass_kg,
        "material": ctx.material, "material_class": ctx.material_class,
        "part_category": ctx.part_category,
        "feature_counts": ctx.feature_counts,
        "holes": ctx.holes,
    }

    findings: List[Dict[str, Any]] = []

    for c in checks:
        rid = c.get("id")
        severity = c.get("severity", "low")
        msg = c.get("message", "")
        sug = c.get("suggestion", "")

        # per-item loop (e.g., holes)
        if "for_each" in c and "when_each" in c:
            iterable_name = c["for_each"]
            items = scope.get(iterable_name, [])
            for item in items:
                local_scope = scope.copy()
                local_scope["item"] = SimpleNamespace(**item) if isinstance(item, dict) else item
                try:
                    if _safe_eval(c["when_each"], local_scope):
                        findings.append({
                            "code": rid, "severity": severity,
                            "message": msg, "suggestion": sug
                        })
                except Exception:
                    continue
            continue

        # single boolean expression
        when = c.get("when")
        if when:
            try:
                if _safe_eval(when, scope):
                    findings.append({
                        "code": rid, "severity": severity,
                        "message": msg, "suggestion": sug
                    })
            except Exception:
                continue

    return findings

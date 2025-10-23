import yaml
from typing import Dict, Any
from ...common.schemas import RoutePlan, SimResult, CostLead, PartManifest

_COST_CFG_PATH = "config/costing.yaml"

def _load_cfg(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def _material_cost_usd(part: PartManifest, cfg: Dict[str, Any]) -> float:
    mats = cfg.get("materials", {}) or {}
    mat = mats.get(part.material, mats.get("Al6061", {"density_g_cm3": 2.7, "price_usd_per_kg": 6.0}))
    dens = float(mat.get("density_g_cm3", 2.7))
    price = float(mat.get("price_usd_per_kg", 6.0))
    # assume billet cost ~ stock block mass (very rough MVP)
    block_mm3 = float(part.block_volume_mm3 or 0.0)
    kg = (block_mm3 / 1000.0) * dens / 1000.0  # mm^3->cm^3->g->kg
    return kg * price

def _machining_cost_from_time(route: RoutePlan, sim: SimResult, cfg: Dict[str, Any]) -> float:
    rates = cfg.get("machine_rates_usd_hr", {}) or {}
    total = 0.0
    for op in route.operations:
        rate = float(rates.get(op.machine_class, 150.0))
        total += op.est_time_hr * rate
    return total

def _machining_cost_from_volume(part: PartManifest, cfg: Dict[str, Any]) -> float:
    # Optional direct cost path (if cost_per_mm3 set)
    cpm = cfg.get("cost_per_mm3", {}) or {}
    if not any((cpm.get("coarse", 0), cpm.get("medium", 0), cpm.get("fine", 0))):
        return 0.0
    # reconstruct phase volumes (same as simulator)
    shrinkwrap_alpha = float(cfg.get("shrinkwrap_alpha", 0.4))
    block = float(part.block_volume_mm3 or 0.0)
    convex = float(part.convex_hull_volume_mm3 or 0.0)
    pv = float(part.part_volume_mm3 or 0.0)
    sw = float(part.shrinkwrap_volume_mm3 or 0.0)
    if sw <= 0.0:
        sw = pv + shrinkwrap_alpha * max(convex - pv, 0.0)

    coarse = max(block - convex, 0.0)
    medium = max(convex - sw, 0.0)
    fine = max(sw - pv, 0.0)

    return (
        coarse * float(cpm.get("coarse", 0.0)) +
        medium * float(cpm.get("medium", 0.0)) +
        fine * float(cpm.get("fine", 0.0))
    )

def cost_and_lead(route: RoutePlan, sim: SimResult, part: PartManifest) -> CostLead:
    cfg = _load_cfg(_COST_CFG_PATH)

    material_cost = _material_cost_usd(part, cfg)

    # machining cost via time unless cost_per_mm3 is configured
    vol_cost = _machining_cost_from_volume(part, cfg)
    if vol_cost > 0.0:
        machining_cost = vol_cost
    else:
        machining_cost = _machining_cost_from_time(route, sim, cfg)

    base_cost = material_cost + machining_cost
    total_cost = base_cost * (1.0 + float(cfg.get("overhead_fraction", 0.15)))

    # lead time = cycle time -> days + buffer
    p50 = sim.total_cycle_time_hr / 6.0 + float(cfg.get("lead_buffer_days", 5.0))
    p90 = p50 + float(cfg.get("lead_p90_extra_days", 3.0))

    assumptions = [
        "Geometry-driven machining time (coarse/medium/fine) enabled",
        "Stock block approximates billet cost (MVP)",
        "Single-shift calendar & standard material availability",
    ]
    return CostLead(
        cost_usd=round(total_cost, 2),
        lead_time_days_p50=round(p50, 1),
        lead_time_days_p90=round(p90, 1),
        assumptions=assumptions,
    )


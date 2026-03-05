import yaml
from typing import Dict, Any, Tuple
from ...common.schemas import RoutePlan, SimResult, PartManifest, Operation

_COST_CFG_PATH = "config/costing.yaml"

def _load_cfg(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def _phase_volumes_mm3(part: PartManifest, cfg: Dict[str, Any]) -> Tuple[float, float, float]:
    block = float(part.block_volume_mm3 or 0.0)
    convex = float(part.convex_hull_volume_mm3 or 0.0)
    pv = float(part.part_volume_mm3 or 0.0)

    # shrinkwrap: use provided or approximate with alpha
    sw = float(part.shrinkwrap_volume_mm3 or 0.0)
    if sw <= 0.0:
        alpha = float(cfg.get("shrinkwrap_alpha", 0.4))
        sw = pv + alpha * max(convex - pv, 0.0)

    coarse = max(block - convex, 0.0)
    medium = max(convex - sw, 0.0)
    fine = max(sw - pv, 0.0)
    return coarse, medium, fine

def _machining_time_hr_from_volumes(coarse: float, medium: float, fine: float, cfg: Dict[str, Any], mrr_key: str = "mrr_mm3_s") -> float:
    # prefer direct cost_per_mm3? if all zero, use MRR
    cpm = cfg.get("cost_per_mm3", {}) or {}
    use_cost = any((cpm.get("coarse", 0), cpm.get("medium", 0), cpm.get("fine", 0)))

    if use_cost:
        # We'll convert cost to time downstream in costing; here return 0 and let costing handle it
        return 0.0

    mrr = cfg.get(mrr_key, {}) or {}
    mrr_coarse = max(float(mrr.get("coarse", 500.0)), 1e-6)
    mrr_medium = max(float(mrr.get("medium", 10.0)), 1e-6)
    mrr_fine = max(float(mrr.get("fine", 1.0)), 1e-6)

    sec = coarse / mrr_coarse + medium / mrr_medium + fine / mrr_fine
    return sec / 3600.0  # to hours

def simulate(route: RoutePlan, part: PartManifest) -> SimResult:
    cfg = _load_cfg(_COST_CFG_PATH)

    coarse, medium, fine = _phase_volumes_mm3(part, cfg)

    # Select MRR profile by material class
    material_class = getattr(part, "material_class", "metal")
    mrr_key = "mrr_mm3_s_foam" if material_class == "foam" else "mrr_mm3_s"
    machining_time_hr = _machining_time_hr_from_volumes(coarse, medium, fine, cfg, mrr_key=mrr_key)

    # add setup/probe to machining time
    setup_hr = float(cfg.get("setup_time_hr", 0.3))
    probe_hr = float(cfg.get("probe_time_hr", 0.2))
    machining_time_hr += setup_hr + probe_hr

    op_times = {}
    total = 0.0
    for op in route.operations:
        t = op.est_time_hr
        if op.op in ("machining", "machining_dry"):
            # override with geometry-driven time
            t = machining_time_hr
            op.est_time_hr = t  # keep route consistent
        op_key = f"{op.op}@{op.machine_class}"
        op_times[op_key] = t
        total += t

    qa_plan = {"coverage": "sampled_critical_features", "program_time_hr": probe_hr}
    return SimResult(total_cycle_time_hr=total, op_times_hr=op_times, qa_plan=qa_plan)

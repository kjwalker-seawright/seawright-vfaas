from ...common.schemas import PartManifest, DFMFindings, RoutePlan, Operation

def build_route(part: PartManifest, dfm: DFMFindings) -> RoutePlan:
    # Basic geometry numbers
    bbox = part.bbox_mm or [0.0, 0.0, 0.0]
    bbox_max = max(bbox) if bbox else 0.0
    mass = float(part.mass_est_kg or 0.0)
    block_vol = float(part.block_volume_mm3 or 0.0)
    part_vol = float(part.part_volume_mm3 or 0.0)
    fill_ratio = (part_vol / block_vol) if block_vol > 0 else 1.0

    # Heuristic: do we think casting would be better?
    # (large, heavy, and/or low fill ratio)
    casting_recommended = (
        mass > 20.0
        or bbox_max > 500.0
        or fill_ratio < 0.30
    )

    # Actual quoted route = machining only (no casting capability yet)
    actual_sequence = ["machining", "QA"]
    operations = [
        Operation(op="machining", machine_class="cnc_5axis", est_time_hr=2.5),
        Operation(op="QA", machine_class="cmm", est_time_hr=0.6),
    ]

    # Recommended route (for future capability / DFM guidance)
    if casting_recommended:
        recommended_sequence = ["casting", "machining", "QA"]
    else:
        recommended_sequence = actual_sequence

    return RoutePlan(
        process_sequence=actual_sequence,
        operations=operations,
        recommended_sequence=recommended_sequence,
    )

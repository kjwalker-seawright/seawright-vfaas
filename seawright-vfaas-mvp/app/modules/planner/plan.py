from ...common.schemas import PartManifest, DFMFindings, RoutePlan, Operation

def build_route(part: PartManifest, dfm: DFMFindings) -> RoutePlan:
    material_class = getattr(part, "material_class", "metal")

    if material_class == "foam":
        return _route_foam(part, dfm)
    return _route_metal(part, dfm)


def _route_foam(part: PartManifest, dfm: DFMFindings) -> RoutePlan:
    """Syntactic foam: dry/MQL machining, vacuum clean, dimensional inspection."""
    sequence = ["machining_dry", "vacuum_clean", "QA"]
    operations = [
        Operation(op="machining_dry", machine_class="cnc_5axis",
                  params={"coolant": "MQL_or_dry", "extraction": "HEPA"}, est_time_hr=1.5),
        Operation(op="vacuum_clean", machine_class="manual_bench", est_time_hr=0.25),
        Operation(op="QA", machine_class="cmm", est_time_hr=0.5),
    ]
    return RoutePlan(
        process_sequence=sequence,
        operations=operations,
        recommended_sequence=sequence,
    )


def _route_metal(part: PartManifest, dfm: DFMFindings) -> RoutePlan:
    """Standard CNC metal routing."""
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

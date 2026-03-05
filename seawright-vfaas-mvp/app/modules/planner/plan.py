from ...common.schemas import PartManifest, DFMFindings, RoutePlan, Operation

def build_route(part: PartManifest, dfm: DFMFindings) -> RoutePlan:
    material_class = getattr(part, "material_class", "metal")
    part_category = getattr(part, "part_category", "general_cnc")

    if material_class == "foam":
        return _route_foam(part, dfm)
    if part_category == "hydraulic_manifold":
        return _route_hydraulic(part, dfm)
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


def _route_hydraulic(part: PartManifest, dfm: DFMFindings) -> RoutePlan:
    """Hydraulic manifold: machining + 5 post-machining task types + QA.
    Default est_time_hr based on 8-port aluminum reference manifold
    (~14 crossholes, 6 valves). Feature-count-driven timing is Sprint 4.
    """
    sequence = [
        "machining", "deburr_and_clean", "valve_assembly",
        "pressure_test", "leak_test", "particle_count_verification", "QA",
    ]
    operations = [
        Operation(op="machining", machine_class="cnc_5axis", est_time_hr=2.5),
        Operation(op="deburr_and_clean", machine_class="manual_bench",
                  params={"method": "manual_bench_deburr", "cleaning": "ultrasonic_flush_dry"},
                  est_time_hr=1.7),
        Operation(op="valve_assembly", machine_class="assembly_bench",
                  params={"torque_spec": True},
                  est_time_hr=1.2),
        Operation(op="pressure_test", machine_class="test_stand_hydraulic",
                  params={"proof_pressure_factor": 1.5, "hold_time_min": 15},
                  est_time_hr=1.3),
        Operation(op="leak_test", machine_class="test_stand_hydraulic",
                  params={"method": "pressure_decay", "post_pressure_test": True},
                  est_time_hr=0.35),
        Operation(op="particle_count_verification", machine_class="particle_counter",
                  params={"flush_cycles": 5, "target_iso": "17/15/12"},
                  est_time_hr=1.1),
        Operation(op="QA", machine_class="cmm", est_time_hr=0.6),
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

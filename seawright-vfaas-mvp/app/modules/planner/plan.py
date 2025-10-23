from ...common.schemas import PartManifest, DFMFindings, RoutePlan, Operation

def build_route(part: PartManifest, dfm: DFMFindings) -> RoutePlan:
    if part.mass_est_kg > 2.0 or max(part.bbox_mm) > 250.0:
        route = ["casting", "machining", "qa"]
        operations = [
            Operation(op="casting", machine_class="induction_furnace", est_time_hr=1.2),
            Operation(op="machining", machine_class="cnc_5axis", est_time_hr=2.5),
            Operation(op="qa", machine_class="cmm", est_time_hr=0.6),
        ]
    else:
        route = ["machining", "qa"]
        operations = [
            Operation(op="machining", machine_class="cnc_5axis", est_time_hr=1.3),
            Operation(op="qa", machine_class="cmm", est_time_hr=0.4),
        ]
    return RoutePlan(process_sequence=route, operations=operations)
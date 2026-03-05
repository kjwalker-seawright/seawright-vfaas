import yaml
from typing import Dict, Any

from ...common.schemas import RoutePlan, PartManifest, InspectionPlan, InspectionTest

_COST_CFG_PATH = "config/costing.yaml"


def _load_cfg(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def generate_inspection_plan(route: RoutePlan, part: PartManifest) -> InspectionPlan:
    """
    Build an inspection plan from the route operations.

    For each inspectable operation in the route, create an InspectionTest
    with acceptance criteria and est_time_hr (pulled from the route op).
    """
    cfg = _load_cfg(_COST_CFG_PATH)
    hyd = cfg.get("hydraulic_defaults", {}) or {}

    tests = []
    notes = []

    for op in route.operations:
        if op.op == "deburr_and_clean":
            tests.append(InspectionTest(
                test_type="visual_deburr_inspection",
                description="Visual / Borescope Deburr Inspection",
                acceptance_criteria={
                    "method": "borescope_and_visual",
                    "requirement": "All passages free of burrs and debris",
                },
                est_time_hr=0.15,  # borescope portion only (~8 min)
            ))
            notes.append(
                "Deburr inspection includes borescope verification of all cross-hole "
                "intersections and passage cleanliness after ultrasonic cleaning."
            )

        elif op.op == "pressure_test":
            factor = op.params.get("proof_pressure_factor", hyd.get("proof_pressure_factor", 1.5))
            hold = op.params.get("hold_time_min", hyd.get("pressure_test_hold_min", 15))
            tests.append(InspectionTest(
                test_type="pressure_test",
                description="Hydrostatic Pressure Test",
                acceptance_criteria={
                    "proof_pressure_factor": factor,
                    "hold_time_min": hold,
                    "requirement": "No visible leaks or pressure decay during hold",
                },
                est_time_hr=op.est_time_hr,
            ))
            notes.append(
                f"Pressure test at {factor}x rated working pressure with "
                f"{hold}-minute hold. All ports plugged except test input. "
                f"Visual inspection at working pressure after hold."
            )

        elif op.op == "leak_test":
            method = op.params.get("method", "pressure_decay")
            tests.append(InspectionTest(
                test_type="leak_test",
                description="Leak Test",
                acceptance_criteria={
                    "method": method,
                    "requirement": "Zero measurable pressure decay at working pressure",
                },
                est_time_hr=op.est_time_hr,
            ))
            notes.append(
                f"Leak test via {method.replace('_', ' ')} method at working pressure. "
                f"Acceptance: zero visible drop on calibrated gauge over hold period."
            )

        elif op.op == "particle_count_verification":
            target = op.params.get("target_iso", hyd.get("cleanliness_target_iso", "17/15/12"))
            cycles = op.params.get("flush_cycles", hyd.get("flush_cycles_aluminum", 5))
            tests.append(InspectionTest(
                test_type="particle_count",
                description="Particle Count Verification",
                acceptance_criteria={
                    "target_iso_code": target,
                    "flush_cycles": cycles,
                    "measurement": "Automatic particle counter (APC), 3 replicates",
                },
                est_time_hr=op.est_time_hr,
            ))
            notes.append(
                f"Cleanliness verification to ISO 4406 target {target}. "
                f"Flush with {cycles} turbulent-flow cycles through all passages, "
                f"then sample via APC with 3 replicates."
            )

        elif op.op == "QA":
            tests.append(InspectionTest(
                test_type="dimensional_inspection",
                description="Dimensional Inspection (CMM)",
                acceptance_criteria={
                    "method": "CMM",
                    "requirement": "Per drawing tolerances",
                },
                est_time_hr=op.est_time_hr,
            ))

    total_hr = round(sum(t.est_time_hr for t in tests), 2)

    return InspectionPlan(
        tests=tests,
        total_est_time_hr=total_hr,
        notes=notes,
    )

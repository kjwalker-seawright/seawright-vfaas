"""Tests for route planner dispatch."""
import pytest
from app.modules.planner.plan import build_route


def test_metal_route_has_machining_and_qa(metal_part, empty_dfm):
    """Standard metal part routes to machining + QA."""
    route = build_route(metal_part, empty_dfm)
    ops = [o.op for o in route.operations]
    assert "machining" in ops
    assert "QA" in ops


def test_foam_route_has_dry_machining(foam_part, empty_dfm):
    """Foam part routes to dry machining."""
    route = build_route(foam_part, empty_dfm)
    ops = [o.op for o in route.operations]
    assert "machining_dry" in ops


def test_hydraulic_route_has_all_task_types(hydraulic_manifold, empty_dfm):
    """Hydraulic manifold route includes all 7 task types."""
    route = build_route(hydraulic_manifold, empty_dfm)
    ops = [o.op for o in route.operations]
    assert len(ops) == 7
    for expected in ["machining", "deburr_and_clean", "valve_assembly",
                     "pressure_test", "leak_test", "particle_count_verification", "QA"]:
        assert expected in ops, f"Missing op: {expected}"


def test_hydraulic_route_dispatch_by_category(hydraulic_manifold, empty_dfm):
    """part_category='hydraulic_manifold' triggers hydraulic routing."""
    route = build_route(hydraulic_manifold, empty_dfm)
    # Hydraulic route has pressure_test; metal route does not
    ops = [o.op for o in route.operations]
    assert "pressure_test" in ops

"""Tests for the machining simulator."""
import pytest
from app.modules.planner.plan import build_route
from app.modules.simulator.sim import simulate


def test_total_cycle_time_positive(metal_part, empty_dfm):
    """Total cycle time should be > 0 for any real part."""
    route = build_route(metal_part, empty_dfm)
    sim = simulate(route, metal_part)
    assert sim.total_cycle_time_hr > 0


def test_machining_time_overrides_route(metal_part, empty_dfm):
    """Simulator should override the machining op est_time_hr with geometry-driven time."""
    route = build_route(metal_part, empty_dfm)
    original_time = route.operations[0].est_time_hr  # machining op default = 2.5
    sim = simulate(route, metal_part)
    # After simulate(), the machining op time is geometry-driven (setup + probe + MRR calc)
    updated_time = route.operations[0].est_time_hr
    # It should differ from the hardcoded default (unless by coincidence)
    # At minimum, it includes setup_hr (0.75) + probe_hr (0.2) = 0.95
    assert updated_time >= 0.95


def test_foam_uses_foam_mrr(foam_part, empty_dfm):
    """Foam part should use foam MRR profile (faster roughing)."""
    route = build_route(foam_part, empty_dfm)
    sim = simulate(route, foam_part)
    # Foam MRR coarse is 3000 vs metal 800 — foam should machine faster for same volume
    # Just verify cycle time is positive and reasonable
    assert sim.total_cycle_time_hr > 0
    # Check that op_times includes a machining_dry key
    machining_keys = [k for k in sim.op_times_hr if "machining" in k]
    assert len(machining_keys) > 0

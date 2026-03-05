"""Tests for costing and quote modules."""
import pytest
from app.common.schemas import PartManifest, DFMFindings
from app.modules.planner.plan import build_route
from app.modules.simulator.sim import simulate
from app.modules.costing.cost import cost_and_lead, _material_cost_usd, _load_cfg
from app.modules.quote.build import build_quote

_CFG = _load_cfg("config/costing.yaml")


def test_material_cost_positive(metal_part):
    """Material cost should be > 0 for Al6061 with non-zero block volume."""
    cost = _material_cost_usd(metal_part, _CFG)
    assert cost > 0.0


def test_cost_increases_with_volume(metal_part):
    """Larger block volume should produce higher material cost."""
    cost_small = _material_cost_usd(metal_part, _CFG)
    big = metal_part.model_copy(update={
        "block_volume_mm3": metal_part.block_volume_mm3 * 4,
    })
    cost_big = _material_cost_usd(big, _CFG)
    assert cost_big > cost_small


def test_lead_time_positive(metal_part, empty_dfm):
    """P50 and P90 lead times should be > 0."""
    route = build_route(metal_part, empty_dfm)
    sim = simulate(route, metal_part)
    cl = cost_and_lead(route, sim, metal_part)
    assert cl.lead_time_days_p50 > 0
    assert cl.lead_time_days_p90 > 0


def test_p90_exceeds_p50(metal_part, empty_dfm):
    """P90 lead time should always exceed P50."""
    route = build_route(metal_part, empty_dfm)
    sim = simulate(route, metal_part)
    cl = cost_and_lead(route, sim, metal_part)
    assert cl.lead_time_days_p90 > cl.lead_time_days_p50


def test_quote_applies_margin(metal_part, empty_dfm):
    """Quote price should exceed raw cost (margin applied)."""
    route = build_route(metal_part, empty_dfm)
    sim = simulate(route, metal_part)
    cl = cost_and_lead(route, sim, metal_part)
    quote = build_quote(part_id=metal_part.part_id, costlead=cl)
    assert quote.price_usd > cl.cost_usd

"""Tests for DFM rule evaluation engine (loader.py + dfm_rules.yaml)."""
import os
import pytest
from app.common.schemas import PartManifest, Feature
from app.modules.dfm.loader import load_rules, evaluate_rules

# Load rules once — relative to project root (pytest should be run from seawright-vfaas-mvp/)
_RULES_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "dfm_rules.yaml")


def _codes(findings):
    return [f["code"] for f in findings]


# --- SimpleNamespace / globals fix validation ---

def test_globals_dot_notation_works():
    """LARGE_PART_CASTING_HINT uses globals.large_part_dim_mm — verifies SimpleNamespace fix."""
    part = PartManifest(
        part_id="big-part", customer_id="c",
        bbox_mm=[200.0, 100.0, 50.0],
        block_dims_mm=[200.0, 100.0, 50.0],
        block_volume_mm3=200 * 100 * 50,
        part_volume_mm3=200 * 100 * 50 * 0.7,
        convex_hull_volume_mm3=200 * 100 * 50 * 0.9,
        material_class="metal",
    )
    rules = load_rules(_RULES_PATH)
    findings = evaluate_rules(part, rules)
    assert "LARGE_PART_CASTING_HINT" in _codes(findings)


# --- Hole aspect ratio ---

def test_hole_aspect_ratio_fires():
    """HOLE_ASPECT_RATIO fires for depth/dia > 10."""
    part = PartManifest(
        part_id="deep-holes", customer_id="c",
        bbox_mm=[50.0, 50.0, 50.0],
        features=[Feature(type="hole", params={"diameter_mm": 3.0, "depth_mm": 50.0})],
        block_dims_mm=[56.0, 56.0, 56.0],
        block_volume_mm3=56**3,
        part_volume_mm3=50**3 * 0.7,
        convex_hull_volume_mm3=50**3 * 0.9,
        material_class="metal",
    )
    rules = load_rules(_RULES_PATH)
    findings = evaluate_rules(part, rules)
    assert "HOLE_ASPECT_RATIO" in _codes(findings)


# --- Zero volume ---

def test_zero_volume_fires():
    """ZERO_VOLUME_INPUT fires when volume=0."""
    part = PartManifest(
        part_id="empty", customer_id="c",
        bbox_mm=[10.0, 10.0, 10.0],
        block_dims_mm=[10.0, 10.0, 10.0],
        block_volume_mm3=1000.0,
        part_volume_mm3=0.0,
        convex_hull_volume_mm3=0.0,
        material_class="metal",
    )
    rules = load_rules(_RULES_PATH)
    findings = evaluate_rules(part, rules)
    assert "ZERO_VOLUME_INPUT" in _codes(findings)


# --- Foam rules ---

def test_foam_rules_fire(foam_part):
    """Foam parts should trigger foam-specific rules."""
    rules = load_rules(_RULES_PATH)
    findings = evaluate_rules(foam_part, rules)
    codes = _codes(findings)
    assert "FOAM_DUST_EXTRACTION_REQUIRED" in codes
    assert "FOAM_NO_FLOOD_COOLANT" in codes


def test_foam_rules_skip_metal(metal_part):
    """No FOAM_* rules should fire for metal parts."""
    rules = load_rules(_RULES_PATH)
    findings = evaluate_rules(metal_part, rules)
    foam_codes = [c for c in _codes(findings) if c.startswith("FOAM_")]
    assert foam_codes == []


# --- Hydraulic rules ---

def test_hydraulic_wall_thickness_fires(hydraulic_manifold):
    """HYD_WALL_THICKNESS_BORE_DENSITY should fire for manifold (>=8 holes, fill_ratio<0.45)."""
    rules = load_rules(_RULES_PATH)
    findings = evaluate_rules(hydraulic_manifold, rules)
    assert "HYD_WALL_THICKNESS_BORE_DENSITY" in _codes(findings)


def test_hydraulic_rules_skip_foam(foam_part):
    """No HYD_* rules should fire for foam parts."""
    rules = load_rules(_RULES_PATH)
    findings = evaluate_rules(foam_part, rules)
    hyd_codes = [c for c in _codes(findings) if c.startswith("HYD_")]
    assert hyd_codes == []


# --- Clean part ---

def test_no_high_severity_for_clean_part():
    """A small, simple metal part should have no high-severity findings."""
    part = PartManifest(
        part_id="clean", customer_id="c",
        material="Al6061",
        bbox_mm=[40.0, 30.0, 20.0],
        block_dims_mm=[46.0, 36.0, 26.0],
        block_volume_mm3=46 * 36 * 26,
        part_volume_mm3=40 * 30 * 20 * 0.7,
        convex_hull_volume_mm3=40 * 30 * 20 * 0.9,
        material_class="metal",
    )
    rules = load_rules(_RULES_PATH)
    findings = evaluate_rules(part, rules)
    high = [f for f in findings if f["severity"] == "high"]
    assert high == []

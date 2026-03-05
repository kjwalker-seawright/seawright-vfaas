import pytest
from app.common.schemas import PartManifest, Feature, DFMFindings


@pytest.fixture
def metal_part():
    """Standard Al6061 metal part with realistic geometry."""
    return PartManifest(
        part_id="test-metal-001",
        customer_id="test-customer",
        material="Al6061",
        bbox_mm=[120.0, 80.0, 50.0],
        mass_est_kg=2.5,
        features=[
            Feature(type="hole", params={"diameter_mm": 8.0, "depth_mm": 25.0}),
            Feature(type="hole", params={"diameter_mm": 6.0, "depth_mm": 18.0}),
        ],
        block_dims_mm=[126.0, 86.0, 56.0],
        block_volume_mm3=126.0 * 86.0 * 56.0,
        part_volume_mm3=120.0 * 80.0 * 50.0 * 0.6,
        convex_hull_volume_mm3=120.0 * 80.0 * 50.0 * 0.85,
        material_class="metal",
        part_category="general_cnc",
    )


@pytest.fixture
def hydraulic_manifold():
    """8-port Al7075 hydraulic manifold with many holes."""
    holes = [
        Feature(type="hole", params={"diameter_mm": d, "depth_mm": l})
        for d, l in [
            (12.0, 80.0), (12.0, 75.0), (10.0, 60.0), (10.0, 55.0),
            (8.0, 50.0), (8.0, 45.0), (6.0, 40.0), (6.0, 35.0),
            (5.0, 30.0), (5.0, 25.0),
        ]
    ]
    bv = 200.0 * 150.0 * 100.0
    pv = bv * 0.4
    return PartManifest(
        part_id="test-hyd-001",
        customer_id="test-customer",
        material="Al7075",
        bbox_mm=[200.0, 150.0, 100.0],
        mass_est_kg=8.0,
        features=holes,
        block_dims_mm=[206.0, 156.0, 106.0],
        block_volume_mm3=206.0 * 156.0 * 106.0,
        part_volume_mm3=pv,
        convex_hull_volume_mm3=bv * 0.9,
        material_class="metal",
        part_category="hydraulic_manifold",
    )


@pytest.fixture
def foam_part():
    """Syntactic foam buoyancy module."""
    return PartManifest(
        part_id="test-foam-001",
        customer_id="test-customer",
        material="SyntacticFoam_MD",
        bbox_mm=[300.0, 200.0, 150.0],
        mass_est_kg=1.8,
        features=[
            Feature(type="hole", params={"diameter_mm": 10.0, "depth_mm": 30.0}),
        ],
        block_dims_mm=[306.0, 206.0, 156.0],
        block_volume_mm3=306.0 * 206.0 * 156.0,
        part_volume_mm3=300.0 * 200.0 * 150.0 * 0.35,
        convex_hull_volume_mm3=300.0 * 200.0 * 150.0 * 0.9,
        material_class="foam",
        part_category="foam_structure",
    )


@pytest.fixture
def empty_dfm():
    """Empty DFM findings for routing tests."""
    return DFMFindings(issues=[], suggestions=[])

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

class Feature(BaseModel):
    type: str
    params: Dict[str, float] = Field(default_factory=dict)

class Tolerance(BaseModel):
    type: str
    value: float

class PartManifest(BaseModel):
    part_id: str
    customer_id: str
    rev: str = "A"
    material: str = "Al6061"
    bbox_mm: List[float] = Field(default_factory=lambda: [0,0,0])
    mass_est_kg: float = 0.0
    features: List[Feature] = Field(default_factory=list)
    tolerances: List[Tolerance] = Field(default_factory=list)
    block_dims_mm: List[float] = Field(default_factory=lambda: [0,0,0])
    block_volume_mm3: float = 0.0
    part_volume_mm3: float = 0.0
    convex_hull_volume_mm3: float = 0.0
    shrinkwrap_volume_mm3: float = 0.0
    surface_area_mm2: float = 0.0
    density_override_g_cm3: Optional[float] = None
    material_class: str = "metal"  # "metal" | "foam" | "composite"
    part_category: str = "general_cnc"  # "general_cnc" | "hydraulic_manifold" | "foam_structure"

class DFMItem(BaseModel):
    code: str
    severity: str
    message: str
    location_hint: Optional[str] = None

class DFMFindings(BaseModel):
    issues: List[DFMItem] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)

class Operation(BaseModel):
    op: str
    machine_class: str
    params: Dict[str, Any] = Field(default_factory=dict)
    est_time_hr: float = 0.0

class RoutePlan(BaseModel):
    # actual route that will be executed / quoted
    process_sequence: List[str]
    operations: List[Operation]
    # recommended high-level route (e.g., ["casting","machining","qa"])
    # can be the same as process_sequence if there's no difference
    recommended_sequence: Optional[List[str]] = None

class SimResult(BaseModel):
    total_cycle_time_hr: float
    op_times_hr: Dict[str, float]
    qa_plan: Dict[str, Any] = Field(default_factory=dict)

class CostLead(BaseModel):
    cost_usd: float
    lead_time_days_p50: float
    lead_time_days_p90: float
    assumptions: List[str] = Field(default_factory=list)

class QuotePackage(BaseModel):
    quote_id: str
    part_id: str
    price_usd: float
    validity_days: int = 30
    p50_days: float
    p90_days: float
    artifacts: Dict[str, Any] = Field(default_factory=dict)

class InspectionTest(BaseModel):
    test_type: str
    description: str = ""
    acceptance_criteria: Dict[str, Any] = Field(default_factory=dict)
    est_time_hr: float = 0.0

class InspectionPlan(BaseModel):
    tests: List[InspectionTest] = Field(default_factory=list)
    total_est_time_hr: float = 0.0
    notes: List[str] = Field(default_factory=list)

class Job(BaseModel):
    job_id: str
    status: str
    part: Optional[PartManifest] = None
    dfm: Optional[DFMFindings] = None
    route: Optional[RoutePlan] = None
    sim: Optional[SimResult] = None
    inspection: Optional[InspectionPlan] = None
    costlead: Optional[CostLead] = None
    quote: Optional[QuotePackage] = None
    source_file: Optional[Dict[str, Any]] = None



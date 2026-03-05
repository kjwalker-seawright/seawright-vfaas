import uuid
import yaml
from typing import Dict, Any
from ...common.schemas import QuotePackage, CostLead

_COST_CFG_PATH = "config/costing.yaml"

def _load_cfg(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def build_quote(part_id: str, costlead: CostLead) -> QuotePackage:
    cfg = _load_cfg(_COST_CFG_PATH)
    margin = float(cfg.get("margin_fraction", 0.25))
    quote_id = str(uuid.uuid4())
    price = round(costlead.cost_usd * (1.0 + margin), 2)
    return QuotePackage(
        quote_id=quote_id,
        part_id=part_id,
        price_usd=price,
        validity_days=30,
        p50_days=costlead.lead_time_days_p50,
        p90_days=costlead.lead_time_days_p90,
        artifacts={"assumptions": costlead.assumptions},
    )
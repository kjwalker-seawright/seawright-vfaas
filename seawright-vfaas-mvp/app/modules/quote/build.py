import uuid
from ...common.schemas import QuotePackage, CostLead

def build_quote(part_id: str, costlead: CostLead) -> QuotePackage:
    quote_id = str(uuid.uuid4())
    price = round(costlead.cost_usd * 1.25, 2)
    return QuotePackage(
        quote_id=quote_id,
        part_id=part_id,
        price_usd=price,
        validity_days=30,
        p50_days=costlead.lead_time_days_p50,
        p90_days=costlead.lead_time_days_p90,
        artifacts={"assumptions": costlead.assumptions},
    )
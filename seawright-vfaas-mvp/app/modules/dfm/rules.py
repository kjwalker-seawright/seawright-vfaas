import os
from ...common.schemas import PartManifest, DFMFindings, DFMItem
from .loader import load_rules, evaluate_rules

_DEFAULT_RULES_PATH = os.environ.get("DFM_RULES_PATH", "config/dfm_rules.yaml")

def run_dfm_rules(part: PartManifest) -> DFMFindings:
    # load once per process (loader caches)
    rules = load_rules(_DEFAULT_RULES_PATH)
    raw_findings = evaluate_rules(part, rules)

    issues = []
    suggestions = []
    for f in raw_findings:
        issues.append(DFMItem(
            code=f.get("code", "DFM"),
            severity=f.get("severity", "low"),
            message=f.get("message", ""),
        ))
        s = f.get("suggestion")
        if s:
            suggestions.append(s)

    return DFMFindings(issues=issues, suggestions=suggestions)

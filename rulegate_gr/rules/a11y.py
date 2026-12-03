"""A11Y — WCAG 2.1 AA violations (EAA 2019/882 via EN 301 549 clause 9).

Input: axe-core results for every scanned page (landing page, plus crawled
pages when --pages > 1). One finding per axe rule, aggregated over pages.

  critical / serious violation of a WCAG 2.1 A/AA criterion -> FAIL (blocker)
  moderate / minor violation                                -> WARN
  no violation in scope                                     -> PASS
  axe could not run on any page                             -> SKIPPED
"""

from __future__ import annotations

from ..data import wcag
from ..models import FAIL, PASS, SKIPPED, WARN, Finding

BLOCKING_IMPACTS = {"critical", "serious"}


def check(ctx) -> tuple[str, list[Finding]]:
    pages = [p for p in ctx.a11y if p["error"] is None]
    if not pages:
        why = ctx.a11y[0]["error"] if ctx.a11y else "δεν έτρεξε έλεγχος προσβασιμότητας"
        return SKIPPED, [Finding(f"Ο έλεγχος axe-core απέτυχε: {why}", {})]

    # aggregate per axe rule across pages
    by_rule: dict[str, dict] = {}
    for p in pages:
        for v in p["violations"]:
            if not wcag.in_scope(v["tags"]):
                continue
            agg = by_rule.setdefault(v["id"], {
                "rule": v["id"], "impact": v["impact"], "help": v["help"],
                "help_url": v["help_url"], "criteria": wcag.criteria_of(v["tags"]),
                "nodes": 0, "pages": [], "targets": []})
            agg["nodes"] += v["nodes"]
            agg["pages"].append(p["url"])
            agg["targets"] = (agg["targets"] + v["targets"])[:5]

    findings: list[Finding] = []
    blocking = 0
    for agg in sorted(by_rule.values(), key=lambda a: (a["impact"] not in BLOCKING_IMPACTS, a["rule"])):
        if agg["impact"] in BLOCKING_IMPACTS:
            blocking += 1
        scs = ", ".join(c["sc"] for c in agg["criteria"])
        clauses = ", ".join(f"§{c['en301549']}" for c in agg["criteria"])
        where = (f"{agg['nodes']} στοιχεία σε {len(agg['pages'])} σελίδες" if len(pages) > 1
                 else f"{agg['nodes']} στοιχεία")
        findings.append(Finding(
            f"{agg['help']} [{agg['rule']}, {agg['impact']}]: WCAG {scs} → EN 301 549 {clauses}, {where}",
            {**agg, "legal_chain": wcag.legal_chain(agg["criteria"])}))

    if blocking:
        return FAIL, findings
    if findings:
        return WARN, findings
    return PASS, [Finding(
        f"Καμία παραβίαση WCAG 2.1 A/AA σε {len(pages)} σελίδ{'α' if len(pages) == 1 else 'ες'}",
        {"pages": [p["url"] for p in pages]})]

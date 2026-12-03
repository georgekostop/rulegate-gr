"""Aggregate a census run: prevalence per rule, banner patterns, tracker/cookie top lists, button vocabulary.

  poetry run python scripts/census_summary.py evaluation/census/reports -o evaluation/census/summary.json --md evaluation/census/summary.md

Numbers are what the tool finds (no ground truth): report them with the measured precision/recall
of the labelled evaluation next to them.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

RULES = ["P1", "P2", "P4", "A11Y", "T1", "T2"]


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("reports")
    ap.add_argument("-o", "--out", default="evaluation/census/summary.json")
    ap.add_argument("--md", default="evaluation/census/summary.md")
    a = ap.parse_args(argv)

    rdir = Path(a.reports)
    reps = []
    for p in sorted(rdir.glob("*.json")):
        try:
            reps.append(json.loads(p.read_text(encoding="utf-8")))
        except ValueError:
            continue
    errors = list(rdir.glob("*.error.txt"))
    n = len(reps)
    status = {r: Counter() for r in RULES}
    for rep in reps:
        for res in rep["results"]:
            if res["rule_id"] in status:
                status[res["rule_id"]][res["status"]] += 1

    # recomputed from the results (not the stored "blocked"), so reports written when P3/P5 still existed read the same.
    # A11Y is left out: in a census nobody declares a11y_scope, so its severity is "warning" by definition (scope.py);
    # the share of sites with >= 1 WCAG violation is reported on its own line instead.
    GATE_RULES = [r for r in RULES if r != "A11Y"]
    blocked = sum(1 for r in reps if any(x["rule_id"] in GATE_RULES and x["status"] == "fail" and x.get("severity") == "blocker"
                                         for x in r["results"]))
    a11y_fail = sum(1 for r in reps if any(x["rule_id"] == "A11Y" and x["status"] == "fail" for x in r["results"]))
    banner_found = sum(1 for r in reps if r["meta"].get("banner", {}).get("found"))
    with_reject = sum(1 for r in reps if any(b["role"] == "reject" for b in r["meta"].get("banner", {}).get("buttons", [])))
    reject_clicked = sum(1 for r in reps if r["meta"].get("reject_clicked"))
    trackers, cookies, vendors_t1, no_reject_labels, a11y_rules = Counter(), Counter(), Counter(), Counter(), Counter()
    for rep in reps:
        by = {res["rule_id"]: res for res in rep["results"]}
        for f in by.get("P2", {}).get("findings", []):
            d = f.get("detail") or {}
            if d.get("vendor") and d.get("category") not in (None, "tag-manager"):
                trackers[d["vendor"]] += 1
        for f in by.get("P1", {}).get("findings", []):
            d = f.get("detail") or {}
            if d.get("class") == "tracking":
                cookies[d["name"]] += 1
        for f in by.get("A11Y", {}).get("findings", []):
            d = f.get("detail") or {}
            if d.get("id") or d.get("rule"):
                a11y_rules[d.get("id") or d.get("rule")] += 1
        for v in rep["meta"].get("chat_vendors", []):
            vendors_t1[v] += 1
        b = rep["meta"].get("banner", {})
        if b.get("found") and not any(x["role"] == "reject" for x in b.get("buttons", [])):
            for x in b.get("buttons", []):
                no_reject_labels[f"{x['role']}: {x['label']}"] += 1

    summary = {
        "sites": n, "errors": len(errors), "blocked": blocked, "a11y_at_least_one_violation": a11y_fail,
        "status_per_rule": {r: dict(c) for r, c in status.items()},
        "fail_rate_per_rule": {r: round(c.get("fail", 0) / n, 3) if n else None for r, c in status.items()},
        "banner_found": banner_found, "banner_with_first_layer_reject": with_reject, "reject_clicked": reject_clicked,
        "top_trackers_preconsent": trackers.most_common(25),
        "top_tracking_cookies_preconsent": cookies.most_common(25),
        "top_a11y_rules": a11y_rules.most_common(15),
        "chat_vendors": vendors_t1.most_common(15),
        "buttons_in_banners_without_reject": no_reject_labels.most_common(40),
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")

    def pct(x):
        return f"{100 * x / n:.0f}%" if n else "—"

    md = [f"# Απογραφή: {n} sites ({len(errors)} δεν φορτώθηκαν)", "",
          f"- Θα έκοβε η πύλη (τουλάχιστον ένα blocker FAIL σε P1/P2/P4/T1· ο A11Y δεν μετρά χωρίς δήλωση πεδίου): {blocked} ({pct(blocked)})",
          f"- Τουλάχιστον μία αυτόματα ανιχνεύσιμη παραβίαση WCAG 2.1 A/AA: {a11y_fail} ({pct(a11y_fail)})",
          f"- Banner συναίνεσης εντοπίστηκε: {banner_found} ({pct(banner_found)}), με «Απόρριψη» στο 1ο επίπεδο: {with_reject} ({pct(with_reject)})",
          "", "| κανόνας | FAIL | WARN | PASS | SKIPPED |", "|---|---|---|---|---|"]
    for r in RULES:
        c = status[r]
        md.append(f"| {r} | {c.get('fail', 0)} ({pct(c.get('fail', 0))}) | {c.get('warn', 0)} | {c.get('pass', 0)} | {c.get('skipped', 0)} |")
    md += ["", "## Trackers πριν τη συναίνεση (sites)", ""] + [f"- {v}: {k}" for v, k in trackers.most_common(15)]
    md += ["", "## Tracking cookies πριν τη συναίνεση (sites)", ""] + [f"- `{v}`: {k}" for v, k in cookies.most_common(15)]
    md += ["", "## Κουμπιά σε banners χωρίς «Απόρριψη» (λεξιλόγιο για έλεγχο)", ""] + [f"- {v}: {k}" for v, k in no_reject_labels.most_common(25)]
    md += ["", "## Chat vendors", ""] + [f"- {v}: {k}" for v, k in vendors_t1.most_common(10)]
    Path(a.md).write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:14]))
    print(f"\nJSON: {a.out}\nMarkdown: {a.md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

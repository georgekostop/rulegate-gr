"""Compare the independent labeler (evaluation/validation/truth_labeler.py) with the tool's census reports.

    poetry run python scripts/crosscheck.py evaluation/validation/truth_cross300.csv \
        --reports evaluation/census/reports evaluation/census/reports_tail \
        --out evaluation/validation/cross300_disagreements.csv

A pair (site, rule) agrees when both say "fail", or neither does (tool pass/warn/skipped vs labeler pass).
Labeler "review" rows are counted separately: the labeler itself could not decide. "n/c" (not comparable):
P4 where the labeler found no reject button, and rules the tool SKIPPED because it got a bot-challenge page.
Rules the tool no longer has (P3, P5) are ignored.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from census import slug  # noqa: E402

RULES = ("P1", "P2", "P4", "A11Y", "T1", "T2")
NO_REJECT = "δεν υπάρχει κουμπί απόρριψης"
CHALLENGE = "σελίδα ελέγχου bot"


def tool_status(dirs: list[Path], url: str) -> dict[str, dict] | None:
    for d in dirs:
        f = d / f"{slug(url)}.json"
        if f.exists():
            rep = json.loads(f.read_text(encoding="utf-8"))
            return {r["rule_id"]: r for r in rep["results"]}
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("labeler_csv")
    ap.add_argument("--reports", nargs="+", required=True)
    ap.add_argument("--out", help="CSV with the disagreements")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    dirs = [Path(d) for d in a.reports]
    rows = [r for r in csv.DictReader(open(a.labeler_csv, encoding="utf-8-sig")) if r["rule"] in RULES]
    per = defaultdict(Counter)
    dis, no_report = [], set()
    cache: dict[str, dict | None] = {}
    for r in rows:
        url = r["url"]
        if url not in cache:
            cache[url] = tool_status(dirs, url)
        res = cache[url]
        if res is None or r["rule"] not in res:
            no_report.add(url)
            continue
        tool = res[r["rule"]]["status"]
        lab = r["truth"].strip().lower()
        if lab not in ("fail", "pass"):
            per[r["rule"]]["labeler_review"] += 1
            continue
        # not a judgement, a limit: the labeler found no reject button (its P4 "pass" means "not checked"),
        # or the tool was served a bot-challenge page (SKIPPED, nothing to compare)
        if r["rule"] == "P4" and NO_REJECT in r["note"]:
            per[r["rule"]]["not_comparable"] += 1
            continue
        if tool == "skipped" and any(CHALLENGE in f["message"] for f in res[r["rule"]]["findings"]):
            per[r["rule"]]["not_comparable"] += 1
            continue
        agree = (tool == "fail") == (lab == "fail")
        per[r["rule"]]["agree" if agree else "disagree"] += 1
        if not agree:
            per[r["rule"]][f"tool={tool}/labeler={lab}"] += 1
            msgs = "; ".join(f["message"][:140] for f in res[r["rule"]]["findings"][:3])
            dis.append({"url": url, "rule": r["rule"], "tool": tool, "labeler": lab,
                        "labeler_note": r["note"], "tool_findings": msgs})

    print(f"sites with labeler rows: {len({r['url'] for r in rows})} · without tool report: {len(no_report)}")
    print(f"{'rule':6} {'agree':>6} {'disagree':>9} {'review':>7} {'n/c':>5}  detail")
    tot = Counter()
    for rule in RULES:
        c = per[rule]
        tot.update({k: c[k] for k in ("agree", "disagree", "labeler_review", "not_comparable")})
        detail = ", ".join(f"{k} {v}" for k, v in c.items() if k.startswith("tool="))
        print(f"{rule:6} {c['agree']:6} {c['disagree']:9} {c['labeler_review']:7} {c['not_comparable']:5}  {detail}")
    n = tot["agree"] + tot["disagree"]
    print(f"{'ALL':6} {tot['agree']:6} {tot['disagree']:9} {tot['labeler_review']:7} {tot['not_comparable']:5}  "
          f"agreement {tot['agree'] / n:.1%}" if n else "")
    if a.out:
        with open(a.out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["url", "rule", "tool", "labeler", "labeler_note", "tool_findings"])
            w.writeheader()
            w.writerows(dis)
        print("disagreements ->", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

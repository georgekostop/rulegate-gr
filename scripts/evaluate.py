"""Day 19: precision / recall per rule.

  1. Scan every labelled site once and keep the JSON:
       poetry run python scripts/evaluate.py evaluation/labels.csv --scan --reports evaluation/reports
  2. Or just compute from existing reports:
       poetry run python scripts/evaluate.py evaluation/labels.csv --reports evaluation/reports

Success criterion: precision >= 0.9 on blocker rules.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rulegate_gr.evaluate import load_labels, metrics, predictions_from_reports, slug, table


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Evaluate RuleGate against hand labels")
    ap.add_argument("labels", help="CSV: url,rule,truth,note")
    ap.add_argument("--reports", default="evaluation/reports", help="directory of JSON reports")
    ap.add_argument("--scan", action="store_true", help="scan every labelled URL first (needs internet)")
    ap.add_argument("--settle", type=int, default=8000, help="ms μετά το load· ίδιο παράθυρο με το truth_labeler (8 s)")
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--warn-as", choices=["pass", "fail"], default="pass")
    ap.add_argument("--json", metavar="FILE", help="write metrics JSON")
    a = ap.parse_args(argv)

    labels = load_labels(a.labels)
    rdir = Path(a.reports)
    rdir.mkdir(parents=True, exist_ok=True)

    if a.scan:
        from rulegate_gr import scan
        for url in sorted({l["url"] for l in labels}):
            out = rdir / f"{slug(url)}.json"
            print(f"scan {url} → {out.name}")
            try:
                rep = scan(url, settle_ms=a.settle, max_pages=a.pages)
            except Exception as e:  # unreachable site: leave it "missing"
                print(f"  ERROR: {str(e).splitlines()[0]}")
                continue
            out.write_text(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    per = metrics(labels, predictions_from_reports(rdir), warn_as=a.warn_as)
    print()
    print(table(per))
    if a.json:
        Path(a.json).write_text(json.dumps(per, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nJSON: {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

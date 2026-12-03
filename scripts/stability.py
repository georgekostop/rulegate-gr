"""Day 13: poetry run python scripts/stability.py https://example.gr/ --runs 5

Exit 0 when every rule gives the same status in all runs, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import sys

from rulegate_gr.stability import run_many, summarize


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Repeat a RuleGate scan and check verdict stability")
    ap.add_argument("url")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--settle", type=int, default=3000)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--json", metavar="FILE")
    a = ap.parse_args(argv)

    res = run_many(a.url, runs=a.runs, settle_ms=a.settle, max_pages=a.pages)
    print(f"\n{a.url} · {a.runs} επαναλήψεις\n")
    print(summarize(res))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(f"\nJSON: {a.json}")
    return 0 if res["stable"] else 1


if __name__ == "__main__":
    sys.exit(main())

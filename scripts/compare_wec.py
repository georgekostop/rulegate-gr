"""Day 19: compare a RuleGate JSON report with an EDPS Website Evidence Collector run.

  npx website-evidence-collector https://site.gr/ --json > wec.json     (Node 18+)
  poetry run rulegate-gr scan https://site.gr/ --json rg.json
  poetry run python scripts/compare_wec.py wec.json rg.json

Compares what both tools saw BEFORE any interaction: cookie names and
third-party hosts. WEC does not click "reject" and has no a11y / AI rules,
so only P1/P2 evidence is comparable.
"""

from __future__ import annotations

import argparse
import json
import sys
from urllib.parse import urlparse


def wec_evidence(wec: dict) -> tuple[set[str], set[str]]:
    cookies = {c.get("name", "") for c in wec.get("cookies", []) if c.get("name")}
    hosts: set[str] = set()
    for b in wec.get("beacons", []):
        h = urlparse(b.get("url", "")).hostname
        if h:
            hosts.add(h)
    for h in (wec.get("hosts", {}).get("beacons", {}) or {}).get("thirdParty", []) or []:
        hosts.add(h)
    for h in (wec.get("hosts", {}).get("requests", {}) or {}).get("thirdParty", []) or []:
        hosts.add(h)
    return cookies, hosts


def rulegate_evidence(rg: dict) -> tuple[set[str], set[str]]:
    cookies: set[str] = set()
    hosts: set[str] = set()
    for r in rg.get("results", []):
        if r["rule_id"] == "P1":
            cookies |= {f["detail"].get("name") for f in r["findings"] if f["detail"].get("name")}
        if r["rule_id"] == "P2":
            hosts |= {f["detail"].get("host") for f in r["findings"] if f["detail"].get("host")}
    return cookies, hosts


def compare(wec: dict, rg: dict) -> dict:
    wc, wh = wec_evidence(wec)
    rc, rh = rulegate_evidence(rg)
    return {
        "cookies": {"both": sorted(wc & rc), "only_wec": sorted(wc - rc), "only_rulegate": sorted(rc - wc)},
        "hosts": {"both": sorted(wh & rh), "only_wec": sorted(wh - rh), "only_rulegate": sorted(rh - wh)},
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("wec_json")
    ap.add_argument("rulegate_json")
    a = ap.parse_args(argv)
    with open(a.wec_json, encoding="utf-8") as f:
        wec = json.load(f)
    with open(a.rulegate_json, encoding="utf-8") as f:
        rg = json.load(f)
    res = compare(wec, rg)
    for kind in ("cookies", "hosts"):
        print(f"\n{kind}")
        for k, v in res[kind].items():
            print(f"  {k:<14} {len(v):>3}  {', '.join(v) if v else '—'}")
    print("\nΣημείωση: τα 'only_wec' hosts περιλαμβάνουν και μη-tracker τρίτους (CDN, fonts). "
          "Το RuleGate αναφέρει μόνο γνωστούς trackers. Οι διαφορές στα cookies συνήθως οφείλονται σε timing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

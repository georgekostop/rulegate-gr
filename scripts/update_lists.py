"""Refresh the bundled tracker / cookie databases.

  poetry run python scripts/update_lists.py                      # download + rebuild (EasyList/EasyPrivacy + OCD)
  poetry run python scripts/update_lists.py --source tracker-radar   # ALSO build the optional Tracker Radar file
  poetry run python scripts/update_lists.py --from DIR           # rebuild from files already downloaded into DIR

Sources
  EasyPrivacy + EasyList (easylist.to)       CC BY-SA 3.0 / GPLv3  -> data/lists/easylist.min.json.gz  (bundled)
  Open Cookie Database (jkwakman)            Apache-2.0            -> data/lists/ocd.min.json           (bundled)
  DuckDuckGo Tracker Radar blocklist (TDS)   CC BY-NC-SA 4.0       -> data/lists/tds.min.json  (optional, NOT bundled:
                                                                      non-commercial licence; richer vendor names)

Everything is trimmed to what the rules need (domain -> vendor/category/kind,
cookie name -> platform/class). Curated lists in data/trackers.py and
data/cookies.py keep precedence (path-qualified entries, Greek CMPs, explicit
judgement calls).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

EASYPRIVACY_URL = "https://easylist.to/easylist/easyprivacy.txt"
EASYLIST_URL = "https://easylist.to/easylist/easylist.txt"
TDS_URL = "https://staticcdn.duckduckgo.com/trackerblocking/v5/current/extension-tds.json"
OCD_URL = "https://raw.githubusercontent.com/jkwakman/Open-Cookie-Database/master/open-cookie-database.csv"
OUT = Path(__file__).resolve().parent.parent / "rulegate_gr" / "data" / "lists"

# ---- EasyList / EasyPrivacy: keep only whole-domain network rules
_RULE = re.compile(r"^\|\|([a-z0-9][a-z0-9.-]*\.[a-z]{2,63})\^(?:\$([a-z0-9,=~_-]+))?$", re.I)
_OK_OPTIONS = {"third-party", "3p", "script", "image", "xmlhttprequest", "xhr", "subdocument", "frame",
               "object", "media", "other", "ping", "websocket", "document", "important", "popup", "font", "stylesheet"}


def parse_filter_list(text: str) -> set[str]:
    domains: set[str] = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "!#[" or line.startswith("@@"):
            continue
        m = _RULE.match(line)
        if not m:
            continue
        opts = {o for o in (m[2] or "").lower().split(",") if o}
        if opts - _OK_OPTIONS:  # domain=..., ~third-party, badfilter, ... -> too specific, skip
            continue
        domains.add(m[1].lower())
    # drop subdomains whose parent is already listed (suffix matching covers them)
    pruned = set()
    for d in sorted(domains, key=lambda s: s.count(".")):
        labels = d.split(".")
        if any(".".join(labels[i:]) in pruned for i in range(1, len(labels) - 1)):
            continue
        pruned.add(d)
    return pruned


def build_easylist(easyprivacy: str, easylist: str) -> dict:
    out: dict[str, list] = {}
    for d in parse_filter_list(easylist):
        out[d] = [d, "marketing", "tracker"]       # EasyList = ad servers / ad tracking
    for d in parse_filter_list(easyprivacy):
        out[d] = [d, "analytics", "tracker"]       # EasyPrivacy = analytics / tracking (wins when in both)
    return {"source": f"{EASYPRIVACY_URL} + {EASYLIST_URL}",
            "license": "CC BY-SA 3.0 (EasyList authors, https://easylist.to); also available under GPLv3",
            "built": date.today().isoformat(), "domains": out}


# ---- Tracker Radar (optional)
MARKETING = {"Ad Motivated Tracking", "Advertising", "Action Pixels", "Ad Fraud"}
ANALYTICS = {"Analytics", "Audience Measurement", "Third-Party Analytics Marketing", "Session Replay"}
MIXED = {"Embedded Content", "Content Delivery", "Social Network", "Social - Share", "Social - Comment",
         "Federated Login", "SSO", "Online Payment", "Support Chat Widget", "Badge", "Tag Manager"}


def build_tds(raw: dict) -> dict:
    out: dict[str, list] = {}
    for domain, t in raw["trackers"].items():
        cats = set(t.get("categories") or [])
        owner = (t.get("owner") or {}).get("displayName") or (t.get("owner") or {}).get("name") or domain
        if "Tag Manager" in cats:
            kind, cat = "tag_manager", "tag-manager"
        elif cats & MIXED and t.get("default") != "block":
            continue  # multi-purpose host: only path-qualified curated entries may flag it
        elif cats & MARKETING:
            kind, cat = "tracker", "marketing"
        elif cats & ANALYTICS:
            kind, cat = "tracker", "analytics"
        elif t.get("default") == "block":
            kind, cat = "tracker", "tracking"
        else:
            continue
        out[domain.lower()] = [owner, cat, kind]
    return {"source": TDS_URL, "license": "CC BY-NC-SA 4.0 (DuckDuckGo Tracker Radar) - NON-COMMERCIAL",
            "built": date.today().isoformat(), "domains": out}


# ---- Open Cookie Database
OCD_CLASS = {"Marketing": "tracking", "Analytics": "tracking", "Personalization": "tracking",
             "Necessary": "essential", "Security": "essential", "Functional": "functional"}


def build_ocd(rows: list[dict]) -> dict:
    exact: dict[str, list] = {}
    prefix: dict[str, list] = {}
    for r in rows:
        name = (r.get("Cookie / Data Key name") or "").strip()
        cls = OCD_CLASS.get((r.get("Category") or "").strip())
        if not name or not cls or len(name) < 2:
            continue
        entry = [r.get("Platform", "").strip(), cls, (r.get("Category") or "").strip()]
        target = prefix if (r.get("Wildcard match") or "0").strip() == "1" else exact
        target.setdefault(name, entry)  # first occurrence wins
    return {"source": OCD_URL, "license": "Apache-2.0 (Open Cookie Database)",
            "built": date.today().isoformat(), "exact": exact, "prefix": prefix}


def _fetch(url: str, dest: Path) -> None:
    if dest.exists():
        return
    print(f"download {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "RuleGateGR-update-lists"})
    with urllib.request.urlopen(req, timeout=120) as r, dest.open("wb") as f:
        f.write(r.read())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", help="directory with already downloaded source files")
    ap.add_argument("--source", choices=["easylist", "tracker-radar", "all"], default="easylist",
                    help="which host list(s) to build (default: easylist; tracker-radar is non-commercial)")
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    src = Path(a.src) if a.src else OUT / "_raw"
    src.mkdir(exist_ok=True)
    want_easy = a.source in ("easylist", "all")
    want_tds = a.source in ("tracker-radar", "all")

    if want_easy:
        _fetch(EASYPRIVACY_URL, src / "easyprivacy.txt")
        _fetch(EASYLIST_URL, src / "easylist.txt")
        data = build_easylist((src / "easyprivacy.txt").read_text(encoding="utf-8", errors="replace"),
                              (src / "easylist.txt").read_text(encoding="utf-8", errors="replace"))
        with gzip.open(OUT / "easylist.min.json.gz", "wt", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        print(f"easylist.min.json.gz: {len(data['domains'])} domains")
    if want_tds:
        _fetch(TDS_URL, src / "tds.json")
        tds = build_tds(json.loads((src / "tds.json").read_text(encoding="utf-8")))
        (OUT / "tds.min.json").write_text(json.dumps(tds, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"tds.min.json: {len(tds['domains'])} domains (NON-COMMERCIAL licence, not bundled)")

    _fetch(OCD_URL, src / "ocd.csv")
    with (src / "ocd.csv").open(encoding="utf-8", newline="") as f:
        ocd = build_ocd(list(csv.DictReader(f)))
    (OUT / "ocd.min.json").write_text(json.dumps(ocd, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"ocd.min.json: {len(ocd['exact'])} exact + {len(ocd['prefix'])} prefix cookie names")

    if not a.src:
        for p in src.iterdir():
            p.unlink()
        src.rmdir()
    return 0


if __name__ == "__main__":
    sys.exit(main())

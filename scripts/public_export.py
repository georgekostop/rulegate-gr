"""Build the public copy of the project: code, tests, guide and results without the names of the scanned sites.

    python scripts/public_export.py --out ../rulegate-gr-public --map ../rulegate-gr-private/site_map.csv

What goes out:
  * the code, the tests, the examples, the guide, the CI workflows and the build files, as committed (git ls-files);
  * the overlay in public/ (README.md, HISTORY.md, evaluation/README.md), which replaces the private versions;
  * the results with every scanned site replaced by a code (site-3f9a1c). Labels, hand-check answers and A/B results
    keep their numbers; per-site reports, screenshots, site lists and census reports stay in the private repo.

The codes are a keyed hash of the domain. The key and the code -> domain table go to --map, outside both repos, so a
reviewer can be shown which site a code stands for without that table ever being published.

At the end every text file of the copy is searched for any domain that was scanned (all census lists, labelled sets,
samples, the hand check). One hit and the export fails with the file and the line.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "evaluation"
OVERLAY = ROOT / "public"

KEEP_TOP = {".dockerignore", ".gitignore", "Dockerfile", "LICENSE", "pyproject.toml", "poetry.lock", "poetry.toml",
            "requirements.txt", "RUN_FROM_SOURCE.md"}
KEEP_DIRS = ("rulegate_gr/", "tests/", "examples/", "demo_repo/", ".github/", "installer/")
KEEP_SCRIPTS = {"update_lists.py", "build_laws.py", "census.py", "census_summary.py", "cc_gr_domains.py", "evaluate.py",
                "ab_test.py", "stability.py", "crosscheck.py", "cookie_origin.py", "public_export.py", "manual_pack.py", "compare_wec.py"}
# the independent labeler the tool was checked against: its code is published, its site lists are not
KEEP_FILES = {"evaluation/validation/truth_labeler.py", "evaluation/labels.example.csv"}
# results that are published, each through a transform below
CSV_RESULTS = {  # file -> column that names the site
    "labels.csv": "url", "labels_sample31.csv": "url", "manual_round3.csv": "url", "decisions_round2.csv": "url",
    "manual_disagreements.csv": "url", "manual10/manual10_apantiseis.csv": "site",
    "validation/cross300_disagreements.csv": "url",
}
# free-text columns that may describe a site in its own words (banner text, cookie names made of the brand): dropped
DROP_COLUMNS = {"tool_findings", "how_to_check", "labeler_note"}
JSON_RESULTS = ["metrics.json", "ab/ab_results.json", "ab_settle/ab_results.json"]
MD_RESULTS = ["AB_TEST.md", "MANUAL_CHECK.md", "census/summary.md", "census/summary_tail.md"]
SITE_LISTS = ["census/sites_gr_1000.txt", "census/sites_gr_tail.txt", "census/sites_gr_cc_all.txt", "census/sites_gr_cc.txt",
              "manual_sites.txt", "sites_labelled.txt", "sites_round2.txt", "beta_sites.txt", "validation/sites.txt",
              "validation/sites_cross300.txt", "validation/sites_new.txt", "validation/sites_round2.txt",
              "validation/sites_round2b.txt"]
# private files a published text points to, and what the pointer becomes
TEXT_FIXES = {
    "evaluation/AB_TEST.md": [
        ("(οι έξι επαναλήψεις του CHANGELOG", "(οι έξι επαναλήψεις του [ιστορικού](../HISTORY.md)"),
        ("Ο χειροκίνητος γύρος από άνθρωπο δεν έχει γίνει.",
         "Ο έλεγχος από άνθρωπο έγινε αργότερα, σε 10 sites (03.12.2026, βλ. [README](README.md))."),
    ],
    "pyproject.toml": [("/blob/main/CHANGELOG.md", "/blob/main/HISTORY.md")],
}

SECOND_LEVEL = {"com", "gov", "org", "edu", "net", "co", "ac"}
# a host, also with the leading dot of a cookie domain (.site.gr), which goes with it
HOST_RE = re.compile(r"(?<![\w-])\.?((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w-])", re.I)
URL_RE = re.compile(r"https?://([^/\s\"'<>|,;)]+)", re.I)
TEXT_EXT = {".py", ".md", ".txt", ".json", ".csv", ".yml", ".yaml", ".toml", ".html", ".js", ".css", ".ps1", ".iss",
            ".isl", ".spec", ".cfg", ".ini", ".svg", ""}


def registrable(host: str) -> str:
    host = host.lower().strip().strip(".")
    host = host.split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in SECOND_LEVEL:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def scanned_domains() -> set[str]:
    """Every site that was ever a scan target: the census lists, the labelled sets, the samples, the hand check."""
    found: set[str] = set()
    for rel in SITE_LISTS:
        p = EVAL / rel
        if p.exists():
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip().split(",")[-1] if "," in line else line.strip()
                if line and not line.startswith("#"):
                    m = URL_RE.search(line)
                    found.add(registrable(m.group(1) if m else line))
    for rel, col in CSV_RESULTS.items():
        for row in _rows(EVAL / rel):
            if row.get(col):
                m = URL_RE.search(row[col])
                found.add(registrable(m.group(1) if m else row[col]))
    for p in (EVAL / "manual10" / "reports").glob("*.json"):
        d = json.loads(p.read_text(encoding="utf-8"))
        for k in ("url", "final_url"):
            m = URL_RE.search(d.get(k) or "")
            if m:
                found.add(registrable(m.group(1)))
    return {d for d in found if "." in d}


def _rows(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return list(csv.DictReader(io.StringIO(p.read_text(encoding="utf-8-sig"))))


class Codes:
    def __init__(self, key: str):
        self.key, self.used = key, {}

    def __call__(self, domain: str) -> str:
        d = registrable(domain)
        code = "site-" + hashlib.sha256((self.key + d).encode()).hexdigest()[:6]
        self.used[code] = d
        return code


def scrub_text(text: str, domains: set[str], code: Codes) -> str:
    """Every URL or bare host whose registrable domain was scanned becomes the site's code."""
    def url(m):
        host = m.group(1)
        return code(host) if registrable(host) in domains else m.group(0)

    text = re.sub(r"https?://([^/\s\"'<>|,;)]+)/?", lambda m: url(m) if registrable(m.group(1)) in domains else m.group(0), text)
    return HOST_RE.sub(lambda m: code(m.group(1)) if registrable(m.group(1)) in domains else m.group(0), text)


def export_csv(src: Path, dst: Path, col: str, domains: set[str], code: Codes) -> None:
    rows = _rows(src)
    if not rows:
        return
    cols = [c for c in rows[0] if c not in DROP_COLUMNS]
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for r in rows:
        r = dict(r)
        m = URL_RE.search(r[col])
        site = registrable(m.group(1) if m else r[col])
        r[col] = code(site)
        # the site's own name also turns up without the domain (_vigoshop_session, «Skroutz»): it becomes the code too
        brand = re.compile(re.escape(site.split(".")[0]), re.I) if len(site.split(".")[0]) >= 4 else None
        for c in cols:
            if c != col and r.get(c):
                r[c] = scrub_text(r[c], domains, code)
                if brand:
                    r[c] = brand.sub(r[col], r[c])
        w.writerow(r)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("﻿" + out.getvalue(), encoding="utf-8")


def leaks(out: Path, domains: set[str]) -> list[str]:
    hits = []
    for p in out.rglob("*"):
        if not p.is_file() or ".git" in p.parts or p.suffix.lower() not in TEXT_EXT:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for m in HOST_RE.finditer(line):
                if registrable(m.group(1)) in domains:
                    hits.append(f"{p.relative_to(out)}:{n}: {m.group(1)}")
        # file names made of a domain (www_site_gr.json)
        stem = p.stem.lower().replace("_", ".")
        if registrable(stem) in domains and "." in stem:
            hits.append(f"{p.relative_to(out)}: file name")
    return hits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="empty folder for the public copy")
    ap.add_argument("--map", required=True, help="CSV with code -> domain and the key, kept outside both repos")
    ap.add_argument("--check-only", action="store_true", help="only search an existing copy for scanned domains")
    args = ap.parse_args()
    out, mapf = Path(args.out).resolve(), Path(args.map).resolve()
    domains = scanned_domains()
    print(f"{len(domains):,} scanned domains to keep out")

    if not args.check_only:
        if out.exists() and any(p.name != ".git" for p in out.iterdir()):
            for p in out.iterdir():
                if p.name != ".git":
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
        out.mkdir(parents=True, exist_ok=True)
        key = mapf.read_text(encoding="utf-8").splitlines()[0].split(",", 1)[1] if mapf.exists() else secrets.token_hex(16)
        code = Codes(key)

        files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
        for rel in filter(None, files):
            keep = (rel in KEEP_TOP or rel in KEEP_FILES or rel.startswith(KEEP_DIRS)
                    or (rel.startswith("scripts/") and Path(rel).name in KEEP_SCRIPTS))
            if keep:
                dst = out / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / rel, dst)

        for rel, col in CSV_RESULTS.items():
            export_csv(EVAL / rel, out / "evaluation" / rel, col, domains, code)
        for rel in JSON_RESULTS + MD_RESULTS:
            src = EVAL / rel
            if src.exists():
                dst = out / "evaluation" / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(scrub_text(src.read_text(encoding="utf-8"), domains, code), encoding="utf-8")
        for rel, fixes in TEXT_FIXES.items():
            p = out / rel
            text = p.read_text(encoding="utf-8")
            for old, new in fixes:
                if old not in text:
                    raise SystemExit(f"{rel}: text to fix not found: {old}")
                text = text.replace(old, new)
            p.write_text(text, encoding="utf-8")
        if OVERLAY.exists():
            for p in OVERLAY.rglob("*"):
                if p.is_file():
                    dst = out / p.relative_to(OVERLAY)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(p, dst)

        mapf.parent.mkdir(parents=True, exist_ok=True)
        with mapf.open("w", encoding="utf-8", newline="") as f:
            f.write(f"key,{key}\n")
            for c, d in sorted(code.used.items(), key=lambda x: x[1]):
                f.write(f"{c},{d}\n")
        print(f"{len(code.used)} codes written to {mapf}")

    hits = leaks(out, domains)
    for h in hits[:200]:
        print("LEAK", h)
    print(f"{len(hits)} leaks" if hits else "no scanned domain in the public copy")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())

"""rulegate-gr scan <url>   -> audit report, exit 0
rulegate-gr gate <url>   -> same scan, exit 1 if any blocker fails (for CI)
rulegate-gr gate --serve ./public [path]  -> serve a static site locally and gate it

Options: --pages N, --settle ms, --observe ms, --timeout ms, --retries N, --max-seconds S, --mobile,
         --include-subdomains, --no-robots, --json FILE, --html FILE, --simple FILE, --config rulegate.yml,
         --anonymize [--label DOMAIN] [--redact WORD]: the report does not name the scanned site
A ./rulegate.yml in the working directory is picked up automatically.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading

from playwright.sync_api import Error as PWError

from . import config as cfgmod
from .anonymize import anonymize
from .report_html import render
from .report_simple import render_simple
from .scanner import ScanTimeout, __version__, scan
from .serve import LocalSite

ICON = {"pass": "PASS", "fail": "FAIL", "warn": "WARN", "info": "INFO", "skipped": "----"}


def _print_report(report) -> None:
    pages = report.meta.get("pages") or []
    extra = f"  ·  {len(pages)} σελίδες" if len(pages) > 1 else ""
    if report.meta.get("viewport") == "mobile":
        extra += "  ·  mobile"
    cfg = (report.meta.get("config") or {}).get("source")
    print(f"\nRuleGate GR {__version__}  ·  {report.final_url}  ·  {report.scanned_at}{extra}"
          + (f"  ·  {cfg}" if cfg else "") + "\n")
    for r in report.results:
        tag = ICON[r.status]
        print(f"[{tag}] {r.rule_id:<5} {r.title}  ({r.severity})")
        if r.status == "skipped" and r.findings:
            print(f"        ({r.findings[0].message})")
        if r.status in ("fail", "warn", "info"):
            if r.status != "info":
                print(f"        νομική βάση: {'; '.join(r.legal_basis)}")
            for f in r.findings:
                tp = "  [3rd-party]" if f.detail.get("third_party") else ""
                t = f"  @{f.detail['t_ms']}ms" if "t_ms" in f.detail else ""
                print(f"        - {f.message}{tp}{t}")
    blocked = report.meta.get("robots_blocked") or []
    if blocked:
        print(f"robots.txt: {len(blocked)} σελίδες δεν σαρώθηκαν")
    print("Δεν ελέγχθηκαν: " + "; ".join(report.meta.get("not_checked") or []))
    print("Τα ευρήματα είναι ενδείξεις μη συμμόρφωσης με παραπομπή σε άρθρο, όχι νομική γνώμη.\n")


def _demo(args) -> str | None:
    """--demo NAME: serve a bundled test site, declared an e-shop (no path or file to give). None = no --demo."""
    name = getattr(args, "demo", None)
    if not name:
        return None
    from .webui._targets import DEMO, DEMO_SCENARIOS
    label, scope = DEMO_SCENARIOS[name]
    args.serve = str(DEMO / name)
    if not args.scope:
        args.scope = scope
    print(f"Ιστότοπος δοκιμής: {label}")
    return label


def _run(args) -> int:
    _demo(args)
    try:
        cfg = cfgmod.load(args.config)
    except cfgmod.ConfigError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    if args.scope:   # who runs the site, given on the command line: no rulegate.yml needed
        cfg.a11y_scope = args.scope
    settle = args.settle if args.settle is not None else (cfg.settle_ms if cfg.settle_ms is not None else 3000)
    pages = args.pages if args.pages is not None else (cfg.pages or 1)
    mobile = args.mobile or cfg.mobile
    subs = args.include_subdomains or cfg.include_subdomains

    url = args.url or ""
    # --serve/--demo: a local static site has nothing that loads late, so no observation floor
    observe = args.observe if args.observe is not None else (0 if args.serve else 15000)
    opts = dict(settle=settle, observe=observe, pages=pages, mobile=mobile, include_subdomains=subs,
                timeout=args.timeout, retries=args.retries, respect_robots=not args.no_robots,
                max_seconds=args.max_seconds, runs=getattr(args, "runs", 1))
    if args.serve:
        with LocalSite(args.serve) as base:
            return _run_url(args, base + "/" + url.lstrip("/"), cfg, opts)
    if not url:
        print("ERROR: δώσε URL ή --serve <φάκελος>", file=sys.stderr)
        return 2
    from .webui._targets import normalize_url   # www.site.gr -> https://www.site.gr/, as in the app
    try:
        url = normalize_url(url)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    return _run_url(args, url, cfg, opts)


def scan_with_deadline(deadline: float, **kw):
    """Run scan() in a worker thread; give up after `deadline` seconds (a hung page must not hang CI).
    Returns the Report, or raises TimeoutError. The abandoned worker is a daemon thread and
    the Playwright driver exits with the process."""
    box: dict = {}

    def work():
        try:
            box["report"] = scan(**kw)
        except BaseException as e:  # noqa: BLE001 - re-raised in the main thread
            box["error"] = e
    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(deadline + 30)  # the in-scanner watchdog fires first; this is the belt to its braces
    if t.is_alive():
        raise TimeoutError(f"η σάρωση δεν ολοκληρώθηκε σε {deadline:.0f} δευτερόλεπτα")
    if "error" in box:
        raise box["error"]
    return box["report"]


def majority_report(reports: list):
    """Several runs of the same site -> one report whose status per rule is the majority vote.
    Findings come from the latest run that carries the majority status. meta["runs"] records the
    per-run statuses and which rules were unstable (timing, sampling, A/B variants)."""
    if len(reports) == 1:
        return reports[0]
    base = reports[-1]
    statuses: dict[str, list[str]] = {}
    unstable: list[str] = []
    for res in base.results:
        runs = [r.result(res.rule_id) for r in reports]
        statuses[res.rule_id] = runs
        winner = max(set(runs), key=lambda s: (runs.count(s), -runs[::-1].index(s)))  # tie -> latest run
        if len(set(runs)) > 1:
            unstable.append(res.rule_id)
        if winner != res.status:
            src = next(r for r in reversed(reports) if r.result(res.rule_id) == winner)
            res.status, res.findings = winner, src.get(res.rule_id).findings
    base.meta["runs"] = {"n": len(reports), "statuses": statuses, "unstable": unstable}
    return base


def _run_url(args, url: str, cfg, o: dict) -> int:
    try:
        reports = []
        for _ in range(max(1, o.get("runs", 1))):
            reports.append(scan_with_deadline(o["max_seconds"], url=url, settle_ms=o["settle"], timeout_ms=o["timeout"],
                                              max_pages=max(1, o["pages"]), config=cfg, mobile=o["mobile"],
                                              include_subdomains=o["include_subdomains"],
                                              respect_robots=o["respect_robots"], retries=max(0, o["retries"]),
                                              max_seconds=o["max_seconds"], observe_ms=o["observe"]))
        report = majority_report(reports)
        if report.meta.get("runs", {}).get("unstable"):
            print(f"Ασταθείς κανόνες σε {len(reports)} επαναλήψεις (πλειοψηφία): "
                  + ", ".join(report.meta["runs"]["unstable"]))
    except (TimeoutError, ScanTimeout) as e:
        print(f"ERROR: {e} ({url}). Δοκίμασε --max-seconds μεγαλύτερο ή --pages 1.", file=sys.stderr)
        return 2
    except PWError as e:
        first = str(e).splitlines()[0]
        print(f"ERROR: δεν φόρτωσε το {url}: {first}", file=sys.stderr)
        return 2  # distinct from 1 so CI can tell "unreachable" from "non-compliant"
    if args.anonymize:
        anonymize(report, args.label, args.redact or ())
    _print_report(report)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
        print(f"JSON report: {args.json}")
    if args.html:
        with open(args.html, "w", encoding="utf-8") as f:
            f.write(render(report))
        print(f"HTML report: {args.html}")
    if getattr(args, "simple", None):
        with open(args.simple, "w", encoding="utf-8") as f:
            f.write(render_simple(report))
        print(f"Απλή αναφορά: {args.simple}")

    if args.mode == "gate":
        if report.meta.get("challenge"):
            print(f"GATE: ΔΕΝ ΑΞΙΟΛΟΓΗΘΗΚΕ (σελίδα ελέγχου bot / αποκλεισμός: {report.meta['challenge']}) → exit 2")
            return 2
        if report.blockers:
            ids = ", ".join(r.rule_id for r in report.blockers)
            print(f"GATE: BLOCKED ({ids}) → exit 1")
            return 1
        print("GATE: PASSED → exit 0")
    return 0


DEMO_NAMES = ["before", "after"]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles: Greek + «» in output
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="rulegate-gr", description=f"RuleGate GR {__version__}")
    ap.add_argument("--version", action="version", version=f"rulegate-gr {__version__}")
    sub = ap.add_subparsers(dest="mode", required=True)
    for mode, help_ in (("scan", "audit any website (report only)"),
                        ("gate", "CI gate: exit 1 on blocker violations")):
        sp = sub.add_parser(mode, help=help_)
        sp.add_argument("url", nargs="?", help="URL to scan (or a path under --serve)")
        sp.add_argument("--serve", metavar="DIR",
                        help="serve DIR on 127.0.0.1 and scan it (static sites in CI / pre-commit)")
        sp.add_argument("--demo", choices=DEMO_NAMES, metavar="NAME",
                        help="scan a bundled test site, offline: " + ", ".join(DEMO_NAMES))
        sp.add_argument("--scope", choices=["public", "eaa", "none"],
                        help="who runs the site, for accessibility: public body (ν. 4727/2020), "
                             "e-shop/EAA (ν. 4994/2022) or none; overrides rulegate.yml")
        sp.add_argument("--config", metavar="FILE", help="optional rulegate.yml (default: ./rulegate.yml if present)")
        sp.add_argument("--json", metavar="FILE", help="write JSON report to FILE")
        sp.add_argument("--html", metavar="FILE", help="write self-contained HTML report to FILE")
        sp.add_argument("--simple", metavar="FILE",
                        help="write the simple report to FILE: the same findings in plain Greek, for a non-expert reader")
        sp.add_argument("--anonymize", action="store_true",
                        help="do not name the scanned site in the output: its domain becomes --label, its name «site»")
        sp.add_argument("--label", default=None, metavar="DOMAIN",
                        help="with --anonymize: the pseudonym for the site's domain (default: its type as the scan saw it, e.g. e-shop.example, else site.example)")
        sp.add_argument("--redact", action="append", metavar="WORD",
                        help="with --anonymize: one more name of the site to hide (its Greek name), or a domain of "
                             "its own (its CDN); repeatable")
        sp.add_argument("--settle", type=int, default=None, help="ms to wait after load (default 3000)")
        sp.add_argument("--observe", type=int, default=None,
                        help="watch each page at least this many ms from navigation, before and after reject "
                             "(default 15000; 0 with --serve/--demo)")
        sp.add_argument("--timeout", type=int, default=30000, help="navigation timeout in ms (default 30000)")
        sp.add_argument("--retries", type=int, default=1, help="retries on navigation errors (default 1)")
        sp.add_argument("--max-seconds", type=float, default=300,
                        help="give up (exit 2) if the whole scan takes longer (default 300)")
        sp.add_argument("--pages", type=int, default=None,
                        help="crawl up to N same-site pages for accessibility checks (default 1)")
        sp.add_argument("--include-subdomains", action="store_true",
                        help="treat shop.site.gr as part of www.site.gr when crawling")
        sp.add_argument("--mobile", action="store_true", help="emulate a phone (390×844, touch) instead of desktop")
        sp.add_argument("--no-robots", action="store_true", help="ignore robots.txt when crawling")
        sp.add_argument("--runs", type=int, default=1,
                        help="scan N times and take the majority status per rule (timing / sampling noise), default 1")
    args = ap.parse_args(argv)
    return _run(args)


if __name__ == "__main__":
    sys.exit(main())

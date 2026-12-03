"""Which response set each pre-consent cookie? Evidence for disputed P1 labels.

  poetry run python scripts/cookie_origin.py https://www.example.gr/ https://shop.example.com/ -o evaluation/cookie_origin.json

Fresh context, zero clicks, settle, then for every cookie in the jar: the Set-Cookie response
that created it (host, resource type, frame, time), or "JS/άγνωστο" when it was written by script
(document.cookie) and no header matched. Third-party iframes (YouTube, reCAPTCHA) show up as a
cookie whose setter host differs from the page host: that is how a human tells "the site embeds
a video" from "the site runs a tracker" — the rule treats both as the site's choice.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Error as PWError
from playwright.sync_api import sync_playwright

from rulegate_gr.data.cookies import classify
from rulegate_gr.scanner import VIEWPORTS


def origin_scan(url: str, settle_ms: int, timeout_ms: int) -> dict:
    setters: list[dict] = []
    t0 = time.monotonic()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(locale="el-GR", timezone_id="Europe/Athens", **VIEWPORTS["desktop"])

        def on_response(resp):
            try:
                for h in resp.headers_array():
                    if h["name"].lower() == "set-cookie":
                        name = h["value"].split("=", 1)[0].strip()
                        try:
                            frame_url = resp.frame.url
                        except PWError:
                            frame_url = ""
                        setters.append({"cookie": name, "host": urlparse(resp.url).hostname or "",
                                        "url": resp.url[:160], "type": resp.request.resource_type,
                                        "frame_host": urlparse(frame_url).hostname or "",
                                        "t_ms": int((time.monotonic() - t0) * 1000)})
            except PWError:
                pass

        ctx.on("response", on_response)
        page = ctx.new_page()
        try:
            page.goto(url, wait_until="load", timeout=timeout_ms)
        except PWError as e:
            print(f"  load: {str(e).splitlines()[0][:100]}", file=sys.stderr)
        try:
            page.wait_for_load_state("networkidle", timeout=10000)
        except PWError:
            pass
        page.wait_for_timeout(settle_ms)
        cookies = ctx.cookies()
        final_url = page.url
        page_host = urlparse(final_url).hostname or ""
        frames = [{"url": f.url[:160], "host": urlparse(f.url).hostname or ""} for f in page.frames if f != page.main_frame]
        browser.close()

    rows = []
    for c in cookies:
        cls, label = classify(c["name"])
        by = [s for s in setters if s["cookie"] == c["name"]]
        rows.append({
            "name": c["name"], "domain": c["domain"], "class": cls, "label": label,
            "http_only": c.get("httpOnly"), "expires_days": (round((c["expires"] - time.time()) / 86400, 1) if c.get("expires", -1) > 0 else None),
            "set_by": [{k: s[k] for k in ("host", "type", "frame_host", "t_ms")} for s in by[:3]] or None,
            "origin": ("HTTP από " + by[0]["host"] + (f" (σε iframe {by[0]['frame_host']})" if by[0]["frame_host"] and by[0]["frame_host"] != page_host else ""))
                      if by else "JavaScript (document.cookie) ή άγνωστο",
        })
    rows.sort(key=lambda r: ({"tracking": 0, "unknown": 1, "functional": 2, "essential": 3}.get(r["class"], 4), r["name"]))
    return {"url": url, "final_url": final_url, "page_host": page_host, "settle_ms": settle_ms,
            "cookies": rows, "third_party_frames": sorted({f["host"] for f in frames if f["host"] and f["host"] != page_host})}


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--settle", type=int, default=3000)
    ap.add_argument("--timeout", type=int, default=30000)
    ap.add_argument("-o", "--out", help="JSON output")
    a = ap.parse_args(argv)

    results = []
    for url in a.urls:
        print(f"\n== {url}")
        try:
            r = origin_scan(url, a.settle, a.timeout)
        except PWError as e:
            print(f"  ERROR: {str(e).splitlines()[0][:120]}")
            continue
        results.append(r)
        if r["third_party_frames"]:
            print("  iframes τρίτων: " + ", ".join(r["third_party_frames"]))
        for c in r["cookies"]:
            if c["class"] == "essential":
                continue
            print(f"  {c['class']:<10} {c['name']:<32} @{c['domain']:<24} {c['origin']}  [{c['label']}]")
        ess = [c["name"] for c in r["cookies"] if c["class"] == "essential"]
        if ess:
            print(f"  essential  ({len(ess)}): {', '.join(ess)}")
    if a.out:
        Path(a.out).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nJSON: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

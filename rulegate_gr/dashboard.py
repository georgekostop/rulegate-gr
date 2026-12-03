"""Dashboard (Day 18): one HTML page over many JSON reports (rulegate-gr scan --json)."""

from __future__ import annotations

import json
from html import escape as e
from pathlib import Path

from .models import load_catalog

STATUS = {"pass": "✓", "fail": "✗", "warn": "!", "info": "i", "skipped": "–"}

CSS = """
body{font-family:system-ui,Segoe UI,Roboto,Arial,sans-serif;margin:0;background:#f6f7f9;color:#1b1f23}
main{max-width:1100px;margin:0 auto;padding:24px 16px}h1{font-size:1.4rem}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e1e4e8;font-size:.9rem}
th,td{padding:7px 9px;border-bottom:1px solid #e1e4e8;text-align:center}
td:first-child,th:first-child{text-align:left;word-break:break-all}th{background:#f0f2f5}
.pass{background:#d9f2e3;color:#0b5e2c}.fail{background:#fbd9d9;color:#8a1c1c}.warn{background:#fff1cc;color:#7a5600}
.info{background:#e3ecfb;color:#1d3f7a}.skipped{color:#888}.gate{font-weight:700}
.tot{margin:14px 0;font-size:.95rem}footer{color:#777;font-size:.8rem;margin-top:24px}
"""


def load_reports(paths: list[str | Path]) -> list[dict]:
    out = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            out.append(json.load(f))
    return out


def build(reports: list[dict]) -> str:
    rules = list(load_catalog())
    head = "".join(f"<th>{e(r)}</th>" for r in rules)
    rows = []
    totals = {r: {"fail": 0, "warn": 0, "pass": 0} for r in rules}
    blocked_n = 0
    for rep in sorted(reports, key=lambda r: r.get("final_url", "")):
        by = {r["rule_id"]: r for r in rep["results"]}
        cells = []
        for rid in rules:
            st = by.get(rid, {}).get("status", "skipped")
            n = len(by.get(rid, {}).get("findings", []))
            if st in totals[rid]:
                totals[rid][st] += 1
            title = f"{st}, {n} ευρήματα"
            cells.append(f'<td class="{e(st)}" title="{e(title)}">{STATUS[st]}</td>')
        blocked = rep.get("blocked", False)
        blocked_n += blocked
        gate = '<td class="gate fail">BLOCKED</td>' if blocked else '<td class="gate pass">pass</td>'
        rows.append(f"<tr><td>{e(rep.get('final_url', ''))}<br><small>{e(rep.get('scanned_at', ''))}</small></td>"
                    + "".join(cells) + gate + "</tr>")
    tot_cells = "".join(
        f"<td><span class='fail'>{t['fail']}✗</span> <span class='warn'>{t['warn']}!</span> "
        f"<span class='pass'>{t['pass']}✓</span></td>" for t in totals.values())
    return f"""<!doctype html><html lang="el"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>RuleGate GR · Dashboard</title>
<style>{CSS}</style></head><body><main>
<h1>RuleGate GR · Dashboard</h1>
<div class="tot">{len(reports)} sites · {blocked_n} θα μπλοκάρονταν στο gate</div>
<table><thead><tr><th>Site</th>{head}<th>Gate</th></tr></thead>
<tbody>{"".join(rows)}</tbody>
<tfoot><tr><th>Σύνολο (✗ fail / ! warn / ✓ pass)</th>{tot_cells}<th>{blocked_n}/{len(reports)}</th></tr></tfoot></table>
<footer>✓ pass · ✗ fail · ! warn · i info · – skipped. Παράχθηκε από αρχεία JSON του <code>rulegate-gr scan --json</code>.</footer>
</main></body></html>
"""

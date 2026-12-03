"""Manual-check pack: one HTML page with exactly what the tool saw per site and rule, plus an empty truth CSV.

  poetry run python scripts/manual_pack.py evaluation/manual_sites.csv -o evaluation/manual_pack.html --csv evaluation/manual_round3.csv

Input: the CSV of scripts/manual_sample.py (url, stratum, report). For every site the JSON report is copied into
--reports-out (default evaluation/reports) so that scripts/evaluate.py finds it after the truth CSV is applied
with scripts/apply_review.py --who manual. Protocol: evaluation/MANUAL_CHECK.md.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import shutil
import sys
from pathlib import Path

RULES = ["P1", "P2", "P4", "A11Y", "T1", "T2"]
WHAT_TO_CHECK = {
    "P1": "Application → Cookies, χωρίς κανένα click. Υπάρχει κάθε cookie της λίστας, με αυτό το domain; Είναι analytics/marketing;",
    "P2": "Network, χωρίς click. Έγινε request προς κάθε host της λίστας; Υπάρχουν tracker hosts που ΔΕΝ αναφέρονται;",
    "P4": "Preserve log → πάτα το κουμπί απόρριψης που αναγράφεται → 8 s → reload → 8 s. Ό,τι είναι «μετά» έγινε μετά το κλικ;",
    "A11Y": "axe DevTools → Scan. Violations (όχι Needs review / Best practices) με τους ίδιους κανόνες; ≥1 παραβίαση A/AA;",
    "T1": "Άνοιξε το chat (χωρίς να γράψεις). Είναι bot; Λέει πουθενά ότι είναι ψηφιακός βοηθός/AI; Ήταν ανοιχτό στη φόρτωση;",
    "T2": "Άνοιξε την εικόνα → contentcredentials.org/verify. Δείχνει AI-generated; Υπάρχει ορατή επισήμανση στη σελίδα;",
}

CSS = """body{font:14px/1.45 system-ui,sans-serif;margin:24px;max-width:1200px}h1{font-size:22px}h2{font-size:18px;margin-top:36px;
border-top:2px solid #ccc;padding-top:12px}h3{font-size:15px;margin:18px 0 6px}table{border-collapse:collapse;font-size:13px}
td,th{border:1px solid #ddd;padding:3px 6px;vertical-align:top}th{background:#f3f3f3;text-align:left}.st{display:inline-block;
padding:1px 8px;border-radius:10px;font-weight:600;font-size:12px}.fail{background:#fde2e2}.pass{background:#e2f7e2}
.warn{background:#fff3cd}.skipped{background:#eee}.q{color:#555;font-size:12.5px;margin:2px 0 8px}code{font-size:12px}
.muted{color:#777}"""


def esc(x) -> str:
    return html.escape(str(x if x is not None else ""))


def status_badge(st: str) -> str:
    return f"<span class='st {esc(st)}'>{esc(st).upper()}</span>"


def rule_block(rule: str, res: dict | None, rep: dict) -> str:
    if not res:
        return "<p class=muted>δεν υπάρχει αποτέλεσμα</p>"
    out = [f"<p>{status_badge(res['status'])} <small class=muted>severity {esc(res.get('severity'))}</small></p>",
           f"<p class=q>{esc(WHAT_TO_CHECK[rule])}</p>"]
    fs = res.get("findings") or []
    meta = rep.get("meta", {})
    if rule == "P1":
        rows = [f for f in fs if f.get("detail")]
        if rows:
            out.append("<table><tr><th>cookie</th><th>domain</th><th>κλάση</th><th>ετικέτα</th><th>γράφτηκε από</th><th>3ου</th><th>HttpOnly</th><th>session</th><th>δήλωση CMP</th></tr>")
            for f in rows:
                d = f["detail"]
                out.append(f"<tr><td><code>{esc(d.get('name'))}</code></td><td>{esc(d.get('domain'))}</td><td>{esc(d.get('class'))}</td>"
                           f"<td>{esc(d.get('label'))}</td><td>{esc(d.get('set_by'))}</td><td>{'ναι' if d.get('third_party') else ''}</td>"
                           f"<td>{'ναι' if d.get('http_only') else ''}</td><td>{'ναι' if d.get('session') else ''}</td><td>{esc(d.get('declared'))}</td></tr>")
            out.append("</table>")
    elif rule in ("P2", "P4"):
        if rule == "P4":
            b = meta.get("banner") or {}
            rej = [x["label"] for x in b.get("buttons", []) if x.get("role") == "reject"]
            sl = (b.get("second_layer") or {}) if b else {}
            out.append(f"<p>Κουμπί απόρριψης που πάτησε το εργαλείο: <b>{esc(', '.join(rej) or (sl.get('buttons') if sl.get('reject') else '') or '— (SKIPPED)')}</b>"
                       f" · reject_clicked={esc(meta.get('reject_clicked'))} · reject_error={esc(meta.get('reject_error'))}</p>")
        reqs = [f for f in fs if (f.get("detail") or {}).get("host") or (f.get("detail") or {}).get("vendor")]
        cks = [f for f in fs if (f.get("detail") or {}).get("name")]
        if reqs:
            out.append("<table><tr><th>vendor</th><th>κατηγορία</th><th>host</th><th>URL</th><th>ms</th></tr>")
            for f in reqs:
                d = f["detail"]
                out.append(f"<tr><td>{esc(d.get('vendor'))}</td><td>{esc(d.get('category'))}</td><td><code>{esc(d.get('host'))}</code></td>"
                           f"<td><code>{esc(str(d.get('url', ''))[:110])}</code></td><td>{esc(d.get('t_ms'))}</td></tr>")
            out.append("</table>")
        if cks:
            out.append("<p>Cookies μετά την απόρριψη: " + ", ".join(f"<code>{esc(f['detail']['name'])}</code>@{esc(f['detail'].get('domain'))}" for f in cks) + "</p>")
        if not reqs and not cks:
            out.append("<ul>" + "".join(f"<li>{esc(f['message'])}</li>" for f in fs) + "</ul>")
    elif rule == "A11Y":
        rows = [f for f in fs if (f.get("detail") or {}).get("rule")]
        if rows:
            out.append("<table><tr><th>axe rule</th><th>impact</th><th>WCAG</th><th>στοιχεία</th><th>πρώτα selectors</th></tr>")
            for f in rows:
                d = f["detail"]
                crit = ", ".join(f"{c.get('sc')} ({c.get('level')})" if isinstance(c, dict) else str(c) for c in d.get("criteria") or [])
                out.append(f"<tr><td><a href='{esc(d.get('help_url'))}'>{esc(d.get('rule'))}</a></td><td>{esc(d.get('impact'))}</td><td>{esc(crit)}</td>"
                           f"<td>{esc(d.get('nodes'))}</td><td><code>{esc('; '.join(map(str, (d.get('targets') or [])[:3]))[:160])}</code></td></tr>")
            out.append("</table>")
        law = meta.get("a11y_law") or {}
        sc = meta.get("scope") or {}
        out.append(f"<p class=muted>Νομικό πεδίο: {esc(law.get('severity'))} — {esc(law.get('why'))} · public={esc(sc.get('public'))} eaa={esc(sc.get('eaa'))}</p>")
    else:
        out.append("<ul>" + "".join(
            f"<li>{esc(f['message'])}" + (f" <small class=muted>{esc(json.dumps(f.get('detail'), ensure_ascii=False)[:200])}</small>" if f.get("detail") else "") + "</li>"
            for f in fs) + "</ul>" if fs else "<p class=muted>κανένα εύρημα</p>")
        if rule == "T1":
            out.append(f"<p class=muted>chat vendors: {esc(meta.get('chat_vendors'))}</p>")
        if rule == "T2":
            out.append(f"<p class=muted>εικόνες που ελέγχθηκαν: {esc(meta.get('images_checked'))}</p>")
    return "".join(out)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("sites", help="CSV from scripts/manual_sample.py (url, stratum, report)")
    ap.add_argument("-o", "--out", default="evaluation/manual_pack.html")
    ap.add_argument("--csv", default="evaluation/manual_round3.csv")
    ap.add_argument("--reports-out", default="evaluation/reports", help="where the JSON of each site is copied for evaluate.py")
    ap.add_argument("--reports-dir", default=None, help="read each site's JSON from here (census.py slug names) instead of the CSV column")
    a = ap.parse_args(argv)

    with open(a.sites, encoding="utf-8-sig", newline="") as f:
        sites = [r for r in csv.DictReader(f) if r.get("url")]
    parts = [f"<!doctype html><html lang='el'><head><meta charset='utf-8'><title>Χειροκίνητος έλεγχος</title><style>{CSS}</style></head><body>",
             f"<h1>Χειροκίνητος έλεγχος: {len(sites)} sites × {len(RULES)} κανόνες</h1>",
             "<p>Πρωτόκολλο: <code>evaluation/MANUAL_CHECK.md</code>. Συμπλήρωσε το <code>" + esc(a.csv) + "</code> (truth: fail / pass / unsure, note: τι είδες).</p>",
             "<ol>" + "".join(f"<li><a href='#s{i}'>{esc(s['url'])}</a> <small class=muted>({esc(s.get('stratum'))})</small></li>" for i, s in enumerate(sites)) + "</ol>"]
    rows = []
    Path(a.reports_out).mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(sites):
        if a.reports_dir:
            import re as _re
            host = _re.sub(r"^https?://", "", s["url"], flags=_re.I).split("/")[0].lower()
            s["report"] = str(Path(a.reports_dir) / (_re.sub(r"[^a-z0-9.-]+", "_", host).replace(".", "_") + ".json"))
        rep = json.loads(Path(s["report"]).read_text(encoding="utf-8"))
        by = {r["rule_id"]: r for r in rep["results"]}
        url = rep.get("final_url") or rep["url"]
        # copy for evaluate.py (named by evaluate.slug of the final URL)
        from rulegate_gr.evaluate import slug
        shutil.copy(s["report"], Path(a.reports_out) / f"{slug(url)}.json")
        parts.append(f"<h2 id='s{i}'>{i + 1}. <a href='{esc(url)}'>{esc(url)}</a> <small class=muted>{esc(s.get('stratum'))} · σάρωση {esc(rep.get('scanned_at', ''))[:16]}</small></h2>")
        for rule in RULES:
            res = by.get(rule)
            parts.append(f"<h3>{rule}</h3>" + rule_block(rule, res, rep))
            rows.append({"url": url, "rule": rule, "tool_status": res["status"] if res else "", "truth": "", "note": "", "why": s.get("stratum", "")})
    parts.append("</body></html>")
    Path(a.out).write_text("".join(parts), encoding="utf-8")
    with open(a.csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["url", "rule", "tool_status", "truth", "note", "why"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(sites)} sites, {len(rows)} rows -> {a.out}, {a.csv}; reports copied to {a.reports_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

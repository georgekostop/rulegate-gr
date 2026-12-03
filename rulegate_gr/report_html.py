"""Self-contained HTML report (Day 12): one file, no external assets, Greek.

Audience: the DPO / lawyer / site owner who will not read JSON. Every
finding sits next to its legal basis; evidence (banner text, pages scanned,
chat vendors, images checked) is at the bottom.
"""

from __future__ import annotations

from html import escape as e

STATUS_LABEL = {"pass": "ΠΕΡΝΑ", "fail": "ΕΝΔΕΙΞΗ ΠΑΡΑΒΙΑΣΗΣ", "warn": "ΠΡΟΕΙΔΟΠΟΙΗΣΗ", "info": "ΠΛΗΡΟΦΟΡΙΑ", "skipped": "ΠΑΡΑΛΕΙΦΘΗΚΕ"}
SEVERITY_LABEL = {"blocker": "blocker (μπλοκάρει το gate)", "warning": "warning", "info": "info"}

# detail keys worth showing, with a label; everything else stays in the JSON
DETAIL_KEYS = [
    ("legal_chain", "Νομική αλυσίδα"), ("vendor", "Vendor"), ("host", "Host"), ("name", "Cookie"),
    ("digital_source_type", "Digital source type"), ("src", "Εικόνα"), ("impact", "Impact (axe)"),
    ("nodes", "Στοιχεία"), ("area_ratio", "Λόγος εμβαδού"), ("t_ms", "Χρόνος (ms)"),
    ("help_url", "Οδηγός"), ("pages", "Σελίδες"),
]

CSS = """
body{font-family:system-ui,Segoe UI,Roboto,Arial,sans-serif;margin:0;background:#f6f7f9;color:#1b1f23}
main{max-width:980px;margin:0 auto;padding:24px 16px}
h1{font-size:1.5rem;margin:0 0 4px}h2{font-size:1.15rem;margin:28px 0 8px}
.sub{color:#555;font-size:.9rem;word-break:break-all}
.verdict{display:inline-block;padding:6px 12px;border-radius:6px;font-weight:600;margin:12px 0}
.verdict.ok{background:#d9f2e3;color:#0b5e2c}.verdict.blocked{background:#fbd9d9;color:#8a1c1c}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e1e4e8;font-size:.92rem}
th,td{padding:8px 10px;border-bottom:1px solid #e1e4e8;text-align:left;vertical-align:top}
th{background:#f0f2f5}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;font-size:.8rem;font-weight:600;white-space:nowrap}
.pass{background:#d9f2e3;color:#0b5e2c}.fail{background:#fbd9d9;color:#8a1c1c}.warn{background:#fff1cc;color:#7a5600}
.info{background:#e3ecfb;color:#1d3f7a}.skipped{background:#e9ebee;color:#555}
section.rule{background:#fff;border:1px solid #e1e4e8;border-radius:8px;padding:14px 16px;margin:12px 0}
section.rule h3{margin:0 0 6px;font-size:1.02rem}
.legal{font-size:.85rem;color:#444;margin:4px 0 10px}
details.law{border:1px solid #e1e4e8;border-radius:8px;margin:6px 0;background:#fafbfc}
details.law summary{cursor:pointer;padding:6px 10px;font-size:.85rem;font-weight:600;display:flex;gap:8px;align-items:center}
details.law summary i{width:8px;height:8px;border-radius:50%;background:#8a8f98;flex:none}
details.law.missing summary i{background:#b42318}details.law.review summary i{background:#935f00}details.law.met summary i{background:#0f7a43}
details.law summary a{margin-left:auto;font-weight:400}
.lawbody{padding:4px 12px 12px}
.gap{font-size:.85rem;border-radius:6px;padding:8px 10px;margin:4px 0 8px;background:#f1f3f6}
.gap.missing{background:#fde8e7}.gap.review{background:#fff4d6}.gap.met{background:#e3f6eb}
blockquote.verb{margin:0;padding:8px 12px;border-left:3px solid #4f46e5;background:#fff;font-family:Georgia,serif;font-size:.9rem;line-height:1.6}
blockquote.verb p{margin:0 0 6px}mark.m{background:#fbd5d2}mark.j{background:#fde9b5}
.src{font-size:.75rem;color:#666;margin-top:6px}
.fbr{margin:6px 0 4px;padding:4px 0 4px 10px;border-left:3px solid #cbc1ad;font-size:.82rem;color:#444}
.fbr.violation{border-left-color:#b42318}.fbr.review{border-left-color:#935f00}.fbr.ok{border-left-color:#0f7a43}
.fbr ul{margin:4px 0 0;padding-left:16px}.fbr li{font-family:Georgia,serif;margin:2px 0}
ul.findings{margin:0;padding-left:18px}ul.findings li{margin:6px 0}
.detail{font-size:.8rem;color:#555;margin-left:2px}.detail span{margin-right:10px}
.meta dt{font-weight:600;margin-top:8px}.meta dd{margin:2px 0 0 0;font-size:.9rem;word-break:break-all}
footer{color:#555;font-size:.8rem;margin-top:30px}
@media (prefers-color-scheme: dark){body{background:#0f1115;color:#e6e6e6}table,section.rule{background:#171a21;border-color:#2a2f3a}
th{background:#1f2430}th,td{border-color:#2a2f3a}.sub,.legal,.detail,footer{color:#aaa}.meta dd{color:#ddd}}
"""


def _detail_chips(detail: dict) -> str:
    chips = []
    for key, label in DETAIL_KEYS:
        if key not in detail or detail[key] in (None, "", [], {}):
            continue
        v = detail[key]
        if key == "help_url":
            chips.append(f'<span>{label}: <a href="{e(str(v))}" rel="noopener">axe</a></span>')
        elif key == "pages" and isinstance(v, list):
            chips.append(f"<span>{label}: {len(v)}</span>")
        else:
            chips.append(f"<span>{label}: {e(str(v))}</span>")
    if detail.get("third_party"):
        chips.append("<span>3rd-party</span>")
    return f'<div class="detail">{"".join(chips)}</div>' if chips else ""


GAP_LABEL = {"missing": "Τι έλειπε από αυτό που ζητά ο νόμος", "review": "Θέλει ανθρώπινη κρίση",
             "met": "Τηρήθηκε σε αυτόν τον έλεγχο", "not_checked": "Δεν ελέγχθηκε"}


def _hl(text: str, marks, judge) -> str:
    s = e(text)
    for phrases, cls in ((marks, "m"), (judge, "j")):
        for p in phrases or []:
            ep = e(p)
            if ep and ep in s:
                s = s.replace(ep, f'<mark class="{cls}">{ep}</mark>')
    return s


def _pass_reason_html(r, meta) -> str:
    from .laws import pass_reason
    j = pass_reason(r.rule_id, r.status, meta)
    if not j:
        return ""
    lbl = {"nothing": "Δεν υπήρχε τίποτα να κριθεί", "allowed": "Υπήρχε, αλλά επιτρέπεται"}.get(j.get("case"), "Τι ελέγχθηκε")
    quotes = "".join(f'<li><b>{e(x["short"] or x["cite"])}</b>: «{e(x["sentence"])}»</li>' for x in j["refs"])
    return f'<li><div class="fbr ok"><b>{e(lbl)}:</b> {e(j["why"])}<ul>{quotes}</ul></div></li>'


def _finding_reasons(r, meta) -> list[str]:
    """Per finding: the verdict, why, and the exact sentence(s) of the provisions it rests on."""
    from .laws import judge_finding, refs_for
    as_dict = {"rule_id": r.rule_id, "status": r.status, "legal_basis": r.legal_basis,
               "findings": [{"message": f.message, "detail": f.detail} for f in r.findings]}
    ids = {law["id"] for b in refs_for(as_dict, meta) for law in b["laws"]}
    out = []
    for f in as_dict["findings"]:
        j = judge_finding(r.rule_id, r.status,
                          {**f, "detail": {**(f.get("detail") or {}), "_banner_found": bool((meta.get("banner") or {}).get("found"))}}, ids)
        if not j:
            out.append("")
            continue
        quotes = "".join(f'<li><b>{e(x["short"] or x["cite"])}</b>: «{e(x["sentence"])}»</li>' for x in j["refs"])
        out.append(f'<div class="fbr {e(j["verdict"])}"><b>{e(j["label"])}:</b> {e(j["why"])}<ul>{quotes}</ul></div>')
    return out


def _law_blocks(r, meta) -> str:
    """Each cited provision word for word, the phrase the rule tests marked, and what the site lacked."""
    from .laws import refs_for
    out, seen = [], set()
    for b in refs_for({"rule_id": r.rule_id, "status": r.status, "legal_basis": r.legal_basis,
                       "findings": [{"message": f.message, "detail": f.detail} for f in r.findings]}, meta):
        for law in b["laws"]:
            if law["id"] in seen:
                continue
            seen.add(law["id"])
            kind = law["kind"] if law["text"] else ""
            body = ""
            if law["text"]:
                body = (f'<div class="gap {e(kind)}"><b>{e(GAP_LABEL.get(kind, ""))}:</b> {e(law["gap"])}</div>'
                        f'<blockquote class="verb" lang="el">{"".join(f"<p>{_hl(t, law['mark'], law['judge'])}</p>" for t in law["text"])}</blockquote>')
            note = f' · {e(law["note"])}' if law.get("note") else ""
            src = (f'<div class="src">{"Αυτολεξεί από" if law["text"] else "Πηγή"}: {e(law["source"])}'
                   f'{" · ανάκτηση " + e(law["retrieved"]) if law.get("retrieved") else ""}{note}</div>')
            # the source link sits in the body, not in <summary>: a link inside a control is unreachable for a
            # screen reader (WCAG 4.1.2, axe nested-interactive)
            out.append(f'<details class="law {e(kind)}"><summary><i></i>{e(law["cite"])}</summary>'
                       f'<div class="lawbody">{body}{src}<div class="src"><a href="{e(law["url"])}" target="_blank" '
                       f'rel="noopener">Η διάταξη στην πηγή ↗</a></div></div></details>')
    return "".join(out)


def render(report) -> str:
    d = report.to_dict()
    blocked = d["blocked"]
    rules = report.results
    pages = report.meta.get("pages") or []

    rows = "".join(
        f"<tr><td><b>{e(r.rule_id)}</b></td><td>{e(r.title)}</td>"
        f'<td><span class="badge {e(r.status)}">{STATUS_LABEL[r.status]}</span></td>'
        f"<td>{e(SEVERITY_LABEL.get(r.severity, r.severity))}</td><td>{len(r.findings)}</td></tr>"
        for r in rules)

    sections = []
    for r in rules:
        reasons = _finding_reasons(r, report.meta)
        items = "".join(
            f"<li>{e(f.message)}{_detail_chips(f.detail)}{reasons[i]}</li>" for i, f in enumerate(r.findings))
        if not any(reasons):
            items += _pass_reason_html(r, report.meta)
        items = items or "<li>—</li>"
        sections.append(
            f'<section class="rule"><h3>{e(r.rule_id)} · {e(r.title)} '
            f'<span class="badge {e(r.status)}">{STATUS_LABEL[r.status]}</span></h3>'
            f'<div class="legal">Νομική βάση: {e("; ".join(r.legal_basis))} · Severity: {e(r.severity)}</div>'
            f'<ul class="findings">{items}</ul>{_law_blocks(r, report.meta)}</section>')

    banner = report.meta.get("banner") or {}
    meta_items = [
        ("Σαρωμένες σελίδες", "<br>".join(e(p) for p in pages) or e(report.final_url)),
        ("Banner συναίνεσης", e(banner.get("text", "")) if banner.get("found") else "δεν βρέθηκε"),
        ("Κουμπιά banner", ", ".join(f"{e(b['role'])}: «{e(b['label'])}»" for b in banner.get("buttons", [])) or "—"),
        ("Click «Απόρριψη»", "ναι" if report.meta.get("reject_clicked") else
         f"όχι ({e(str(report.meta.get('reject_error') or 'δεν υπήρχε κουμπί'))})"),
        ("Requests πριν / μετά", f"{report.meta.get('requests_preconsent', 0)} / {report.meta.get('requests_postreject', 0)}"),
        ("Chat vendors", ", ".join(map(e, report.meta.get("chat_vendors") or [])) or "—"),
        ("Εικόνες που ελέγχθηκαν (T2)", str(report.meta.get("images_checked", 0))),
        ("Αρχείο ρυθμίσεων", e(str((report.meta.get("config") or {}).get("source") or "κανένα (προεπιλογές)"))),
        ("Viewport", e(str(report.meta.get("viewport", "desktop")))),
        ("robots.txt: σελίδες που παραλείφθηκαν", str(len(report.meta.get("robots_blocked") or []))),
        ("Έκδοση εργαλείου", e(str(report.meta.get("tool_version", "")))),
    ]
    not_checked = "".join(f"<li>{e(x)}</li>" for x in (report.meta.get("not_checked") or []))
    meta_html = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in meta_items)

    if report.meta.get("challenge"):
        verdict = ('<div class="verdict blocked">ΔΕΝ ΑΞΙΟΛΟΓΗΘΗΚΕ · ο ιστότοπος έδειξε σελίδα ελέγχου bot / αποκλεισμού («'
                   + e(str(report.meta["challenge"])) + '») αντί για περιεχόμενο · έλεγχος μόνο με κανονικό browser</div>')
    else:
        verdict = ('<div class="verdict blocked">GATE: BLOCKED · ' +
                   e(", ".join(r.rule_id for r in report.blockers)) + "</div>") if blocked else \
                  '<div class="verdict ok">GATE: PASSED · κανένας blocker</div>'

    return f"""<!doctype html>
<html lang="el"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RuleGate GR · {e(report.final_url)}</title><style>{CSS}</style></head>
<body><main>
<h1>RuleGate GR · Αναφορά συμμόρφωσης</h1>
<div class="sub">{e(report.final_url)} · {e(report.scanned_at)}{' · ' + str(len(pages)) + ' σελίδες' if len(pages) > 1 else ''}</div>{'<div class="sub">Ανωνυμοποιημένη αναφορά: το όνομα και το domain του site έχουν αντικατασταθεί με ψευδώνυμο. Οι τρίτοι (Google, Meta κ.λπ.) μένουν όπως είναι.</div>' if report.meta.get("anonymized") else ''}
{verdict}
<h2>Σύνοψη</h2>
<table><thead><tr><th>Κανόνας</th><th>Τίτλος</th><th>Αποτέλεσμα</th><th>Severity</th><th>Ευρήματα</th></tr></thead>
<tbody>{rows}</tbody></table>
<h2>Ευρήματα ανά κανόνα</h2>
{"".join(sections)}
<h2>Στοιχεία σάρωσης</h2>
<dl class="meta">{meta_html}</dl>
<h2>Τι δεν ελέγχθηκε</h2>
<ul class="findings">{not_checked}</ul>
<footer>RuleGate GR · GDPR/ePrivacy · EAA/EN 301 549 · AI Act άρθρο 50 · Τα ευρήματα είναι ενδείξεις μη συμμόρφωσης με παραπομπή σε άρθρο, όχι νομική γνώμη.
Το αν υπάρχει παραβίαση το κρίνει η αρμόδια αρχή ή ο νομικός. Ένα PASS σημαίνει «δεν βρέθηκε αυτοματοποιήσιμη ένδειξη παραβίασης», όχι πιστοποίηση συμμόρφωσης.</footer>
</main></body></html>
"""

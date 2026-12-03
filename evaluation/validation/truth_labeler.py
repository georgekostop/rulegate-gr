#!/usr/bin/env python3
"""truth_labeler.py - ημι-αυτόματο ground truth για το RuleGate GR (P1-P5, A11Y, T1, T2).

Ανεξάρτητη υλοποίηση: ΔΕΝ χρησιμοποιεί κώδικα του rulegate_gr. Για κάθε site:
  * νέο, καθαρό browser context (ισοδύναμο incognito), locale el-GR, Europe/Athens
  * καταγραφή ΟΛΩΝ των cookies (και HttpOnly/third-party) και ΟΛΩΝ των requests
    πριν από οποιαδήποτε αλληλεπίδραση (P1, P2)
  * εντοπισμός κουμπιών banner σε όλα τα frames και σε open shadow DOM,
    μέτρηση εμβαδού/γεμίσματος/βάρους (P3)
  * click «Απόρριψη» -> reload -> νέα καταγραφή (P4)
  * εύρεση συνδέσμου Πολιτικής απορρήτου/Cookies και άνοιγμά του (P5)
  * axe-core σε δεύτερο καθαρό context (A11Y)
  * ανίχνευση chat widget + ένδειξης bot/AI (T1)
  * T2 = pass (χειροκίνητη εξαίρεση)
Γράφει truth_auto.csv (UTF-8 BOM για Excel) και evidence/<site>.json + screenshots,
ώστε κάθε ετικέτα να είναι επαληθεύσιμη εκ των υστέρων.

Χρήση (στον υπολογιστή σου, όχι σε sandbox):
  pip install playwright && playwright install chromium        # ή μέσα στο poetry env
  python truth_labeler.py sites.txt --out truth_auto.csv --settle 8
Επιλογές: --headless, --core-only (μόνο το στενό φίλτρο GA/FB/DoubleClick/Taboola),
          --runs 2 (έλεγχος σταθερότητας), --axe-tags, --p3-ratio, --timeout
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout, Error as PWError

AXE_VERSION = "4.14.0"
AXE_URLS = [
    f"https://cdn.jsdelivr.net/npm/axe-core@{AXE_VERSION}/axe.min.js",
    f"https://unpkg.com/axe-core@{AXE_VERSION}/axe.min.js",
]
CHECKS = ["P1", "P2", "P3", "P4", "P5", "A11Y", "T1", "T2"]

# --- Trackers: "core" = ακριβώς το φίλτρο του χειροκίνητου πρωτοκόλλου ---------------
CORE_TRACKERS = {
    "google-analytics.com": "GA", "analytics.google.com": "GA",
    "doubleclick.net": "DoubleClick",
    "facebook.net": "Facebook", "facebook.com": "Facebook",
    "taboola.com": "Taboola",
}
EXTENDED_TRACKERS = {  # γνωστοί vendors analytics/marketing, χειροποίητη λίστα (όχι η βάση του εργαλείου)
    "googleadservices.com": "GoogleAds", "googlesyndication.com": "AdSense", "adtrafficquality.google": "GoogleAds",
    "hotjar.com": "Hotjar", "clarity.ms": "Clarity", "bat.bing.com": "BingUET",
    "analytics.tiktok.com": "TikTok", "px.ads.linkedin.com": "LinkedIn", "snap.licdn.com": "LinkedIn",
    "criteo.com": "Criteo", "criteo.net": "Criteo", "adform.net": "Adform", "outbrain.com": "Outbrain",
    "hs-analytics.net": "HubSpot", "track.hubspot.com": "HubSpot", "mixpanel.com": "Mixpanel",
    "segment.io": "Segment", "segment.com": "Segment", "amplitude.com": "Amplitude", "mc.yandex.ru": "Yandex",
    "oracleinfinity.io": "OracleInfinity", "marfeel.com": "Marfeel", "mrf.io": "Marfeel",
    "chartbeat.com": "Chartbeat", "chartbeat.net": "Chartbeat", "cxense.com": "Piano/cXense", "piano.io": "Piano",
    "demdex.net": "Adobe", "omtrdc.net": "Adobe", "everesttech.net": "Adobe", "2o7.net": "Adobe",
    "gemius.pl": "Gemius", "scorecardresearch.com": "Comscore", "quantserve.com": "Quantcast",
    "adnxs.com": "AppNexus/Xandr", "rubiconproject.com": "Magnite", "pubmatic.com": "PubMatic",
    "openx.net": "OpenX", "casalemedia.com": "IndexExchange", "smartadserver.com": "Equativ",
    "teads.tv": "Teads", "id5-sync.com": "ID5", "braze.com": "Braze", "braze.eu": "Braze",
    "matomo.cloud": "Matomo", "xiti.com": "AT Internet", "ati-host.net": "AT Internet",
    "crwdcntrl.net": "Lotame", "bluekai.com": "Oracle BlueKai", "exelator.com": "Nielsen",
    "yieldlab.net": "Yieldlab", "ebxcdn.com": "Echobox", "newsroom.bi": "Newsroom.bi",
    # added 31.10.2026 after the 31-site round: affiliate, social widget beacon, marketing, form analytics
    "linkwi.se": "Linkwise", "log.pinterest.com": "Pinterest", "ct.pinterest.com": "Pinterest",
    "stat-track.com": "Moosend", "events.jotform.com": "Jotform analytics",
}
GTM_HOST = "googletagmanager.com"
TRACKER_COOKIES = [  # γνωστά tracking cookies (analytics/marketing identifiers)
    r"^_ga$", r"^_ga_", r"^_gid$", r"^_gat", r"^__utm[abcvz]$", r"^_fbp$", r"^_fbc$", r"^_gcl_(au|aw|dc|gb|gs)$",
    r"^__gads$", r"^__gpi$", r"^__eoi$", r"^IDE$", r"^DSID$", r"^test_cookie$", r"^NID$", r"^1P_JAR$",
    r"^VISITOR_INFO1_LIVE$", r"^VISITOR_PRIVACY_METADATA$", r"^__Secure-ROLLOUT_TOKEN$",
    r"^_uetsid", r"^_uetvmid", r"^MUID$", r"^_hj", r"^_clck$", r"^_clsk$", r"^MR$", r"^ANONCHK$",
    r"^fr$", r"^_ttp$", r"^_tt_enable_cookie$", r"^_pin_unauth$", r"^_scid$", r"^_rdt_uuid$",
    r"^__hstc$", r"^hubspotutk$", r"^_ym_", r"^t_gid$", r"^taboola", r"^outbrain", r"^cto_",
    r"^ab\.storage\.", r"^_sfid_", r"^_evga_", r"^_cb$", r"^_cb_svref$", r"^_chartbeat", r"^cX_",
    r"^_pk_(id|ses)", r"^ajs_(anonymous|user)_id", r"^mp_", r"^amplitude_", r"^s_(vi|fid|cc|sq)$",
    r"^AMCV_", r"^AMCVS_", r"^demdex$", r"^dpm$", r"^Gdyn$", r"^Gtest$", r"^Gthbc$", r"^__qca$", r"^uuid2$",
    r"^bcookie$", r"^lidc$", r"^li_(sugr|gc)$", r"^_tccl_", r"^optimizelyEndUserId$",
]
ESSENTIAL_COOKIE_RE = re.compile(  # ονόματα που κατά κανόνα είναι λειτουργικά, για να μη σημειωθούν ως "άγνωστα"
    r"sess|csrf|xsrf|token|lang|locale|currency|theme|consent|cookie|gdpr|optanon|cmplz|moove|borlabs|euconsent|didomi|"
    r"^uc_|^wp-|^wordpress|^PHPSESSID|^JSESSIONID|^ASP\.NET|^ARRAffinity|^AWSALB|^__cf_bm|^cf_clearance|^_GRECAPTCHA|"
    r"^pll_|^qtrans|^tz$|^timezone|^country|^region|^platform$|^version$|^device$|^viewport|^screen|^redirect|^returnurl",
    re.I)
CONSENT_COOKIE_RE = re.compile(r"consent|cookie|gdpr|optanon|cmplz|moove|borlabs|euconsent|didomi|uc_", re.I)
CMP_SIGNATURES = {
    "cookiebot.com": "Cookiebot", "cookielaw.org": "OneTrust", "onetrust.com": "OneTrust",
    "cookieyes.com": "CookieYes", "usercentrics.eu": "Usercentrics", "didomi.io": "Didomi",
    "iubenda.com": "iubenda", "consensu.org": "Quantcast/IAB", "privacy-mgmt.com": "Sourcepoint",
    "termly.io": "Termly", "cookiefirst.com": "CookieFirst", "complianz": "Complianz (WP)",
    "gdpr-cookie-compliance": "Moove GDPR (WP)", "borlabs": "Borlabs (WP)", "cookie-script.com": "CookieScript",
    "consentmanager": "consentmanager", "osano.com": "Osano", "cookiehub.com": "CookieHub",
    "cookie-law-info": "CookieYes/GDPR Cookie Consent (WP)",
}
CHAT_SIGNATURES = {
    "tawk.to": "Tawk.to", "crisp.chat": "Crisp", "intercom.io": "Intercom", "intercomcdn.com": "Intercom",
    "tidio.co": "Tidio", "zdassets.com": "Zendesk", "zopim.com": "Zendesk", "livechatinc.com": "LiveChat",
    "livechat.com": "LiveChat", "drift.com": "Drift", "driftt.com": "Drift", "usemessages.com": "HubSpot chat",
    "freshchat.com": "Freshchat", "smartsuppchat.com": "Smartsupp", "jivosite.com": "JivoChat",
    "jivochat.com": "JivoChat", "chatra.io": "Chatra", "userlike.com": "Userlike", "botpress": "Botpress (bot)",
    "landbot.io": "Landbot (bot)", "dialogflow": "Dialogflow (bot)", "salesiq.zoho": "Zoho SalesIQ",
    "olark.com": "Olark", "purechat.com": "PureChat", "ladesk.com": "LiveAgent", "chatwoot": "Chatwoot",
    "gorgias.chat": "Gorgias", "respond.io": "respond.io", "customerchat": "FB Messenger plugin",
    "chats.viber.com": "Viber chat", "voiceflow": "Voiceflow (bot)", "kommunicate": "Kommunicate (bot)",
    "chatbase.co": "Chatbase (bot)", "hellotars": "Tars (bot)", "tiledesk": "Tiledesk",
}

# --- Κείμενα κουμπιών: χωρίς τόνους, casefold (βλ. norm()) --------------------------
REJECT_RE = re.compile(
    r"απορρι[ψπ]|αρνηση|αρνουμαι|διαφων|δε(ν)? (αποδεχομαι|συμφωνω|δεχομαι|συγκατατιθεμαι|επιτρεπω|θελω)|"
    r"δε(ν)? συγκατατ|χωρις αποδοχη|^οχι|οχι,? ευχαριστω|"
    r"μονο (τα |των |τις )?(απολυτως |αυστηρως )?(υποχρεωτικ|απαραιτητ|αναγκαι|τεχνικ|βασικ)|"
    r"(υποχρεωτικ|απαραιτητ|αναγκαι)\S*( cookies)? μονο|"
    r"^αποδοχη (μονο )?(των |τα |τις )?(απολυτως |αυστηρως )?(υποχρεωτικ|απαραιτητ|αναγκαι|τεχνικ|βασικ)\S*( cookies)?$|"
    r"^accept (only )?(the )?(strictly )?(necessary|essential|required|mandatory)( cookies)?( only)?$|"
    r"only (the )?(strictly )?mandatory|mandatory( cookies)? only|"
    r"reject|decline|deny|refuse|disagree|do(n't| not) (accept|agree|consent)|no,? thanks|without accepting|"
    r"only (the )?(strictly )?(necessary|essential|required)|(necessary|essential|required)( cookies)? only")
ACCEPT_RE = re.compile(
    r"αποδοχ|αποδεχ|συμφων|συναιν|συγκατατ|συγκαταθ|επιτρεπ|επιτρεψ|ενταξει|καταλαβα|κατανοω|^(ok|okay|οκ)!?$|"
    r"accept|agree|allow|got it|consent|i understand|understood")
SETTINGS_RE = re.compile(
    r"ρυθμισ|προτιμησ|προσαρμο|διαχειρισ|επιλογ|περισσοτερ|μαθετε|"
    r"settings|preferences|customi[sz]e|manage|options|more info|learn more")
COOKIEISH_RE = re.compile(r"cookie|απορρητ|μπισκοτ|συναινεσ|συγκαταθεσ")
PRIVACY_LINK_RE = re.compile(r"απορρητ|cookies?|privacy|προσωπικ(α|ων) δεδομεν|δεδομεν|gdpr|εχεμυθ")
PRIVACY_PAGE_RE = re.compile(r"cookie|απορρητ|δεδομεν|privacy|gdpr")
DISCLOSURE_RE = re.compile(
    r"\bbot\b|chatbot|chat bot|τεχνητη νοημοσυνη|\bai\b|αυτοματοπ|εικονικ(ος|η|ο) βοηθ|"
    r"ψηφιακ(ος|η|ο) βοηθ|virtual assistant|automated|ρομποτ|robot")
BOT_CHALLENGE_RE = re.compile(r"just a moment|attention required|access denied|captcha|verify you are", re.I)

JS_CLICKABLES = r"""
(() => {
  const out = []; let i = 0;
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const parentOf = el => el.parentElement || (el.getRootNode && el.getRootNode().host) || null;
  const visible = el => {
    const r = el.getBoundingClientRect();
    if (r.width < 8 || r.height < 8) return false;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none' || parseFloat(cs.opacity) === 0) return false;
    if (r.bottom < 0 || r.right < 0 || r.top > innerHeight || r.left > innerWidth) return false;
    return true;
  };
  const walk = (root, fn) => {
    for (const el of root.querySelectorAll('*')) { fn(el); if (el.shadowRoot) walk(el.shadowRoot, fn); }
  };
  walk(document, el => {
    try {
      const tag = el.tagName, role = el.getAttribute('role');
      const isBtn = tag === 'BUTTON' || tag === 'A' || role === 'button' ||
                    (tag === 'INPUT' && /^(button|submit)$/i.test(el.type));
      if (!isBtn || !visible(el)) return;
      const text = norm(el.innerText || el.value || el.getAttribute('aria-label') || el.title);
      if (!text || text.length > 80) return;
      const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
      let fixed = false, z = 0, container = null, p = parentOf(el);
      while (p && p !== document.documentElement) {
        const pcs = getComputedStyle(p);
        if (pcs.position === 'fixed' || pcs.position === 'sticky') { fixed = true; container = p; }
        const zi = parseInt(pcs.zIndex); if (!isNaN(zi) && zi > z) z = zi;
        p = parentOf(p);
      }
      if (!container) {
        let q = parentOf(el);
        while (q && q !== document.body && norm(q.innerText).length < 1500) { container = q; q = parentOf(q); }
      }
      const id = 'tl' + (i++);
      el.setAttribute('data-tl-id', id);
      out.push({ id, tag, text, x: r.x, y: r.y, w: r.width, h: r.height, bg: cs.backgroundColor,
                 color: cs.color, fontWeight: cs.fontWeight, fontSize: cs.fontSize,
                 border: cs.borderTopWidth + ' ' + cs.borderTopStyle, fixed, z,
                 ctext: container ? norm(container.innerText).slice(0, 2000) : '',
                 href: el.getAttribute('href') });
    } catch (e) {}
  });
  return out;
})()
"""

JS_LINKS = r"""
(() => Array.from(document.querySelectorAll('a[href]')).map(a => ({
   text: (a.innerText || a.getAttribute('aria-label') || a.title || '').replace(/\s+/g, ' ').trim().slice(0, 120),
   href: a.getAttribute('href') || '', abs: a.href || ''
})).filter(l => l.text || l.href))()
"""

JS_CHAT_DOM = r"""
(() => {
  const hits = [];
  const re = /(^|[-_\s])chat|chat($|[-_\s])|messenger|livechat|tawk|crisp|intercom|tidio|zopim|drift|smartsupp|jivo|freshchat|chatbot|widget-launcher/i;
  for (const f of document.querySelectorAll('iframe')) {
    const s = (f.src || '') + ' ' + (f.title || '') + ' ' + (f.id || '') + ' ' + (f.className || '');
    if (re.test(s)) hits.push({ kind: 'iframe', desc: s.trim().slice(0, 160), id: f.id || '', text: (f.title || '') });
  }
  for (const el of document.querySelectorAll('div,section,button,a,span')) {
    try {
      const cs = getComputedStyle(el);
      if (cs.position !== 'fixed') continue;
      const r = el.getBoundingClientRect(); if (r.width < 24 || r.height < 24) continue;
      const s = [el.id, typeof el.className === 'string' ? el.className : '', el.getAttribute('aria-label'), el.title].join(' ');
      if (re.test(s)) { el.setAttribute('data-tl-chat', '1'); hits.push({ kind: 'fixed', desc: s.trim().slice(0, 160), text: (el.innerText || el.getAttribute('aria-label') || '').slice(0, 400) }); }
    } catch (e) {}
  }
  return hits.slice(0, 10);
})()
"""


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip().casefold()


def slugify(url: str) -> str:
    u = urlparse(url)
    host = u.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    slug = re.sub(r"[^a-z0-9]+", "_", host).strip("_") or "site"
    path = re.sub(r"[^a-z0-9]+", "_", (u.path or "").lower()).strip("_")[:30]
    return f"{slug}_{path}" if path else slug


def host_of(url: str) -> str:
    return urlparse(url).netloc.lower().split(":")[0]


def match_family(url: str, families: dict[str, str]) -> str | None:
    h = host_of(url)
    for dom, name in families.items():
        if h == dom or h.endswith("." + dom) or ("." not in dom and dom in url.lower()):
            return name
    return None


def tracker_hits(reqs: list[dict], families: dict[str, str]) -> list[dict]:
    hits = []
    for r in reqs:
        fam = match_family(r["url"], families)
        if fam:
            hits.append({**r, "family": fam})
    return hits


def gcs_values(reqs: list[dict]) -> set[str]:
    vals = set()
    for r in reqs:
        if match_family(r["url"], {"google-analytics.com": 1, "analytics.google.com": 1, "doubleclick.net": 1}):
            for v in parse_qs(urlparse(r["url"]).query).get("gcs", []):
                vals.add(v)
    return vals


def tracker_cookies(cookies: list[dict]) -> list[str]:
    names = []
    for c in cookies:
        if any(re.search(p, c["name"]) for p in TRACKER_COOKIES):
            names.append(f"{c['name']}@{c.get('domain', '')}")
    return names


def signatures(reqs: list[dict], sigs: dict[str, str]) -> set[str]:
    found = set()
    for r in reqs:
        u = r["url"].lower()
        for key, name in sigs.items():
            if key in u:
                found.add(name)
    return found


def alpha_of(css_color: str) -> float:
    m = re.match(r"rgba?\(([^)]+)\)", css_color or "")
    if not m:
        return 0.0 if css_color in ("transparent", "", None) else 1.0
    parts = [p.strip() for p in m.group(1).replace("/", ",").split(",")]
    return float(parts[3]) if len(parts) > 3 else 1.0


def filled(c: dict) -> bool:
    return alpha_of(c["bg"]) > 0.05


def outlined(c: dict) -> bool:
    m = re.match(r"([\d.]+)px (\w+)", c.get("border") or "")
    return bool(m and float(m.group(1)) > 0 and m.group(2) not in ("none", "hidden"))


def area(c: dict) -> float:
    return max(c["w"] * c["h"], 1.0)


def classify_buttons(cands: list[dict]):
    pool = [c for c in cands if c["fixed"] or COOKIEISH_RE.search(norm(c["ctext"]))]
    # προτεραιότητα: κείμενο container με "cookie", fixed, μεγάλο z-index, μεγάλο εμβαδόν
    pool.sort(key=lambda c: (bool(COOKIEISH_RE.search(norm(c["ctext"]))), c["fixed"], c["z"], area(c)), reverse=True)
    # a reject must sit in a cookie context: a fixed push-notification prompt ("ΟΧΙ ΤΩΡΑ" on a news site) is not one
    rej = [c for c in pool if REJECT_RE.search(norm(c["text"])) and COOKIEISH_RE.search(norm(c["ctext"]))]
    acc = [c for c in pool if ACCEPT_RE.search(norm(c["text"])) and not REJECT_RE.search(norm(c["text"]))]
    acc.sort(key=lambda c: (bool(re.search(r"ολ(α|ων)|all", norm(c["text"]))), area(c)), reverse=True)
    sett = [c for c in pool if SETTINGS_RE.search(norm(c["text"])) and not REJECT_RE.search(norm(c["text"]))
            and not ACCEPT_RE.search(norm(c["text"]))]
    return (rej[0] if rej else None), (acc[0] if acc else None), (sett[0] if sett else None)


def load_axe(cache: Path) -> str:
    if cache.exists() and cache.stat().st_size > 100_000:
        return cache.read_text(encoding="utf-8")
    last = None
    for u in AXE_URLS:
        try:
            with urllib.request.urlopen(u, timeout=30) as r:
                src = r.read().decode("utf-8")
            cache.write_text(src, encoding="utf-8")
            return src
        except Exception as e:  # noqa: BLE001
            last = e
    raise SystemExit(f"Δεν κατέβηκε το axe-core ({last}). Βάλε χειροκίνητα το axe.min.js δίπλα στο script.")


def read_text_any(path: Path) -> str:
    """UTF-8 (με ή χωρίς BOM) ή UTF-16 (το PowerShell `echo >` γράφει UTF-16 LE)."""
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def read_sites(path: Path) -> list[str]:
    urls = []
    if path.suffix.lower() == ".csv":
        import io
        with io.StringIO(read_text_any(path), newline="") as f:
            rows = list(csv.reader(f))
        if rows and any(h.strip().lower() == "url" for h in rows[0]):
            idx = [h.strip().lower() for h in rows[0]].index("url")
            urls = [r[idx] for r in rows[1:] if len(r) > idx]
        else:
            urls = [r[0] for r in rows if r]
    else:
        urls = [ln.strip() for ln in read_text_any(path).splitlines()]
    out = []
    for u in urls:
        u = u.strip()
        if not u or u.startswith("#"):
            continue
        if not re.match(r"^https?://", u, re.I):
            u = "https://" + u
        out.append(u)
    return out


def merge_into_labels(labels_path: Path, rows: list[dict]) -> tuple[int, int, int]:
    """Συμπληρώνει τη στήλη truth του labels.csv (από label_helper.py) με τα auto labels.
    Γράφει μόνο σε κενές γραμμές ή σε γραμμές που είχε γράψει το ίδιο (note 'auto (...)' / 'REVIEW:').
    Επιστρέφει (συμπληρώθηκαν, για review, κρατήθηκαν χειροκίνητες)."""
    def key(u: str, r: str):
        return u.strip().rstrip("/").lower(), r.strip().upper()
    auto = {key(r["url"], r["rule"]): r for r in rows}  # με --runs>1 μένει το τελευταίο run
    with labels_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields, lab = reader.fieldnames or [], list(reader)
    if "truth" not in fields:
        raise SystemExit(f"{labels_path}: δεν έχει στήλη truth")
    filled = review = kept = 0
    for r in lab:
        a = auto.get(key(r.get("url", ""), r.get("rule", "")))
        if not a:
            continue
        note = (r.get("note") or "").strip()
        ours = not note or note.startswith("auto (") or note.startswith("REVIEW:")
        if (r.get("truth") or "").strip() and not ours:
            kept += 1
            continue
        if a["truth"] in ("pass", "fail"):
            r["truth"] = a["truth"]
            r["note"] = f"auto ({a['confidence']}): {a['note']}"
            filled += 1
        else:
            r["truth"] = ""
            r["note"] = f"REVIEW: {a['note']}"
            review += 1
    with labels_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(lab)
    return filled, review, kept


def stub_external(context):
    """Μόνο για τοπικά tests: απαντά 200/κενό σε κάθε μη-τοπικό request (τα request events παραμένουν)."""
    def handler(route):
        h = host_of(route.request.url)
        if h in ("127.0.0.1", "localhost") or h.endswith(".localhost"):
            route.continue_()
        else:
            ct = "application/javascript" if route.request.resource_type == "script" else "text/plain"
            route.fulfill(status=200, body="", content_type=ct)
    context.route("**/*", handler)


class Labeler:
    def __init__(self, args, browser, ua: str, axe_src: str, outdir: Path):
        self.args, self.browser, self.ua, self.axe_src, self.outdir = args, browser, ua, axe_src, outdir
        self.families = {**CORE_TRACKERS, **({} if args.core_only else EXTENDED_TRACKERS)}

    def new_context(self):
        ctx = self.browser.new_context(locale="el-GR", timezone_id="Europe/Athens",
                                       viewport={"width": 1366, "height": 768}, user_agent=self.ua)
        if self.args.stub_external:
            stub_external(ctx)
        return ctx

    def shot(self, page, name: str) -> str:
        p = self.outdir / name
        try:
            page.screenshot(path=str(p))
        except PWError:
            return ""
        return p.name

    def collect(self, page, js: str) -> list[dict]:
        out = []
        for fr in page.frames:
            try:
                for c in fr.evaluate(js):
                    c["frame"] = fr.url
                    out.append(c)
            except PWError:
                pass
        return out

    def frame_texts(self, page) -> dict[str, str]:
        texts = {}
        for fr in page.frames:
            try:
                texts[fr.url] = fr.evaluate("document.body ? document.body.innerText.slice(0, 20000) : ''")
            except PWError:
                pass
        return texts

    def locator_for(self, page, cand: dict):
        for fr in page.frames:
            if fr.url == cand["frame"]:
                return fr.locator(f"[data-tl-id='{cand['id']}']").first
        return page.locator(f"[data-tl-id='{cand['id']}']").first

    # ------------------------------------------------------------------ ένα site
    def run_site(self, url: str, run: int) -> tuple[list[dict], dict]:
        a, slug, settle = self.args, slugify(url), self.args.settle
        ev: dict = {"url": url, "run": run, "ts": datetime.now().isoformat(timespec="seconds")}
        rows: list[dict] = []

        def row(check, truth, conf, note):
            rows.append({"url": url, "rule": check, "truth": truth, "confidence": conf,
                         "note": note, "run": run, "ts": ev["ts"]})

        tag = "" if run == 1 else f"_run{run}"
        ctx = self.new_context()
        page = ctx.new_page()
        reqs: list[dict] = []
        t0 = time.time()

        def on_request(r):
            try:
                fr = r.frame.url
            except PWError:  # π.χ. requests από service worker χωρίς frame
                fr = ""
            reqs.append({"url": r.url, "type": r.resource_type, "frame": fr, "t": round(time.time() - t0, 2)})

        page.on("request", on_request)
        nav_note = ""
        try:
            page.goto(url, wait_until="load", timeout=a.timeout * 1000)
        except PWTimeout:
            nav_note = "load timeout· συνέχισα με ό,τι φόρτωσε"
        page.wait_for_timeout(settle * 1000)
        try:  # MANUAL_CHECK.md: one scroll down and back (scrolling is not consent), then 3-4 s
            page.mouse.wheel(0, 800); page.wait_for_timeout(3000)
            page.mouse.wheel(0, -800); page.wait_for_timeout(500)
        except PWError:
            pass
        ev["final_url"], ev["title"], ev["nav_note"] = page.url, page.title(), nav_note
        challenge = bool(BOT_CHALLENGE_RE.search(ev["title"] or ""))
        ev["bot_challenge"] = challenge
        ev["shot_load"] = self.shot(page, f"{slug}{tag}_1_load.png")

        cookies0 = ctx.cookies()
        reqs0 = list(reqs)
        cands = self.collect(page, JS_CLICKABLES)
        rej, acc, sett = classify_buttons(cands)
        if not rej and not acc:  # banner με καθυστέρηση ή on-scroll; P1/P2 έχουν ήδη καταγραφεί
            try:
                page.mouse.wheel(0, 700)
                page.wait_for_timeout(4000)
                cands = self.collect(page, JS_CLICKABLES)
                rej, acc, sett = classify_buttons(cands)
                ev["shot_scrolled"] = self.shot(page, f"{slug}{tag}_1b_scrolled.png")
                ev["banner_after_scroll"] = bool(rej or acc)
            except PWError:
                pass
        links = self.collect(page, JS_LINKS)
        cmp = signatures(reqs0, CMP_SIGNATURES)
        chat_sigs = signatures(reqs0, CHAT_SIGNATURES)
        chat_dom = self.collect(page, JS_CHAT_DOM)
        ev.update(cookies_load=cookies0, requests_load=reqs0, candidates=cands,
                  reject=rej, accept=acc, settings=sett, cmp=sorted(cmp))

        # P1 - cookies πριν τη συναίνεση
        tc = tracker_cookies(cookies0)
        unknown = sorted({c["name"] for c in cookies0
                          if not any(re.search(p, c["name"]) for p in TRACKER_COOKIES) and not ESSENTIAL_COOKIE_RE.search(c["name"])})
        p1_note = ("cookies στη φόρτωση: " + ", ".join(tc)) if tc else "κανένα γνωστό tracking cookie στη φόρτωση"
        if unknown and not tc:
            p1_note += " · άγνωστα: " + ", ".join(unknown[:8])
        row("P1", "fail" if tc else "pass", "medium" if (unknown and not tc) else "high",
            p1_note + (f" · {nav_note}" if nav_note else ""))

        # P2 - requests σε trackers πριν τη συναίνεση
        th = tracker_hits(reqs0, self.families)
        gtm = any(host_of(r["url"]).endswith(GTM_HOST) for r in reqs0)
        gcs = gcs_values(reqs0)
        fams = sorted({h["family"] for h in th})
        note = (f"trackers στη φόρτωση: {', '.join(fams)} ({len(th)} requests)" if th
                else "κανένα request σε tracker στη φόρτωση")
        note += f" · GTM={'ναι' if gtm else 'όχι'}" + (f" · gcs={','.join(sorted(gcs))}" if gcs else "")
        if challenge:
            note += " · ΠΡΟΣΟΧΗ: bot challenge στον τίτλο"
        row("P2", "fail" if th else "pass", "low" if challenge else "high", note)

        # P3 - απόρριψη στο 1ο επίπεδο, ισότιμη
        cmp_note = f" · CMP: {', '.join(sorted(cmp))}" if cmp else ""
        if rej and acc:
            ratio = area(rej) / area(acc)
            same_fill = filled(rej) == filled(acc) or outlined(rej)
            det = (f"reject='{rej['text']}' {ratio:.0%} του accept='{acc['text']}' · fill r/a="
                   f"{'ναι' if filled(rej) else 'όχι'}/{'ναι' if filled(acc) else 'όχι'} · "
                   f"weight r/a={rej['fontWeight']}/{acc['fontWeight']}")
            text_only_reject = filled(acc) and not filled(rej) and not outlined(rej)
            if ratio >= a.p3_ratio and same_fill:
                row("P3", "pass", "high" if ratio >= 0.9 else "medium", det + cmp_note)
            elif ratio < 0.5 or text_only_reject:
                row("P3", "fail", "medium", "σαφώς υποβαθμισμένο reject · " + det + cmp_note)
            else:
                row("P3", "review", "low", "οριακή διαφορά προβολής; δες screenshot · " + det + cmp_note)
        elif acc and not rej:
            det = f"χωρίς reject στο 1ο επίπεδο · accept='{acc['text']}'"
            det += f" · 2ο επίπεδο: '{sett['text']}'" if sett else ""
            row("P3", "fail", "high" if sett else "medium", det + cmp_note)
        elif rej and not acc:
            row("P3", "review", "low", f"βρέθηκε reject='{rej['text']}' χωρίς accept; δες screenshot" + cmp_note)
        elif tc or th:
            row("P3", "fail", "medium", "δεν εμφανίστηκε banner (ούτε μετά από scroll) ενώ φορτώνουν trackers · δες screenshot" + cmp_note)
        else:
            row("P3", "pass", "medium", "δεν εμφανίστηκε banner και δεν φορτώνουν trackers · δες screenshot" + cmp_note)

        # P4 - μετά την απόρριψη
        chat_sigs_after: set[str] = set()
        chat_dom_after: list[dict] = []
        if rej:
            n_before = len(reqs)
            clicked = True
            try:
                self.locator_for(page, rej).click(timeout=5000)
            except PWError:
                try:
                    self.locator_for(page, rej).click(timeout=5000, force=True)
                except PWError:
                    clicked = False
            if clicked:
                page.wait_for_timeout(1500)
                post_click = tracker_hits(reqs[n_before:], self.families)
                ev["shot_after_reject"] = self.shot(page, f"{slug}{tag}_2_after_reject.png")
                reqs.clear()
                try:
                    page.reload(wait_until="load", timeout=a.timeout * 1000)
                except PWTimeout:
                    pass
                page.wait_for_timeout(settle * 1000)
                reqs1, cookies1 = list(reqs), ctx.cookies()
                th1, tc1 = tracker_hits(reqs1, self.families), tracker_cookies(cookies1)
                gcs1 = gcs_values(reqs1)
                consent_cookie = [c["name"] for c in cookies1 if CONSENT_COOKIE_RE.search(c["name"])]
                banner_again = any(ACCEPT_RE.search(norm(c["text"])) for c in self.collect(page, JS_CLICKABLES)
                                   if c["fixed"] or COOKIEISH_RE.search(norm(c["ctext"])))
                ev.update(requests_after_click=post_click, requests_after_reload=reqs1,
                          cookies_after_reload=cookies1, banner_after_reload=banner_again)
                ev["shot_after_reload"] = self.shot(page, f"{slug}{tag}_3_after_reload.png")
                chat_sigs_after = signatures(reqs1, CHAT_SIGNATURES)
                chat_dom_after = self.collect(page, JS_CHAT_DOM)
                parts = []
                if th1:
                    parts.append("μετά την απόρριψη+reload trackers: " + ", ".join(sorted({h['family'] for h in th1})))
                if tc1:
                    parts.append("cookies: " + ", ".join(tc1))
                if post_click:
                    parts.append("trackers αμέσως μετά το click: " + ", ".join(sorted({h['family'] for h in post_click})))
                if gcs1:
                    parts.append("gcs=" + ",".join(sorted(gcs1)) + (" (consent mode: όλα denied)" if gcs1 == {"G100"} else ""))
                parts.append("consent cookie: " + (", ".join(consent_cookie[:3]) if consent_cookie else "όχι"))
                if banner_again:
                    parts.append("το banner ξαναεμφανίστηκε")
                row("P4", "fail" if (th1 or tc1) else "pass", "medium" if banner_again else "high", " · ".join(parts))
            else:
                row("P4", "review", "low", f"δεν έγινε click στο reject='{rej['text']}' · χειροκίνητα")
        else:
            row("P4", "pass", "high" if acc else "medium", "δεν υπάρχει κουμπί απόρριψης (καλύπτεται από P3)")

        # P5 - σύνδεσμος πολιτικής απορρήτου / cookies
        cur = ev["final_url"].rstrip("/")
        cand_links = [l for l in links if PRIVACY_LINK_RE.search(norm(l["text"])) or PRIVACY_LINK_RE.search(norm(l["href"]))]
        real = [l for l in cand_links if re.match(r"^https?://", l["abs"] or "") and l["abs"].rstrip("/") != cur
                and "#" != l["href"].strip()[:1] and not l["href"].lower().startswith("javascript")]
        ev["privacy_links"] = cand_links[:20]
        if real:
            l = real[0]
            p5 = ctx.new_page()
            try:
                resp = p5.goto(l["abs"], wait_until="domcontentloaded", timeout=a.timeout * 1000)
                p5.wait_for_timeout(1500)
                txt = p5.evaluate("document.body ? document.body.innerText : ''")
                status = resp.status if resp else 0
                ok = status < 400 and len(txt) >= 400 and bool(PRIVACY_PAGE_RE.search(norm(txt)))
                row("P5", "pass" if ok else "review", "high" if ok else "low",
                    f"'{l['text'] or l['href']}' -> {l['abs']} (HTTP {status}, {len(txt)} χαρακτήρες)")
            except PWError as e:
                row("P5", "review", "low", f"'{l['text']}' -> {l['abs']} δεν άνοιξε: {str(e).splitlines()[0][:80]}")
            finally:
                p5.close()
        elif cand_links:
            row("P5", "review", "low", "σύνδεσμος μόνο ως #/javascript/modal: " + "; ".join(l["text"] for l in cand_links[:3]))
        else:
            row("P5", "fail", "medium", "δεν βρέθηκε σύνδεσμος απορρήτου/cookies στο DOM της αρχικής")

        # T1 - chat widget και ένδειξη bot/AI
        chat_all = chat_sigs | chat_sigs_after
        dom_all = chat_dom + chat_dom_after
        if not dom_all:
            if chat_all:
                row("T1", "pass", "medium", f"φορτώνει script {', '.join(sorted(chat_all))} αλλά δεν φαίνεται widget στην αρχική")
            else:
                row("T1", "pass", "high", "δεν εντοπίστηκε chat widget")
        else:
            launcher = page.locator("[data-tl-chat='1']").first
            try:
                if launcher.count():
                    launcher.click(timeout=3000)
                    page.wait_for_timeout(2500)
            except PWError:
                pass
            ev["shot_chat"] = self.shot(page, f"{slug}{tag}_4_chat.png")
            widget_text = " ".join(t for u, t in self.frame_texts(page).items() if u != page.url)
            widget_text += " " + " ".join(h.get("text") or "" for h in dom_all)
            m = DISCLOSURE_RE.search(norm(widget_text))
            vendors = ", ".join(sorted(chat_all)) or "άγνωστος vendor"
            ev["chat"] = {"vendors": sorted(chat_all), "dom": dom_all[:5], "disclosure_match": m.group(0) if m else None}
            if m:
                row("T1", "pass", "medium", f"chat ({vendors}) με ένδειξη '{m.group(0)}' στο widget")
            else:
                row("T1", "review", "low", f"chat ({vendors}) χωρίς ένδειξη bot/AI στο ορατό κείμενο · "
                                            "έλεγξε αν είναι αυτοματοποιημένο ή άνθρωπος")

        # T2
        row("T2", "pass", "high", "χειροκίνητη εξαίρεση μόνο (εικόνα AI με σήμανση)")
        ctx.close()

        # A11Y - axe-core σε καθαρό context
        ctx2 = self.new_context()
        ctx2.add_init_script(self.axe_src)
        p2 = ctx2.new_page()
        try:
            try:
                p2.goto(url, wait_until="load", timeout=a.timeout * 1000)
            except PWTimeout:
                pass
            p2.wait_for_timeout(max(2, settle // 2) * 1000)
            tags = [t.strip() for t in a.axe_tags.split(",") if t.strip()]
            js = ("(tags) => window.axe.run(document, {runOnly:{type:'tag', values:tags}, resultTypes:['violations']})"
                  ".then(r => r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.length, tags:v.tags,"
                  " targets:v.nodes.slice(0,3).map(n => (n.target||[]).map(String).join(' >> ').slice(0,160))})))")
            try:
                viol = p2.evaluate(js, tags)
            except PWError:
                js2 = js.replace("resultTypes:['violations']", "resultTypes:['violations'], iframes:false")
                viol = p2.evaluate(js2, tags)
            experimental = [v["id"] for v in viol if "experimental" in (v.get("tags") or [])]
            viol = [v for v in viol if "experimental" not in (v.get("tags") or [])]  # το axe extension δεν τους τρέχει
            ev["axe"] = {"version": AXE_VERSION, "tags": tags, "violations": viol, "experimental_excluded": experimental}
            bad = [v for v in viol if v["impact"] in ("critical", "serious")]
            in_iframe = [v["id"] for v in bad if any(">>" in t for t in v.get("targets", []))]
            counts = {k: sum(1 for v in viol if v["impact"] == k) for k in ("critical", "serious", "moderate", "minor")}
            det = " ".join(f"{k}:{n}" for k, n in counts.items() if n)
            top = ", ".join(f"{v['id']}({v['impact']},{v['nodes']})" for v in bad[:4])
            note = (det or "0 violations") + (f" · {top}" if top else "")
            if in_iframe:
                note += " · σε iframe: " + ",".join(in_iframe)
            if experimental:
                note += " · εξαιρέθηκαν experimental: " + ",".join(sorted(set(experimental)))
            row("A11Y", "fail" if bad else "pass", "medium" if (in_iframe and len(in_iframe) == len(bad)) else "high", note)
        except PWError as e:
            row("A11Y", "error", "low", str(e).splitlines()[0][:120])
        finally:
            ctx2.close()

        order = {c: i for i, c in enumerate(CHECKS)}
        rows.sort(key=lambda r: order[r["rule"]])
        (self.outdir / f"{slug}{tag}.json").write_text(
            json.dumps(ev, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        return rows, ev


HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sites", nargs="?", default=str(HERE / "sites.txt"),
                    help="txt (μία URL ανά γραμμή) ή csv με στήλη url· default: sites.txt δίπλα στο script")
    ap.add_argument("--out", default=str(HERE / "truth_auto.csv"))
    ap.add_argument("--evidence", default=str(HERE / "evidence"))
    ap.add_argument("--settle", type=int, default=8, help="δευτερόλεπτα αναμονής μετά το load (default 8)")
    ap.add_argument("--timeout", type=int, default=40, help="timeout πλοήγησης σε δευτερόλεπτα")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--core-only", action="store_true",
                    help="μόνο το στενό φίλτρο του χειροκίνητου πρωτοκόλλου (GA/Facebook/DoubleClick/Taboola)")
    ap.add_argument("--runs", type=int, default=1, help="επαναλήψεις ανά site για έλεγχο σταθερότητας")
    ap.add_argument("--p3-ratio", type=float, default=0.8, help="ελάχιστο εμβαδόν reject/accept για pass")
    ap.add_argument("--axe-tags", default="wcag2a,wcag2aa,wcag21a,wcag21aa",
                    help="axe runOnly tags· πρόσθεσε best-practice αν έτσι έχεις το extension")
    ap.add_argument("--labels", help="labels.csv του label_helper: συμπληρώνει τη στήλη truth (κενές ή auto γραμμές μόνο)")
    ap.add_argument("--stub-external", action="store_true", help="ΜΟΝΟ για τοπικά tests")
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    sites = read_sites(Path(args.sites))
    if not sites:
        raise SystemExit(f"Κενή λίστα: {args.sites}")
    outdir = Path(args.evidence)
    outdir.mkdir(parents=True, exist_ok=True)
    axe_src = load_axe(Path(__file__).with_name("axe.min.js"))

    fields = ["url", "rule", "truth", "note", "confidence", "run", "ts"]
    all_rows: list[dict] = []
    with sync_playwright() as p, Path(args.out).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        launch_args = ["--disable-blink-features=AutomationControlled"]
        try:
            browser = p.chromium.launch(channel="chrome", headless=args.headless, args=launch_args)
        except PWError:
            browser = p.chromium.launch(headless=args.headless, args=launch_args)
        probe = browser.new_page()
        ua = probe.evaluate("navigator.userAgent").replace("HeadlessChrome", "Chrome")
        probe.close()
        lab = Labeler(args, browser, ua, axe_src, outdir)
        for run in range(1, args.runs + 1):
            for i, url in enumerate(sites, 1):
                print(f"[{run}/{args.runs}] {i}/{len(sites)} {url}", flush=True)
                try:
                    rows, _ = lab.run_site(url, run)
                except Exception as e:  # noqa: BLE001
                    msg = str(e).splitlines()[0][:150]
                    rows = [{"url": url, "rule": c, "truth": "error", "confidence": "low", "note": msg,
                             "run": run, "ts": datetime.now().isoformat(timespec="seconds")} for c in CHECKS]
                    print(f"   σφάλμα: {msg}", flush=True)
                for r in rows:
                    w.writerow(r)
                    mark = {"pass": "✓", "fail": "✗", "review": "?", "n/a": "-", "error": "!"}[r["truth"]]
                    print(f"   {r['rule']:<4} {mark} {r['truth']:<6} {r['confidence']:<6} {r['note'][:110]}")
                f.flush()
                all_rows.extend(rows)
        browser.close()

    # Σύνοψη
    print("\n=== Σύνοψη ===")
    for c in CHECKS:
        cnt: dict[str, int] = {}
        for r in all_rows:
            if r["rule"] == c:
                cnt[r["truth"]] = cnt.get(r["truth"], 0) + 1
        print(f"{c:<4} " + "  ".join(f"{k}={v}" for k, v in sorted(cnt.items())))
    review = [r for r in all_rows if r["truth"] in ("review", "error")]
    print(f"\nΓια χειροκίνητο έλεγχο: {len(review)} γραμμές (truth=review/error) · screenshots στο {outdir}/")
    if args.labels:
        filled, rev, kept = merge_into_labels(Path(args.labels), all_rows)
        print(f"{args.labels}: συμπληρώθηκαν {filled} truth, {rev} έμειναν κενά για review (note 'REVIEW:'), "
              f"{kept} χειροκίνητες ετικέτες δεν πειράχτηκαν")
    else:
        print("Το scripts/evaluate.py δέχεται μόνο fail|pass: άλλαξε κάθε review/error σε fail ή pass πριν το χρησιμοποιήσεις ως labels.")
    if args.runs > 1:
        flips = {}
        for r in all_rows:
            flips.setdefault((r["url"], r["rule"]), set()).add(r["truth"])
        unstable = [k for k, v in flips.items() if len(v) > 1]
        print(f"Ασταθείς ετικέτες μεταξύ runs: {len(unstable)}" + (" -> " + "; ".join(f"{u} {c}" for u, c in unstable[:10]) if unstable else ""))


if __name__ == "__main__":
    main()

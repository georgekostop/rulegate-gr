"""Cookie classification for P1 / P4.

Two layers, curated first:
1. TRACKING / ESSENTIAL below: hand-checked patterns (prefix unless '$').
2. lists/ocd.min.json: Open Cookie Database (~2,300 names), trimmed by
   scripts/update_lists.py. Its categories map to our classes:
     Marketing, Analytics, Personalization -> tracking
     Necessary, Security                   -> essential
     Functional                            -> functional (needs review:
       many are harmless, but "functional" is not the legal test of
       "strictly necessary" under ePrivacy 5(3))

classify() -> (class, label) with class in
  tracking | essential | functional | unknown
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_OCD_PATH = Path(__file__).with_name("lists") / "ocd.min.json"

# (pattern, vendor, category)
TRACKING = [
    (r"_ga$", "Google Analytics", "analytics"),
    (r"_ga_", "Google Analytics 4", "analytics"),
    (r"_gid$", "Google Analytics", "analytics"),
    (r"_gat", "Google Analytics", "analytics"),
    (r"__utm", "Google Analytics (classic)", "analytics"),
    (r"_gcl_", "Google Ads", "marketing"),
    (r"IDE$", "Google DoubleClick", "marketing"),
    (r"_fbp$", "Meta Pixel", "marketing"),
    (r"_fbc$", "Meta Pixel", "marketing"),
    (r"_hjSession", "Hotjar", "analytics"),
    (r"_hjid$", "Hotjar", "analytics"),
    (r"_clck$", "Microsoft Clarity", "analytics"),
    (r"_clsk$", "Microsoft Clarity", "analytics"),
    (r"_uetsid$", "Microsoft Ads", "marketing"),
    (r"_uetvid$", "Microsoft Ads", "marketing"),
    (r"hubspotutk$", "HubSpot", "marketing"),
    (r"__hstc$", "HubSpot", "marketing"),
    (r"__hssc$", "HubSpot", "marketing"),
    (r"li_sugr$", "LinkedIn", "marketing"),
    (r"bcookie$", "LinkedIn", "marketing"),
    (r"_ttp$", "TikTok Pixel", "marketing"),
    (r"_pin_unauth$", "Pinterest", "marketing"),
    (r"_mkto_trk$", "Marketo", "marketing"),
    (r"mp_[0-9a-f]{32}_mixpanel$", "Mixpanel", "analytics"),   # the OCD "mp_*" wildcard is too short to keep
    (r"_snrs_(uuid|puuid|p)$", "Synerise", "marketing"),
]

# Strictly necessary: exempt from consent under ePrivacy 5(3)
ESSENTIAL = [
    (r"PHPSESSID$", "session"),
    (r"JSESSIONID$", "session"),
    (r"ASP\.NET_SessionId$", "session"),
    (r"sessionid$", "session"),
    (r"csrftoken$", "security"),
    (r"XSRF-TOKEN$", "security"),
    (r"__cf_bm$", "Cloudflare bot management"),
    (r"cf_clearance$", "Cloudflare security"),
    (r"__cfruid$", "Cloudflare load balancing"),
    (r"_cfuvid$", "Cloudflare rate limiting"),   # cross-check 300: was taken as tracking via its setter
    (r"AWSALB", "AWS load balancing"),
    # Web-application firewalls / bot protection: security cookies, exempt as strictly necessary
    # (ΑΠΔΠΧ 2020: cookies ασφάλειας). Identifier-like and long-lived, so they must be named here
    # before the "third-party identifier" evidence rule sees them.
    (r"visid_incap_", "Imperva Incapsula WAF (security)"),
    (r"incap_ses_", "Imperva Incapsula WAF (security)"),
    (r"nlbi_", "Imperva Incapsula load balancing"),
    (r"ak_bmsc$", "Akamai Bot Manager (security)"),
    (r"bm_sz$", "Akamai Bot Manager (security)"),
    (r"bm_sv$", "Akamai Bot Manager (security)"),
    (r"bm_mi$", "Akamai Bot Manager (security)"),
    (r"_abck$", "Akamai Bot Manager (security)"),
    (r"AKA_A2$", "Akamai Adaptive Acceleration"),
    (r"BIGipServer", "F5 BIG-IP load balancing"),
    (r"TS01[0-9a-f]+$", "F5 ASM security"),
    (r"datadome$", "DataDome bot protection (security)"),
    (r"reese84$", "Imperva Advanced Bot Protection (security)"),
    (r"__ddg[0-9]", "DDoS-Guard (security)"),
    # Consent Management Platforms storing the choice itself
    (r"CookieConsent$", "Cookiebot CMP"),
    (r"OptanonConsent$", "OneTrust CMP"),
    (r"OptanonAlertBoxClosed$", "OneTrust CMP"),
    (r"cookieyes-consent$", "CookieYes CMP"),
    (r"euconsent-v2$", "IAB TCF CMP"),
    (r"didomi_token$", "Didomi CMP"),
    (r"cmplz_", "Complianz CMP"),
    (r"FCCDCF$", "Google Funding Choices CMP"),
    (r"FCNEC$", "Google Funding Choices CMP"),
    (r"rg_consent$", "RuleGate demo CMP"),
]

# Open Cookie Database entries with names like "version", "uuid", "id" exist because SOME
# vendor uses them; on an arbitrary site the same name is weak evidence. Such hits are
# reported for review (WARN) instead of as tracking (FAIL).
GENERIC_NAMES = {"version", "uuid", "id", "sid", "session", "token", "platform", "lang", "language", "theme",
                 "user", "test", "data", "cookie", "cookies", "consent", "visitor", "device", "ref", "state"}


def is_generic_name(name: str) -> bool:
    n = name.lower()
    return n in GENERIC_NAMES or len(n) <= 3

_TRACKING_RE = [(re.compile(p), v, c) for p, v, c in TRACKING]
_ESSENTIAL_RE = [(re.compile(p), why) for p, why in ESSENTIAL]


@lru_cache(maxsize=1)
def _ocd() -> tuple[dict, list[tuple[str, list]]]:
    try:
        d = json.loads(_OCD_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, []
    # Wildcards of one or two letters ("_s*" = Marfeel, "tp*", "SR*", "CT*") swallow unrelated names:
    # _shop_app_essential (Shopify, essential) came out as "Marfeel (analytics)" on 32 census sites, the only
    # P1 evidence on 17 (cross-check 300, 31.10.2026). A prefix must carry at least 3 letters/digits.
    prefix = sorted(((k, v) for k, v in d.get("prefix", {}).items() if len(re.sub(r"[^A-Za-z0-9]", "", k)) >= 3),
                    key=lambda kv: -len(kv[0]))  # longest prefix first
    return d.get("exact", {}), prefix


def ocd_info() -> dict:
    try:
        d = json.loads(_OCD_PATH.read_text(encoding="utf-8"))
        return {"built": d.get("built"), "license": d.get("license"),
                "names": len(d.get("exact", {})) + len(d.get("prefix", {}))}
    except (OSError, ValueError):
        return {"built": None, "license": None, "names": 0}


_RANDOMISH = re.compile(r"^[A-Za-z0-9_\-.%=]{16,}$")
LONG_LIVED_DAYS = 180


def _entropy_ok(value: str) -> bool:
    """A long value with many distinct characters looks like an identifier, not a setting.
    URL-encoded structured values (`typ%3Dtypein%7C%7C%7Csrc%3D...` = `typ=typein|||src=...`, the
    WooCommerce sbjs_* format) are settings, not identifiers, however long they are."""
    from urllib.parse import unquote
    v = (value or "").strip('"')
    decoded = unquote(v)
    if any(ch in decoded for ch in "=|; "):
        return False
    return bool(_RANDOMISH.match(v)) and len(set(v)) >= 10


def _curated(name: str) -> bool:
    """True when the name is on the hand-written vendor list (GA, Meta, Ads, ...): vendors the
    ΑΠΔΠΧ 2020 recommendations name as needing consent, so no further evidence is required."""
    return any(rx.match(name) for rx, _, _ in _TRACKING_RE)


def classify_cookie(cookie: dict, setter_host: str | None, page_host: str, now: float | None = None,
                    declared: str | None = None) -> tuple[str, str]:
    """classify() plus the evidence a human would use: who set the cookie (HTTP Set-Cookie host or the
    script that wrote it), how long it lives, whether it is a session cookie, whether its value looks
    like an identifier, and what the site's own CMP declares about it.

      name known (curated / OCD)                                    -> as classify(), but see below
      declared Targeting/Performance by the site's CMP               -> tracking (the site's own statement)
      unknown, set/written by a listed tracker/ad host               -> tracking
      unknown, third-party, persistent >= 180 d, identifier-like    -> tracking
      unknown, declared Strictly Necessary by the site's CMP         -> essential (by declaration)
      unknown, first-party, session, HttpOnly                        -> essential (ΑΠΔΠΧ 2020: session /
                                                                       load-balancing / authentication cookies)
      otherwise                                                      -> unchanged (functional / unknown -> WARN)

    A name the Open Cookie Database calls "tracking" is a FAIL only with HARD evidence, i.e. one of:
      1. curated vendor list (GA incl. __utm*, Meta, Google Ads, DoubleClick, Hotjar, Clarity, ...)
      2. declared Targeting/Performance by the site's own CMP
      3. set or written by a listed tracker host
      4. third-party domain
      5. identifier-like value AND persistent >= 1 day
    Without any of these (first-party, session or structured value: WooCommerce sbjs_*, Jetpack tk_*)
    the class is `tracking_soft`: the law's "strictly necessary" test is left to a human (WARN).
    """
    import time as _time
    from ..evidence import declared_class
    from .trackers import match_tracker  # local import: trackers.py must not depend on cookies.py

    name = cookie.get("name", "")
    cls, label = classify(name)
    if cls == "essential" or (cls == "tracking" and _curated(name)):
        return cls, label
    dcls = declared_class(declared) if declared else None
    if dcls == "tracking":
        return "tracking", (f"{label} — κατά δήλωση του ιστότοπου (CMP: «{declared}»)" if cls == "tracking"
                            else f"κατά δήλωση του ιστότοπου (CMP: «{declared}»)")
    domain = (cookie.get("domain") or "").lstrip(".").lower()
    root = ".".join(page_host.split(".")[-2:]) if page_host else ""
    first_party = bool(domain) and (domain == page_host or domain == root or domain.endswith("." + root))
    exp = cookie.get("expires", -1) or -1
    days = (exp - (now if now is not None else _time.time())) / 86400 if exp > 0 else None
    session = days is None

    if setter_host:
        m = match_tracker(setter_host)
        if m and m[0] == "tracker":
            return "tracking", (f"{label} — ορίστηκε από {setter_host}" if cls == "tracking"
                                else f"{m[1]} ({m[2]}) — ορίστηκε από {setter_host}, άγνωστο όνομα")
    if cls == "tracking":
        # list-based tracking name: hard evidence needed for a FAIL (see docstring)
        if not first_party:
            return "tracking", f"{label} — τρίτου μέρους ({domain})"
        if days is not None and days >= 1 and _entropy_ok(cookie.get("value", "")):
            return "tracking", f"{label} — αναγνωριστικό, διάρκεια {days:.0f} ημέρες"
        why = "συνεδρίας" if session else "χωρίς αναγνωριστικό στην τιμή"
        return "tracking_soft", f"{label} — πρώτου μέρους, {why}: ιχνηλάτηση κατά λίστα, χρειάζεται ανθρώπινη κρίση (4§5)"
    if not first_party and days is not None and days >= LONG_LIVED_DAYS and _entropy_ok(cookie.get("value", "")):
        return "tracking", f"αναγνωριστικό τρίτου μέρους ({domain}), διάρκεια {days:.0f} ημέρες"
    if cls == "unknown" and dcls == "essential":
        return "essential", f"κατά δήλωση του ιστότοπου (CMP: «{declared}»): απολύτως αναγκαίο"
    if cls == "unknown" and first_party and session and cookie.get("httpOnly"):
        return "essential", "session cookie πρώτου μέρους (HttpOnly, λήγει με τη συνεδρία): συνεδρία / εξισορρόπηση φορτίου"
    return cls, label


def classify(name: str) -> tuple[str, str]:
    """Return (class, label) from the NAME alone: class in {'tracking', 'essential', 'functional', 'unknown'}.
    classify_cookie() refines 'tracking' into 'tracking' (hard evidence) or 'tracking_soft'."""
    for rx, vendor, cat in _TRACKING_RE:
        if rx.match(name):
            return "tracking", f"{vendor} ({cat})"
    for rx, why in _ESSENTIAL_RE:
        if rx.match(name):
            return "essential", why
    exact, prefix = _ocd()
    hit = exact.get(name)
    if hit is None:
        for pfx, entry in prefix:
            if name.startswith(pfx):
                hit = entry
                break
    if hit:
        platform, cls, cat = hit
        if cls == "tracking" and is_generic_name(name):
            return "functional", f"{platform} ({cat.lower()}) — γενικό όνομα, ασθενής ένδειξη"
        return cls, f"{platform} ({cat.lower()})"
    return "unknown", "unclassified"

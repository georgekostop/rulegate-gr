"""Tracker host classification for P2 / P4.

Two layers, curated first:
1. TRACKERS / TAG_MANAGERS below: hand-checked, may be path-qualified
   ('facebook.com/tr' = the Pixel endpoint, not facebook.com in general).
2. lists/easylist.min.json.gz (bundled, CC BY-SA 3.0): whole-domain network
   rules of EasyPrivacy (analytics/tracking) and EasyList (ad servers),
   trimmed by scripts/update_lists.py. Optionally lists/tds.min.json
   (DuckDuckGo Tracker Radar, CC BY-NC-SA, NOT bundled) with vendor names;
   when present it is consulted first. Multi-purpose hosts (embeds, CDNs,
   social widgets) are not in either file, so a YouTube embed is not a
   "tracker".

Matching is on the host suffix at a label boundary, so
'www.google-analytics.com' matches 'google-analytics.com' but
'notgoogle-analytics.com' does not.

Known limitation (document in the evaluation): first-party proxied
trackers (e.g. GA served via metrics.example.gr / server-side GTM)
are invisible to host matching. See FIRST_PARTY_PATHS for the partial
heuristic.
"""

from __future__ import annotations

import gzip
import json
from functools import lru_cache
from pathlib import Path

_LISTS = Path(__file__).with_name("lists")
# consulted in this order; files that are absent are simply skipped
_LIST_FILES = ("tds.min.json", "easylist.min.json.gz")

# host suffix -> (vendor, category)
TRACKERS: dict[str, tuple[str, str]] = {
    "google-analytics.com": ("Google Analytics", "analytics"),
    "analytics.google.com": ("Google Analytics", "analytics"),
    "doubleclick.net": ("Google DoubleClick", "marketing"),
    "googleadservices.com": ("Google Ads", "marketing"),
    "googlesyndication.com": ("Google AdSense", "marketing"),
    "connect.facebook.net": ("Meta Pixel", "marketing"),
    "facebook.com/tr": ("Meta Pixel", "marketing"),  # path-qualified, see match_tracker
    "hotjar.com": ("Hotjar", "analytics"),
    "hotjar.io": ("Hotjar", "analytics"),
    "clarity.ms": ("Microsoft Clarity", "analytics"),
    "bat.bing.com": ("Microsoft Ads", "marketing"),
    "snap.licdn.com": ("LinkedIn Insight", "marketing"),
    "px.ads.linkedin.com": ("LinkedIn Insight", "marketing"),
    "js.hs-scripts.com": ("HubSpot", "marketing"),
    "js.hs-analytics.net": ("HubSpot", "marketing"),
    "track.hubspot.com": ("HubSpot", "marketing"),
    "analytics.tiktok.com": ("TikTok Pixel", "marketing"),
    "ct.pinterest.com": ("Pinterest Tag", "marketing"),
    "mc.yandex.ru": ("Yandex Metrica", "analytics"),
    "mixpanel.com": ("Mixpanel", "analytics"),
    "cdn.segment.com": ("Segment", "analytics"),
    "api.segment.io": ("Segment", "analytics"),
    "amplitude.com": ("Amplitude", "analytics"),
    "criteo.com": ("Criteo", "marketing"),
    "criteo.net": ("Criteo", "marketing"),
    "taboola.com": ("Taboola", "marketing"),
    "outbrain.com": ("Outbrain", "marketing"),
    "scorecardresearch.com": ("Comscore", "analytics"),
    "quantserve.com": ("Quantcast", "marketing"),
}

# Loading a tag manager is not tracking by itself (with Consent Mode it can
# fire cookieless pings). Legally contested -> WARN, not FAIL.
TAG_MANAGERS: dict[str, str] = {
    "googletagmanager.com": "Google Tag Manager",
    "tagmanager.google.com": "Google Tag Manager",
}

# Path signatures of trackers that are often proxied through a first-party host
# (server-side GTM, "metrics.example.gr"). Matched on ANY host when the path
# starts with one of these. Partial heuristic; reported with vendor "(proxied)".
FIRST_PARTY_PATHS: dict[str, tuple[str, str]] = {
    "/g/collect": ("Google Analytics 4 (proxied)", "analytics"),
    "/j/collect": ("Google Analytics (proxied)", "analytics"),
    "/gtag/js": ("Google Tag (proxied)", "tag-manager"),
    "/gtm.js": ("Google Tag Manager (proxied)", "tag-manager"),
    "/tr/": ("Meta Pixel (proxied)", "marketing"),
    "/fbevents.js": ("Meta Pixel (proxied)", "marketing"),
}

# Data-collection endpoints of self-hosted analytics, matched on ANY host by the END of the path
# (installed in a sub-folder: /piwik/matomo.php). Only the hit endpoint, not the loader script:
# a request to it is a page view being recorded. ΑΠΔΠΧ 25.2.2020: analytics are not exempt from consent.
FIRST_PARTY_ENDPOINTS: dict[str, tuple[str, str]] = {
    "/matomo.php": ("Matomo (self-hosted)", "analytics"),
    "/piwik.php": ("Matomo/Piwik (self-hosted)", "analytics"),
}

# hosts that never count, whatever the lists say (our own fixtures, local dev)
NEVER = {"localhost", "127.0.0.1", "::1"}

# Consent Management Platforms: τα δικά τους requests καταγράφουν την επιλογή του χρήστη
# (και την άρνηση) και είναι αναγκαία. EasyPrivacy τα κατατάσσει "analytics"· εδώ αγνοούνται.
CMP_HOSTS = {
    "onetrust.com", "cookielaw.org", "cookiebot.com", "cookieyes.com", "usercentrics.eu",
    "didomi.io", "iubenda.com", "privacy-mgmt.com", "consensu.org", "termly.io", "cookiefirst.com",
    "consentmanager.net", "consentmanager.mgr.consensu.org", "osano.com", "cookiehub.com",
    "cookie-script.com", "trustarc.com", "truste.com", "fundingchoicesmessages.google.com",
}

# EasyPrivacy τα κατατάσσει "analytics", αλλά δεν είναι ιχνηλάτηση διαφήμισης: error monitoring
# (απολύτως αναγκαίο για τη λειτουργία) ή cookieless μέτρηση επισκεψιμότητας. Δίνουν WARN, όχι FAIL.
CONTESTED: dict[str, tuple[str, str]] = {
    "sentry.io": ("Sentry (error monitoring)", "monitoring"),
    # Akamai mPulse: real-user performance monitoring (load times), same family as Sentry, not advertising
    "go-mpulse.net": ("Akamai mPulse (performance monitoring)", "monitoring"),
    "akstat.io": ("Akamai mPulse (performance monitoring)", "monitoring"),   # mPulse beacon collector
    "cloudflareinsights.com": ("Cloudflare Web Analytics (cookieless)", "analytics-cookieless"),
    # the CMP's own visit counter (/visit-event): telemetry of the consent tool, not advertising tracking,
    # and not the recording of the choice either. Whether it is "strictly necessary" is a human call -> WARN.
    "visit-server.inmobi-choice.io": ("InMobi Choice CMP (visit telemetry)", "cmp-telemetry"),
}


def _read(path: Path) -> dict | None:
    try:
        if path.suffix == ".gz":
            with gzip.open(path, "rt", encoding="utf-8") as f:
                return json.load(f)
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@lru_cache(maxsize=1)
def _tables() -> list[tuple[str, dict[str, list]]]:
    out = []
    for name in _LIST_FILES:
        d = _read(_LISTS / name)
        if d and d.get("domains"):
            out.append((name, d["domains"]))
    return out


def lists_info() -> list[dict]:
    """Metadata of the bundled host lists (for reports / README)."""
    out = []
    for name in _LIST_FILES:
        d = _read(_LISTS / name)
        if d:
            out.append({"file": name, "built": d.get("built"), "license": d.get("license"),
                        "domains": len(d.get("domains", {}))})
    return out


def _suffix_match(host: str, suffix: str) -> bool:
    return host == suffix or host.endswith("." + suffix)


def _list_lookup(host: str) -> list | None:
    """Longest-suffix match across the bundled host lists (first list wins)."""
    labels = host.split(".")
    for _, table in _tables():
        for i in range(len(labels) - 1):
            cand = ".".join(labels[i:])
            if cand in table:
                return table[cand]
    return None


def match_tracker(host: str, path: str = "/") -> tuple[str, str, str] | None:
    """Return (kind, vendor, category) with kind in {'tracker','tag_manager','contested'}, else None."""
    host = host.lower()
    if host in NEVER or any(_suffix_match(host, h) for h in CMP_HOSTS):
        return None
    for key, (vendor, cat) in TRACKERS.items():
        if "/" in key:
            h, p = key.split("/", 1)
            if _suffix_match(host, h) and path.lstrip("/").startswith(p):
                return "tracker", vendor, cat
        elif _suffix_match(host, key):
            return "tracker", vendor, cat
    for key, vendor in TAG_MANAGERS.items():
        if _suffix_match(host, key):
            return "tag_manager", vendor, "tag-manager"
    for key, (vendor, cat) in CONTESTED.items():
        if _suffix_match(host, key):
            return "contested", vendor, cat
    hit = _list_lookup(host)
    if hit:
        vendor, cat, kind = hit
        return kind, vendor, cat
    for prefix, (vendor, cat) in FIRST_PARTY_PATHS.items():
        if path.startswith(prefix):
            return ("tag_manager" if cat == "tag-manager" else "tracker"), vendor, cat
    for ending, (vendor, cat) in FIRST_PARTY_ENDPOINTS.items():
        if path.endswith(ending):
            return "tracker", vendor, cat
    return None

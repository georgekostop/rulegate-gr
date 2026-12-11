"""Shared helpers for request/cookie based rules (P2, P4)."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from ..data.cookies import classify
from ..data.trackers import match_tracker
from ..models import Finding


# Third-party requests that are on no list but whose path looks like a tracking endpoint. Reported as
# WARN "possible tracker, needs review", never FAIL: a hint for the lists, and a visible bound on false negatives.
UNLISTED_PATH = re.compile(r"/(collect|pixel|beacon|track(ing|er)?|events?|analytics|impression|sync|match|cm|uid|hit|ping|"
                           r"p\.gif|__utm\.gif|b\.gif|1x1\.gif|log)(/|\?|$|\.)", re.I)
MAX_UNLISTED = 5

# Google Consent Mode: every Google tag hit carries gcs=G1<ad_storage><analytics_storage>, '1' granted,
# '0' denied, '-' not set. A hit that itself says "denied" is sent without cookies or identifiers (by
# Google's account). Whether such a cookieless ping still needs consent under 5(3) is interpretation
# (EDPB Guidelines 2/2023): it goes to human review, not to a blocker. Not set ('-') or no gcs at all
# stays a tracker request.
_GCS = re.compile(r"^G1([01-])([01-])$")
_GOOGLE_ADS = ("doubleclick.net", "googleadservices.com", "googlesyndication.com", "google.com", "googleads.g.doubleclick.net")


def consent_mode_denied(url: str) -> bool:
    """True when a Google tag hit declares that consent for its own purpose was denied."""
    u = urlparse(url)
    host = (u.hostname or "").lower()
    gcs = parse_qs(u.query).get("gcs", [""])[0]
    m = _GCS.match(gcs)
    if not m:
        return False
    ad, analytics = m.groups()
    if host.endswith("google-analytics.com") or host.endswith("analytics.google.com"):
        return analytics == "0"
    if any(host == h or host.endswith("." + h) for h in _GOOGLE_ADS):
        return ad == "0"
    return False


def tracker_findings(requests: list[dict], ctx, when: str) -> tuple[int, int, list[Finding]]:
    """Return (n_trackers, n_tag_managers, findings), one finding per host/vendor."""
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    trackers = tag_managers = unlisted = 0
    # a vendor host goes to human review only if EVERY hit to it declares consent denied
    denied_only: dict[str, bool] = {}
    for req in requests:
        h = (urlparse(req["url"]).hostname or "")
        denied_only[h] = denied_only.get(h, True) and consent_mode_denied(req["url"])
    for req in requests:
        u = urlparse(req["url"])
        if u.scheme not in ("http", "https"):
            continue
        m = match_tracker(u.hostname or "", u.path)
        if m is None:
            host = u.hostname or ""
            if (host and ctx.is_third_party(host) and UNLISTED_PATH.search(u.path) and unlisted < MAX_UNLISTED
                    and (host, "unlisted") not in seen):
                seen.add((host, "unlisted"))
                unlisted += 1
                tag_managers += 1  # WARN level
                findings.append(Finding(
                    f"Request προς {host} {when}: εκτός λίστας, αλλά μονοπάτι που μοιάζει με ιχνηλάτηση ({u.path[:40]}): "
                    "πιθανός tracker, χρειάζεται έλεγχος",
                    {"host": host, "url": req["url"][:200], "resource_type": req["resource_type"], "vendor": host,
                     "category": "unlisted-heuristic", "t_ms": req["t_ms"], "third_party": True,
                     "after_scroll": bool(req.get("after_scroll"))}))
            continue
        kind, vendor, cat = m
        key = (u.hostname, vendor)
        if key in seen:
            continue
        seen.add(key)
        detail = {
            "host": u.hostname,
            "url": req["url"][:200],
            "resource_type": req["resource_type"],
            "vendor": vendor,
            "category": cat,
            "t_ms": req["t_ms"],
            "third_party": ctx.is_third_party(u.hostname or ""),
            "after_scroll": bool(req.get("after_scroll")),
        }
        if kind == "tracker" and denied_only.get(u.hostname or "", False):
            tag_managers += 1  # WARN level
            detail["consent_mode"] = "denied"
            findings.append(Finding(
                f"Request προς {vendor} ({cat}): {u.hostname}, {when}, με Google Consent Mode «χωρίς συναίνεση» "
                "(gcs=G1·0): η Google δηλώνει ότι τέτοια αιτήματα στέλνονται χωρίς cookie· αν η αποστολή χωρίς "
                "cookie θέλει συναίνεση κατά το 5(3) είναι ερμηνεία (EDPB 2/2023), χρειάζεται ανθρώπινη κρίση", detail))
        elif kind == "tracker":
            trackers += 1
            findings.append(Finding(f"Request προς {vendor} ({cat}): {u.hostname}, {when}", detail))
        else:
            tag_managers += 1
            if kind == "contested":
                findings.append(Finding(f"Request προς {vendor} ({cat}) {when}: αμφιλεγόμενο, όχι ιχνηλάτηση "
                                        "διαφήμισης· ελέγξτε αν είναι απολύτως αναγκαίο", detail))
            else:
                findings.append(Finding(f"Φόρτωση {vendor} {when}: ελέγξτε αν στέλνει δεδομένα", detail))
    return trackers, tag_managers, findings


def tracking_cookies(cookies: list[dict], exclude: set[tuple[str, str]] = frozenset(), ctx=None) -> list[dict]:
    """Cookies classified as tracking, minus (name, domain) pairs in `exclude`
    and minus cookies the site declared essential in rulegate.yml (via ctx)."""
    out = []
    for c in cookies:
        if (c["name"], c["domain"]) in exclude:
            continue
        if ctx is not None and ctx.is_essential(c["name"]):
            continue
        cls, label = ctx.classify_cookie(c) if ctx is not None and hasattr(ctx, "classify_cookie") else classify(c["name"])
        if cls == "tracking":
            out.append({**c, "label": label})
    return out

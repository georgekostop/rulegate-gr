"""P1 — cookies set before any user interaction (ePrivacy 5(3)).

Input: the cookie jar of a fresh browser context after the page loaded
and settled, with zero clicks. Includes cookies set by third-party
iframes and HTTP Set-Cookie headers, not just document.cookie.

  tracking cookie with hard evidence    -> FAIL (blocker): curated vendor (GA, Meta, Ads...),
                                           CMP-declared targeting, written by a tracker host,
                                           third-party, or identifier value persisting >= 1 day
  list-based tracking name without any
  of that (first-party, session or
  structured value: WooCommerce sbjs_*) -> WARN (tracking_soft: a human applies the
                                           "strictly necessary" test, ν. 3471/2006 4§5)
  functional (Open Cookie Database) or
  unknown cookie present                -> WARN (needs human review: is it
                                           *strictly necessary*? ePrivacy 5(3))
  only essential / none                 -> PASS

rulegate.yml may declare `essential_cookies` (never counted) and
`tracking_cookies` (always counted as tracking) for the site under test.
"""

from __future__ import annotations

from ..data.cookies import classify
from ..models import FAIL, PASS, WARN, Finding


def check(ctx) -> tuple[str, list[Finding]]:
    findings: list[Finding] = []
    tracking = review = 0

    for c in ctx.preconsent_cookies:
        # name + evidence: who set it, lifetime, session/HttpOnly, identifier-like value (data/cookies.py)
        cls, label = ctx.classify_cookie(c) if hasattr(ctx, "classify_cookie") else classify(c["name"])
        if ctx.config.is_tracking(c["name"]):          # site declared it tracking
            cls, label = "tracking", "δηλωμένο ως tracking στο rulegate.yml"
        elif cls == "essential" or ctx.is_essential(c["name"]):  # catalog, evidence or rulegate.yml
            continue
        exp = c.get("expires", -1) or -1
        detail = {
            "name": c["name"],
            "domain": c["domain"],
            "class": cls,
            "label": label,
            "third_party": ctx.is_third_party(c["domain"]),
            "set_by": ctx.cookie_origin(c["name"]) if hasattr(ctx, "cookie_origin") else None,
            "declared": (getattr(ctx, "cmp_declared", {}).get(c["name"]) or {}).get("group"),
            "http_only": c.get("httpOnly"),
            "session": exp <= 0,
        }
        if cls == "tracking":
            tracking += 1
            findings.append(Finding(f"Tracking cookie '{c['name']}' ({label}) πριν τη συναίνεση", detail))
        elif cls == "tracking_soft":
            review += 1
            findings.append(Finding(
                f"Cookie ιχνηλάτησης κατά λίστα '{c['name']}' ({label}) πριν τη συναίνεση: χωρίς σκληρό αποδεικτικό "
                "(τρίτου μέρους / αναγνωριστικό / δήλωση CMP / tracker host), χρειάζεται ανθρώπινη κρίση", detail))
        elif cls == "functional":
            review += 1
            findings.append(Finding(
                f"Λειτουργικό cookie '{c['name']}' ({label}) πριν τη συναίνεση: "
                "χρειάζεται ανθρώπινη κρίση αν είναι αυστηρά απαραίτητο", detail))
        else:
            review += 1
            findings.append(Finding(f"Μη ταξινομημένο cookie '{c['name']}': χρειάζεται έλεγχος", detail))

    if tracking:
        return FAIL, findings
    if review:
        return WARN, findings
    return PASS, findings

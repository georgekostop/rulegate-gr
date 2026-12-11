"""P2 — requests to known trackers before consent (ePrivacy 5(3), GDPR 6).

Input: every network request the page (and its iframes) made during load
and settle, with zero clicks. A request counts even if it failed, because
the attempt itself transmits data (IP, user agent, referrer, cookies).

  request to a known tracker            -> FAIL (blocker)
  Google hit with Consent Mode "denied" -> WARN (cookieless ping: whether 5(3) applies is interpretation)
  only a tag manager loaded             -> WARN (contested, needs review)
  no tracker requests                   -> PASS
"""

from __future__ import annotations

from ..models import FAIL, PASS, WARN, Finding
from ._common import tracker_findings


def check(ctx) -> tuple[str, list[Finding]]:
    trackers, tag_managers, findings = tracker_findings(
        ctx.preconsent_requests, ctx, "πριν τη συναίνεση")
    if trackers:
        return FAIL, findings
    if tag_managers:
        return WARN, findings
    return PASS, findings

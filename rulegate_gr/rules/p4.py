"""P4 — after "reject", no trackers may load (GDPR 7(3), 25).

The scanner clicks the first-layer reject button, waits, reloads the page
(the choice must persist) and records everything that happened after the
click.

  tracker request or new tracking cookie after reject -> FAIL (blocker)
  tracking cookie that existed before and was REWRITTEN after reject (new value or
  later expiry): the tracking script still runs, e.g. a self-hosted Matomo whose
  hits go to the site's own domain and so are no tracker request  -> FAIL (blocker)
  only a tag manager after reject                     -> WARN
  nothing tracking-related after reject               -> PASS
  no reject button (1st or 2nd layer) / click failed  -> SKIPPED (the absence of a reject is not judged)
"""

from __future__ import annotations

from ..models import FAIL, PASS, SKIPPED, WARN, Finding
from ._common import tracker_findings, tracking_cookies


def check(ctx) -> tuple[str, list[Finding]]:
    if not ctx.reject_clicked:
        why = (f"Το click στην «Απόρριψη» απέτυχε: {ctx.reject_error}" if ctx.reject_error
               else "Δεν υπάρχει κουμπί «Απόρριψη» στο banner, δεν ελέγχεται")
        return SKIPPED, [Finding(why, {})]

    trackers, tag_managers, findings = tracker_findings(
        ctx.postreject_requests, ctx, "μετά την «Απόρριψη»")

    before = {(c["name"], c["domain"]) for c in ctx.preconsent_cookies}
    new_cookies = tracking_cookies(ctx.postreject_cookies, exclude=before, ctx=ctx)
    for c in new_cookies:
        findings.append(Finding(
            f"Tracking cookie '{c['name']}' ({c['label']}) γράφτηκε μετά την «Απόρριψη»",
            {"name": c["name"], "domain": c["domain"], "third_party": ctx.is_third_party(c["domain"])}))

    # rewritten after reject: same (name, domain), different value or an expiry pushed later. A cookie left
    # over from before the click is not evidence; one the script writes again after the reload is.
    pre = {(c["name"], c["domain"]): c for c in ctx.preconsent_cookies}
    rewritten_raw = []
    for c in ctx.postreject_cookies:
        old = pre.get((c["name"], c["domain"]))
        if old is None:
            continue
        exp_old, exp_new = old.get("expires", -1) or -1, c.get("expires", -1) or -1
        if c.get("value") != old.get("value") or (exp_old > 0 and exp_new > exp_old + 2):
            rewritten_raw.append(c)
    rewritten = tracking_cookies(rewritten_raw, ctx=ctx)
    for c in rewritten:
        findings.append(Finding(
            f"Tracking cookie '{c['name']}' ({c['label']}) ξαναγράφτηκε μετά την «Απόρριψη» "
            "(νέα τιμή ή παράταση λήξης): το script ιχνηλάτησης εξακολουθεί να τρέχει",
            {"name": c["name"], "domain": c["domain"], "third_party": ctx.is_third_party(c["domain"]),
             "rewritten": True}))

    if getattr(ctx, "reject_layer", 1) == 2:
        findings.append(Finding("Η «Απόρριψη» βρέθηκε μόνο στο 2ο επίπεδο (μέσω «Ρυθμίσεις», 2 clicks) και πατήθηκε εκεί", {"reject_layer": 2}))
    if ctx.reject_error:  # click ok, reload failed: partial evidence
        findings.append(Finding(f"Μερικός έλεγχος: {ctx.reject_error}", {}))

    if trackers or new_cookies or rewritten:
        return FAIL, findings
    if tag_managers:
        return WARN, findings
    return PASS, findings

"""Google Consent Mode hits that declare "denied" go to human review, not to a blocker."""
from rulegate_gr.rules._common import consent_mode_denied, tracker_findings

GA = "https://region1.google-analytics.com/g/collect?v=2&tid=G-X&gcs={}&npa=1"
ADS = "https://googleads.g.doubleclick.net/pagead/viewthroughconversion/1/?gcs={}"


class Ctx:
    def is_third_party(self, host):
        return True


def _req(url):
    return {"url": url, "resource_type": "fetch", "t_ms": 1}


def test_gcs_parsing():
    assert consent_mode_denied(GA.format("G100"))
    assert consent_mode_denied(GA.format("G110"))          # ads granted, analytics denied: GA hit is denied
    assert not consent_mode_denied(GA.format("G101"))      # analytics granted
    assert not consent_mode_denied(GA.format("G1--"))      # not set: no claim of denial
    assert not consent_mode_denied("https://region1.google-analytics.com/g/collect?v=2&tid=G-X")
    assert consent_mode_denied(ADS.format("G100"))
    assert not consent_mode_denied(ADS.format("G110"))     # ad_storage granted
    assert not consent_mode_denied("https://connect.facebook.net/tr?gcs=G100")   # only Google tags


def test_denied_hits_are_review_not_blocker():
    trackers, review, findings = tracker_findings([_req(GA.format("G100")), _req(GA.format("G100"))], Ctx(), "πριν")
    assert trackers == 0 and review == 1
    assert findings[0].detail["consent_mode"] == "denied" and "ανθρώπινη κρίση" in findings[0].message


def test_one_hit_without_denial_keeps_the_blocker():
    trackers, _, findings = tracker_findings([_req(GA.format("G100")), _req(GA.format("G1--"))], Ctx(), "πριν")
    assert trackers == 1 and "consent_mode" not in findings[0].detail


def test_explanation_agrees_with_the_rule_for_denied_hits():
    # the simple report sorts by judge_finding's verdict: a Consent Mode "denied" hit must not read as a violation
    from rulegate_gr.laws import judge_finding
    d = {"host": "region1.google-analytics.com", "vendor": "Google Analytics", "category": "analytics",
         "consent_mode": "denied"}
    for rid in ("P2", "P4"):
        j = judge_finding(rid, "warn", {"message": "", "detail": d}, set())
        assert j["verdict"] == "review"
        assert "Consent Mode" in j["why"]
    d2 = {k: v for k, v in d.items() if k != "consent_mode"}
    assert judge_finding("P2", "fail", {"message": "", "detail": d2}, set())["verdict"] == "violation"

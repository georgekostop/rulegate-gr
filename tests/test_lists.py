"""v0.2: bundled Tracker Radar / Open Cookie Database snapshots and their effect on P1/P2."""

import pytest

from rulegate_gr import config as cfgmod
from rulegate_gr import scan
from rulegate_gr.data.cookies import classify, ocd_info
from rulegate_gr.data.trackers import lists_info, match_tracker


def test_snapshots_are_bundled():
    info = {i["file"]: i for i in lists_info()}
    easy = info["easylist.min.json.gz"]
    assert easy["domains"] > 5000 and "CC BY-SA" in easy["license"]
    # the Tracker Radar file is optional and must NOT be in the distributed package (non-commercial licence)
    assert "tds.min.json" not in info
    assert ocd_info()["names"] > 2000 and "Apache" in ocd_info()["license"]


@pytest.mark.parametrize("host,path,kind", [
    # EasyList / EasyPrivacy only (not in the curated list)
    ("ib.adnxs.com", "/", "tracker"),
    ("fastlane.rubiconproject.com", "/", "tracker"),
    ("ads.pubmatic.com", "/", "tracker"),
    ("static.chartbeat.com", "/", "tracker"),
    ("js-agent.newrelic.com", "/", "tracker"),
    # multi-purpose hosts are NOT trackers by host alone
    ("www.youtube.com", "/embed/x", None),
    ("www.facebook.com", "/plugins/like.php", None),
    ("platform.twitter.com", "/widgets.js", None),
    ("fonts.gstatic.com", "/s/roboto.woff2", None),
    ("cdn.jsdelivr.net", "/npm/x.js", None),
    ("unpkg.com", "/x.js", None),
    ("cdn.cookielaw.org", "/consent/x.js", None),
    # curated path-qualified entry still wins on a multi-purpose host
    ("www.facebook.com", "/tr?id=1", "tracker"),
    # first-party proxied signatures
    ("metrics.example.gr", "/g/collect?v=2", "tracker"),
    ("www.example.gr", "/gtm.js?id=GTM-X", "tag_manager"),
    ("www.example.gr", "/about", None),
    ("localhost", "/g/collect", None),
])
def test_match_tracker_with_snapshot(host, path, kind):
    m = match_tracker(host, path)
    assert (m[0] if m else None) == kind, m


def test_proxied_vendor_is_labelled():
    assert match_tracker("metrics.example.gr", "/g/collect")[1].endswith("(proxied)")


@pytest.mark.parametrize("name,cls", [
    ("__utma", "tracking"),             # OCD: Google Analytics / Analytics
    ("ajs_anonymous_id", "tracking"),   # OCD: Analytics
    ("cookiePreferences", "functional"),
    ("wordpress_logged_in_abc", "functional"),  # OCD prefix match
    ("test_cookie", "functional"),
    ("_ga", "tracking"),                # curated wins
    ("PHPSESSID", "essential"),         # curated wins over OCD "Functional"
    ("OptanonConsent", "essential"),
    ("FCCDCF", "essential"),            # Google Funding Choices consent state (CMP)
    ("acme_pref", "unknown"),
    # generic names that OCD lists as tracking for SOME vendor: weak evidence -> review, not FAIL
    ("version", "functional"),
    ("uuid", "functional"),
    ("IDE", "tracking"),                # 3 letters but curated (DoubleClick): stays tracking
    ("__pat", "tracking"),              # specific Piano name: stays tracking
])
def test_classify_with_snapshot(name, cls):
    assert classify(name)[0] == cls


def test_generic_hit_is_labelled_as_weak():
    assert "ασθενής" in classify("version")[1]


def _scan(server, site, cfg=None):
    return scan(f"{server}/{site}/", settle_ms=400, stub_external=True, interact=False, config=cfg)


def test_functional_cookie_is_warn_with_review_message(local_server):
    rep = _scan(local_server, "p1_functional_cookie")
    r = rep.get("P1")
    assert r.status == "warn" and not rep.blockers
    (f,) = r.findings
    assert f.detail["class"] == "functional" and "Λειτουργικό" in f.message and "ανθρώπινη κρίση" in f.message


def test_site_declared_tracking_cookie_fails(local_server, tmp_path):
    p = tmp_path / "rulegate.yml"
    p.write_text("tracking_cookies: [acme_*]\n", encoding="utf-8")
    cfg = cfgmod.load(p)
    rep = _scan(local_server, "p1_unknown_cookie", cfg)
    assert rep.result("P1") == "fail"
    (f,) = rep.get("P1").findings
    assert f.detail["class"] == "tracking" and "rulegate.yml" in f.detail["label"]
    assert rep.meta["config"]["tracking_cookies"] == ["acme_*"]


def test_self_hosted_matomo_hit_endpoint():
    # a university site: Matomo installed in a sub-folder of a first-party host keeps sending hits after reject
    assert match_tracker("livestats.noc.uni-example.gr", "/piwik/matomo.php")[:2] == ("tracker", "Matomo (self-hosted)")
    assert match_tracker("www.example.gr", "/piwik.php")[0] == "tracker"
    # the loader script and look-alike paths are not a recorded page view
    assert match_tracker("www.example.gr", "/piwik/matomo.js") is None
    assert match_tracker("www.example.gr", "/matomo.php.bak") is None


def test_cmp_visit_telemetry_is_contested_not_tracker():
    # a legal-texts site: InMobi Choice's own /visit-event ping, not advertising tracking -> WARN, human call
    assert match_tracker("visit-server.inmobi-choice.io", "/visit-event")[0] == "contested"


def test_performance_monitoring_is_contested():
    # a football club's site: Akamai mPulse real-user monitoring, like Sentry -> WARN, not a tracker
    assert match_tracker("c.go-mpulse.net", "/api/config.json")[0] == "contested"
    assert match_tracker("aceefd90.akstat.io", "/")[0] == "contested"   # its beacon collector

import pytest

from rulegate_gr import scan
from rulegate_gr.cli import main
from rulegate_gr.data.trackers import match_tracker

# (fixture site, expected P2 status) — ground truth
CASES = [
    ("p2_tracker_preconsent", "fail"),
    ("p2_tracker_after_accept", "pass"),
    ("p2_delayed_beacon", "fail"),
    ("p2_first_party_only", "pass"),
    ("p2_tag_manager_only", "warn"),
    ("p2_iframe_pixel", "fail"),
    ("p2_lookalike_domain", "pass"),
    ("p2_fb_non_pixel", "pass"),
    ("p2_tracker_on_scroll", "fail"),         # fires on the first scroll: still before any consent
]


def _scan(server, site, settle=2500):
    # stub_external: offline + deterministic; requests are still recorded
    return scan(f"{server}/{site}/", settle_ms=settle, stub_external=True)


@pytest.mark.parametrize("site,expected", CASES)
def test_p2_fixtures(local_server, site, expected):
    assert _scan(local_server, site).result("P2") == expected


def test_p2_findings_name_vendors(local_server):
    r = _scan(local_server, "p2_tracker_preconsent", 500).get("P2")
    assert {f.detail["vendor"] for f in r.findings} == {"Meta Pixel", "Google Analytics"}
    assert all(f.detail["third_party"] for f in r.findings)
    assert any("5(3)" in b for b in r.legal_basis)


def test_p2_delayed_beacon_timestamp(local_server):
    r = _scan(local_server, "p2_delayed_beacon").get("P2")
    (f,) = r.findings
    assert f.detail["vendor"] == "Microsoft Ads"
    assert f.detail["t_ms"] >= 1400  # fired after the 1.5s timer, still caught


def test_p2_dedupes_per_vendor(local_server):
    r = _scan(local_server, "p2_iframe_pixel", 500).get("P2")
    assert len(r.findings) == 1 and r.findings[0].detail["vendor"] == "Google DoubleClick"


def test_p1_and_p2_are_independent(local_server):
    # trackers requested but stubbed -> no cookies set -> P1 passes, P2 fails
    rep = _scan(local_server, "p2_tracker_preconsent", 500)
    assert rep.result("P1") == "pass" and rep.result("P2") == "fail"


@pytest.mark.parametrize("host,path,kind", [
    ("www.google-analytics.com", "/collect", "tracker"),
    ("region1.google-analytics.com", "/g/collect", "tracker"),
    ("connect.facebook.net", "/en_US/fbevents.js", "tracker"),
    ("www.facebook.com", "/tr", "tracker"),
    ("www.facebook.com", "/images/logo.png", None),
    ("www.googletagmanager.com", "/gtm.js", "tag_manager"),
    ("notgoogle-analytics.com", "/", None),
    ("hotjar.com.example.org", "/", None),
    ("cdnjs.cloudflare.com", "/x.js", None),
])
def test_match_tracker(host, path, kind):
    m = match_tracker(host, path)
    assert (m[0] if m else None) == kind


def test_gate_blocks_on_p2(local_server, monkeypatch):
    import rulegate_gr.cli as cli
    monkeypatch.setattr(cli, "scan", lambda url, **kw: scan(url, kw["settle_ms"], stub_external=True))
    assert main(["gate", f"{local_server}/p2_tracker_preconsent/", "--settle", "500"]) == 1
    assert main(["gate", f"{local_server}/p2_tag_manager_only/", "--settle", "500"]) == 0  # WARN doesn't block


def test_unlisted_third_party_tracking_path_is_a_warning_not_a_fail():
    from rulegate_gr.rules._common import tracker_findings

    class Ctx:
        def is_third_party(self, host):
            return host != "www.site.gr"

    reqs = [{"url": "https://stats.adnet-example.net/collect?v=1&cid=123", "method": "GET", "resource_type": "image", "t_ms": 900},
            {"url": "https://www.site.gr/collect?x=1", "method": "GET", "resource_type": "xhr", "t_ms": 950},   # first-party: ignored
            {"url": "https://cdn.other-example.net/app.js", "method": "GET", "resource_type": "script", "t_ms": 300}]  # no tracking path
    trackers, tag_managers, findings = tracker_findings(reqs, Ctx(), "πριν τη συναίνεση")
    assert trackers == 0 and tag_managers == 1
    assert len(findings) == 1 and findings[0].detail["category"] == "unlisted-heuristic"
    assert findings[0].detail["host"] == "stats.adnet-example.net"

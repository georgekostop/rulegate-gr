import pytest

from rulegate_gr import scan

# (fixture site, expected P4 status) — ground truth
CASES = [
    ("p4_reject_respected", "pass"),
    ("p4_reject_ignored", "fail"),
    ("p4_ignored_after_reload", "fail"),
    ("p4_keeps_pinging", "fail"),
    ("p4_reject_sets_cookie", "fail"),
    ("p4_tag_manager_after_reject", "warn"),
    ("p4_cookie_rewritten", "fail"),     # self-hosted analytics keeps rewriting its cookie after reject
    ("p4_cookie_left_over", "pass"),     # the same cookie left over from before the click is not evidence
    ("p4_bare_necessary_ignored", "fail"),   # «Απαραίτητα» alone is the reject button
    ("p4_no_reject", "skipped"),
    ("p4_article_banner", "pass"),     # the banner itself is an <article> («Συμφωνώ» / «Δε συμφωνώ»)
    ("p4_article_poll", "skipped"),     # «Συμφωνώ» inside an ordinary article is not a banner
    ("p4_iframe_cmp", "pass"),  # reject clicked inside a cross-site iframe
    ("p4_second_layer_reject_respected", "pass"),   # reject only behind "Ρυθμίσεις": clicked there (2 clicks)
    ("p4_second_layer_reject_ignored", "fail"),
]


def _scan(server, site, settle=800):
    return scan(f"{server}/{site}/", settle_ms=settle, stub_external=True)


@pytest.mark.parametrize("site,expected", CASES)
def test_p4_fixtures(local_server, site, expected):
    assert _scan(local_server, site).result("P4") == expected


def test_p4_reject_actually_clicked(local_server):
    rep = _scan(local_server, "p4_reject_respected")
    assert rep.meta["reject_clicked"] is True and rep.meta["reject_error"] is None
    assert rep.meta["requests_postreject"] >= 1  # the reload happened


def test_p4_iframe_click(local_server):
    rep = _scan(local_server, "p4_iframe_cmp")
    assert rep.meta["reject_clicked"] is True


def test_p4_reload_bug_names_vendor(local_server):
    r = _scan(local_server, "p4_ignored_after_reload").get("P4")
    assert [f.detail["vendor"] for f in r.findings] == ["Meta Pixel"]


def test_p4_cookie_after_reject(local_server):
    r = _scan(local_server, "p4_reject_sets_cookie").get("P4")
    assert any(f.detail.get("name") == "_fbp" for f in r.findings)


def test_p4_respected_site_is_fully_clean(local_server):
    rep = _scan(local_server, "p4_reject_respected")
    assert [rep.result(x) for x in ("P1", "P2", "P4")] == ["pass"] * 3
    assert not rep.blockers


def test_p4_skipped_never_blocks(local_server):
    # a banner without any reject button is not judged (P3 was dropped): P4 is SKIPPED and nothing blocks
    rep = _scan(local_server, "p4_no_reject")
    assert rep.result("P4") == "skipped" and not rep.blockers


def test_p4_second_layer_reject_is_recorded(local_server):
    rep = _scan(local_server, "p4_second_layer_reject_respected")
    assert rep.meta["reject_clicked"] is True and rep.meta["reject_layer"] == 2
    assert rep.meta["banner"]["second_layer"]["reject"] is True
    assert any(f.detail.get("reject_layer") == 2 for f in rep.get("P4").findings)
    rep = _scan(local_server, "p4_reject_respected")
    assert rep.meta["reject_layer"] == 1


def test_observation_window_is_recorded(local_server):
    rep = _scan(local_server, "p4_reject_respected")
    obs = rep.meta["observation"]
    assert obs["scroll"] is True and obs["settle_ms"] == 800 and obs["requests_before_scroll"] >= 1


def test_observation_floor_catches_late_tracker(local_server):
    # settle alone (0.2 s + one scroll) misses a tracker the page loads 2 s in; a 4 s observation floor sees it
    url = f"{local_server}/p2_late_tracker/"
    assert scan(url, settle_ms=200, stub_external=True).result("P2") == "pass"
    rep = scan(url, settle_ms=200, stub_external=True, observe_ms=4000)
    assert rep.result("P2") == "fail" and rep.meta["observation"]["observe_ms"] == 4000

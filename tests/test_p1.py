import pytest

from rulegate_gr import scan
from rulegate_gr.cli import main
from rulegate_gr.data.cookies import classify

# (fixture site, expected P1 status) — ground truth, written before the rule
CASES = [
    ("p1_cookie_before_consent", "fail"),
    ("p1_clean", "pass"),
    ("p1_essential_only", "pass"),
    ("p1_delayed_tracker", "fail"),
    ("p1_unknown_cookie", "warn"),
    ("p1_iframe_tracker", "fail"),
    ("p1_first_party_attribution", "warn"),   # sbjs_*: list-based only, no hard evidence
    ("p1_first_party_identifier", "fail"),    # __kla_id: identifier value, 365 days
    ("p1_cookie_on_scroll", "fail"),          # written on the first scroll: still before any consent
]


@pytest.mark.parametrize("site,expected", CASES)
def test_p1_fixtures(local_server, site, expected):
    report = scan(f"{local_server}/{site}/", settle_ms=2500)
    assert report.result("P1") == expected


def test_p1_iframe_cookie_flagged_third_party(local_server):
    report = scan(f"{local_server}/p1_iframe_tracker/", settle_ms=1500)
    names = {f.detail["name"]: f.detail for f in report.get("P1").findings}
    assert names["IDE"]["third_party"] is True


def test_p1_finding_carries_legal_basis(local_server):
    report = scan(f"{local_server}/p1_cookie_before_consent/", settle_ms=500)
    r = report.get("P1")
    assert any("5(3)" in b for b in r.legal_basis)
    assert {f.detail["name"] for f in r.findings} == {"_ga", "_fbp"}


@pytest.mark.parametrize("name,cls", [
    ("_ga", "tracking"), ("_ga_ABC123", "tracking"), ("_fbp", "tracking"),
    ("PHPSESSID", "essential"), ("OptanonConsent", "essential"),
    ("cmplz_marketing", "essential"), ("acme_pref", "unknown"),
    ("_gallery", "unknown"),  # must not match _ga$
])
def test_classify(name, cls):
    assert classify(name)[0] == cls


def test_gate_blocks_on_violation(local_server):
    assert main(["gate", f"{local_server}/p1_cookie_before_consent/", "--settle", "500"]) == 1


def test_gate_passes_clean_site(local_server):
    assert main(["gate", f"{local_server}/p1_clean/", "--settle", "500"]) == 0


def test_unreachable_site_exits_2():
    assert main(["scan", "http://127.0.0.1:1/", "--settle", "0"]) == 2


def test_scan_never_blocks(local_server):
    assert main(["scan", f"{local_server}/p1_cookie_before_consent/", "--settle", "500"]) == 0

"""v0.2 production features: mobile, subdomains, robots.txt, retries/timeout, scope statement, CLI flags."""

from pathlib import Path

import pytest

from rulegate_gr import config as cfgmod
from rulegate_gr import scan
from rulegate_gr.cli import main
from rulegate_gr.report_html import render
from rulegate_gr.scanner import NOT_CHECKED, __version__, same_site
from rulegate_gr.serve import LocalSite

FIX = Path(__file__).parent / "fixtures"


# ---- mobile

def test_mobile_viewport_detects_banner(local_server):
    rep = scan(f"{local_server}/p4_accept_reject/", settle_ms=400, stub_external=True, interact=False, mobile=True)
    assert rep.meta["viewport"] == "mobile" and rep.meta["banner"]["found"]
    assert "mobile" in render(rep)


def test_desktop_is_default(local_server):
    rep = scan(f"{local_server}/p1_clean/", settle_ms=300, stub_external=True, interact=False)
    assert rep.meta["viewport"] == "desktop"


# ---- subdomains

@pytest.mark.parametrize("host,other,subs,expected", [
    ("www.site.gr", "www.site.gr", False, True),
    ("www.site.gr", "shop.site.gr", False, False),
    ("www.site.gr", "shop.site.gr", True, True),
    ("www.site.gr", "site.gr", True, True),
    ("www.site.gr", "notsite.gr", True, False),
    ("www.site.gr", "site.gr.evil.com", True, False),
    ("127.0.0.1", "127.0.0.1", True, True),
    ("127.0.0.1", "localhost", True, False),
    ("www.site.gr", "", True, False),
])
def test_same_site(host, other, subs, expected):
    assert same_site(host, other, subs) is expected


# ---- robots.txt

def _crawl_robots(respect):
    with LocalSite(FIX / "crawl_robots") as base:
        return scan(base + "/", settle_ms=300, stub_external=True, interact=False, max_pages=10,
                    respect_robots=respect)


def test_robots_disallow_is_honoured():
    rep = _crawl_robots(True)
    names = sorted(p.rsplit("/", 1)[-1] for p in rep.meta["pages"])
    assert names == ["", "page1.html", "page3.html"]
    assert [p.rsplit("/", 1)[-1] for p in rep.meta["robots_blocked"]] == ["page2.html"]


def test_robots_can_be_ignored():
    rep = _crawl_robots(False)
    assert len(rep.meta["pages"]) == 4 and rep.meta["robots_blocked"] == []


def test_no_robots_file_means_everything_allowed(local_server):
    rep = scan(f"{local_server}/crawl_site/", settle_ms=300, stub_external=True, interact=False, max_pages=5)
    assert len(rep.meta["pages"]) == 5 and rep.meta["robots_blocked"] == []


# ---- retries / timeout

def test_unreachable_with_retries_still_exits_2():
    assert main(["scan", "http://127.0.0.1:1/", "--settle", "0", "--retries", "1", "--timeout", "2000"]) == 2


# ---- overall deadline

def test_watchdog_raises_scan_timeout(local_server):
    from rulegate_gr.scanner import ScanTimeout
    import time
    t0 = time.time()
    with pytest.raises(ScanTimeout):
        scan(f"{local_server}/crawl_site/", settle_ms=5000, stub_external=True, interact=False,
             max_pages=5, max_seconds=2)
    assert time.time() - t0 < 30  # the browser was killed, nothing waited for the full crawl


def test_a11y_skips_third_party_frames(local_server):
    # p4_iframe_cmp embeds a cross-site (localhost) frame whose document has no lang attribute.
    # That frame is third-party and must not be scanned: no html-has-lang finding may appear.
    rep = scan(f"{local_server}/p4_iframe_cmp/", settle_ms=400, stub_external=True, interact=False)
    rules = {f.detail.get("rule") for f in rep.get("A11Y").findings}
    assert "html-has-lang" not in rules
    # the same-origin frame in a11y_iframe_violation IS scanned (see test_a11y_iframe_is_scanned)


def test_max_seconds_gives_exit_2(local_server, capsys):
    # a deadline no real scan can meet -> exit 2 with a clear message, no hang
    code = main(["scan", f"{local_server}/p1_clean/", "--settle", "0", "--max-seconds", "0.01"])
    assert code == 2 and "δευτερόλεπτα" in capsys.readouterr().err


def test_max_seconds_default_is_generous(local_server):
    assert main(["scan", f"{local_server}/p1_clean/", "--settle", "300"]) == 0


# ---- scope statement and version

def test_not_checked_is_in_meta_and_html(local_server):
    rep = scan(f"{local_server}/p1_clean/", settle_ms=300, stub_external=True, interact=False)
    assert rep.meta["not_checked"] == NOT_CHECKED and len(NOT_CHECKED) >= 5
    assert rep.meta["tool_version"] == __version__
    html = render(rep)
    assert "Τι δεν ελέγχθηκε" in html and NOT_CHECKED[0] in html and __version__ in html


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and __version__ in capsys.readouterr().out


# ---- CLI flags reach scan()

def test_cli_flags_are_forwarded(local_server, monkeypatch):
    import rulegate_gr.cli as cli
    seen = {}

    def fake_scan(url, **kw):
        seen.update(kw)
        return scan(url, 300, stub_external=True, interact=False)
    monkeypatch.setattr(cli, "scan", fake_scan)
    assert main(["scan", f"{local_server}/p1_clean/", "--settle", "300", "--mobile", "--include-subdomains",
                 "--timeout", "12345", "--retries", "3", "--no-robots", "--pages", "2"]) == 0
    assert seen["mobile"] is True and seen["include_subdomains"] is True
    assert seen["timeout_ms"] == 12345 and seen["retries"] == 3
    assert seen["respect_robots"] is False and seen["max_pages"] == 2


def test_config_flags(tmp_path):
    p = tmp_path / "rulegate.yml"
    p.write_text("mobile: true\ninclude_subdomains: true\n", encoding="utf-8")
    cfg = cfgmod.load(p)
    assert cfg.mobile is True and cfg.include_subdomains is True
    p.write_text("mobile: yes please\n", encoding="utf-8")
    with pytest.raises(cfgmod.ConfigError, match="true/false"):
        cfgmod.load(p)


def test_config_flags_reach_scan(local_server, tmp_path, monkeypatch):
    p = tmp_path / "rulegate.yml"
    p.write_text("mobile: true\n", encoding="utf-8")
    import rulegate_gr.cli as cli
    seen = {}

    def fake_scan(url, **kw):
        seen.update(kw)
        return scan(url, 300, stub_external=True, interact=False)
    monkeypatch.setattr(cli, "scan", fake_scan)
    assert main(["scan", f"{local_server}/p1_clean/", "--settle", "300", "--config", str(p)]) == 0
    assert seen["mobile"] is True

"""Day 11: rulegate.yml per-site configuration."""

from pathlib import Path

import pytest

from rulegate_gr import config as cfgmod
from rulegate_gr import scan
from rulegate_gr.cli import main

FIX = Path(__file__).parent / "fixtures"


def _write(tmp_path, text):
    p = tmp_path / "rulegate.yml"
    p.write_text(text, encoding="utf-8")
    return p


# ---- parsing (no browser)

def test_defaults_when_no_file(tmp_path):
    cfg = cfgmod.load(cwd=tmp_path)
    assert cfg.source is None and cfg.severity == {} and cfg.pages is None


def test_autodiscover_in_cwd(tmp_path):
    _write(tmp_path, "pages: 3\nsettle_ms: 500\n")
    cfg = cfgmod.load(cwd=tmp_path)
    assert cfg.pages == 3 and cfg.settle_ms == 500 and cfg.source.endswith("rulegate.yml")


def test_full_file(tmp_path):
    p = _write(tmp_path, "severity:\n  A11Y: warning\ndisable: [T2]\nessential_cookies: [shop_*, sid]\n")
    cfg = cfgmod.load(p)
    assert cfg.severity_of("A11Y", "blocker") == "warning"
    assert cfg.severity_of("P1", "blocker") == "blocker"
    assert cfg.disable == ["T2"]
    assert cfg.is_essential("shop_cart") and cfg.is_essential("sid") and not cfg.is_essential("_ga")


def test_example_file_is_valid():
    cfg = cfgmod.load(Path(__file__).parent.parent / "examples" / "rulegate.yml")
    assert cfg.severity == {"A11Y": "warning", "T2": "info"} and cfg.pages == 5


@pytest.mark.parametrize("text,msg", [
    ("severity:\n  P9: blocker\n", "άγνωστος κανόνας"),
    ("severity:\n  P1: critical\n", "severity"),
    ("disable: [NOPE]\n", "άγνωστος κανόνας"),
    ("pages: 0\n", "pages"),
    ("settle_ms: -1\n", "settle_ms"),
    ("foo: 1\n", "άγνωστα κλειδιά"),
    ("essential_cookies: 5\n", "λίστα"),
    ("- just\n- a list\n", "mapping"),
])
def test_invalid_configs(tmp_path, text, msg):
    with pytest.raises(cfgmod.ConfigError, match=msg):
        cfgmod.load(_write(tmp_path, text))


def test_missing_explicit_file(tmp_path):
    with pytest.raises(cfgmod.ConfigError, match="δεν βρέθηκε"):
        cfgmod.load(tmp_path / "nope.yml")


# ---- effect on scans

def _scan(server, site, cfg, **kw):
    return scan(f"{server}/{site}/", settle_ms=400, stub_external=True, interact=False, config=cfg, **kw)


def test_severity_override_unblocks_gate(local_server, tmp_path):
    cfg = cfgmod.load(_write(tmp_path, "severity:\n  A11Y: warning\n"))
    rep = _scan(local_server, "a11y_missing_alt", cfg)
    assert rep.result("A11Y") == "fail"          # the finding is still reported
    assert rep.get("A11Y").severity == "warning"
    assert not rep.blockers                      # but it no longer blocks
    assert rep.meta["config"]["severity"] == {"A11Y": "warning"}


def test_disable_rule_is_skipped(local_server, tmp_path):
    cfg = cfgmod.load(_write(tmp_path, "disable: [A11Y]\n"))
    rep = _scan(local_server, "a11y_missing_alt", cfg)
    r = rep.get("A11Y")
    assert r.status == "skipped" and r.findings[0].detail == {"disabled": True}
    assert "rulegate.yml" in r.findings[0].message


def test_essential_cookie_declared_by_site(local_server, tmp_path):
    # p1_unknown_cookie sets 'acme_pref' -> WARN by default
    assert _scan(local_server, "p1_unknown_cookie", cfgmod.Config()).result("P1") == "warn"
    cfg = cfgmod.load(_write(tmp_path, "essential_cookies: [acme_*]\n"))
    assert _scan(local_server, "p1_unknown_cookie", cfg).result("P1") == "pass"


def test_essential_cookie_cannot_whitelist_known_tracker_by_accident(local_server, tmp_path):
    # declaring _ga as essential IS allowed (the site takes responsibility) and is recorded in meta
    cfg = cfgmod.load(_write(tmp_path, "essential_cookies: ['_ga']\n"))
    rep = _scan(local_server, "p1_cookie_before_consent", cfg)
    assert rep.result("P1") == "fail"  # _fbp still there
    assert {f.detail["name"] for f in rep.get("P1").findings} == {"_fbp"}
    assert rep.meta["config"]["essential_cookies"] == ["_ga"]


def test_cli_picks_up_config_and_defaults(local_server, tmp_path, monkeypatch):
    _write(tmp_path, "severity:\n  A11Y: info\npages: 1\nsettle_ms: 300\n")
    monkeypatch.chdir(tmp_path)
    import rulegate_gr.cli as cli
    seen = {}

    def fake_scan(url, **kw):
        seen.update(settle_ms=kw["settle_ms"], max_pages=kw["max_pages"], config=kw["config"])
        return scan(url, kw["settle_ms"], stub_external=True, interact=False, max_pages=kw["max_pages"],
                    config=kw["config"])
    monkeypatch.setattr(cli, "scan", fake_scan)
    assert main(["gate", f"{local_server}/a11y_missing_alt/"]) == 0
    assert seen["settle_ms"] == 300 and seen["max_pages"] == 1
    assert seen["config"].severity == {"A11Y": "info"}


def test_cli_explicit_flags_beat_config(local_server, tmp_path, monkeypatch):
    p = _write(tmp_path, "settle_ms: 9999\npages: 4\n")
    import rulegate_gr.cli as cli
    seen = {}

    def fake_scan(url, **kw):
        seen.update(settle_ms=kw["settle_ms"], max_pages=kw["max_pages"])
        return scan(url, 300, stub_external=True, interact=False, config=kw["config"])
    monkeypatch.setattr(cli, "scan", fake_scan)
    assert main(["scan", f"{local_server}/p1_clean/", "--config", str(p), "--settle", "300", "--pages", "1"]) == 0
    assert seen == {"settle_ms": 300, "max_pages": 1}


def test_cli_invalid_config_exits_2(tmp_path, capsys):
    p = _write(tmp_path, "severity:\n  P1: nope\n")
    assert main(["scan", "http://127.0.0.1:1/", "--config", str(p)]) == 2
    assert "severity" in capsys.readouterr().err

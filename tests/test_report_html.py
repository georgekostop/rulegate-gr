"""Day 12: HTML report. A golden file guards the layout; volatile bits are normalised."""

import os
import re
from pathlib import Path

from rulegate_gr import scan
from rulegate_gr.cli import main
from rulegate_gr.models import Finding, Report, RuleResult
from rulegate_gr.report_html import render

GOLDEN = Path(__file__).parent / "golden"


def _normalise(html: str) -> str:
    html = re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:PORT", html)
    html = re.sub(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00", "TIMESTAMP", html)
    html = re.sub(r"Χρόνος \(ms\): \d+", "Χρόνος (ms): N", html)
    return html


def test_golden_report(local_server):
    rep = scan(f"{local_server}/p4_ignored_after_reload/", settle_ms=800, stub_external=True)
    html = _normalise(render(rep))
    golden = GOLDEN / "p4_ignored_after_reload.html"
    if os.environ.get("RULEGATE_UPDATE_GOLDEN") or not golden.exists():
        GOLDEN.mkdir(exist_ok=True)
        golden.write_text(html, encoding="utf-8")
    assert html == golden.read_text(encoding="utf-8")


def test_report_mentions_every_rule_and_legal_basis(local_server):
    rep = scan(f"{local_server}/p1_cookie_before_consent/", settle_ms=400, stub_external=True, interact=False)
    html = render(rep)
    for r in rep.results:
        assert f"<b>{r.rule_id}</b>" in html
    assert "GATE: BLOCKED" in html and "P1" in html
    assert "ePrivacy 2002/58/ΕΚ άρθρο 5(3)" in html
    assert "_ga" in html and "_fbp" in html
    assert 'lang="el"' in html and "<script" not in html.lower()  # self-contained, no scripts


def test_report_escapes_untrusted_text():
    rep = Report(url="http://x/", final_url="http://x/", results=[RuleResult(
        rule_id="P1", title="t", legal_basis=["b"], severity="blocker", status="fail",
        findings=[Finding("<script>alert(1)</script>", {"host": "<img onerror=x>"})])],
        meta={"banner": {"found": True, "text": "<b>cookies</b>", "buttons": []}})
    html = render(rep)
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    assert "<img onerror" not in html and "&lt;b&gt;cookies" in html


def test_passed_report_verdict(local_server):
    rep = scan(f"{local_server}/p4_reject_respected/", settle_ms=800, stub_external=True)
    assert "GATE: PASSED" in render(rep)


def test_cli_html_flag(local_server, tmp_path, monkeypatch):
    import rulegate_gr.cli as cli
    monkeypatch.setattr(cli, "scan", lambda url, **kw: scan(
        url, kw["settle_ms"], stub_external=True, interact=False, config=kw["config"]))
    out = tmp_path / "r.html"
    assert main(["scan", f"{local_server}/p1_clean/", "--settle", "300", "--html", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert text.startswith("<!doctype html>") and "RuleGate GR" in text

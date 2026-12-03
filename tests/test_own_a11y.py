"""The tool passes its own accessibility rule: the app, the user guide, and both reports it writes.
An accessibility checker that people with disabilities cannot use would undercut its own argument."""

from pathlib import Path

import pytest

from rulegate_gr import scan
from rulegate_gr.report_html import render
from rulegate_gr.report_simple import render_simple
from rulegate_gr.serve import LocalSite

from test_report_simple import _eshop_report

PKG = Path(__file__).resolve().parents[1] / "rulegate_gr"


def _a11y(folder) -> tuple[str, list[str]]:
    with LocalSite(str(folder)) as base:
        rep = scan(base + "/", settle_ms=600, stub_external=True, interact=False)
    r = rep.get("A11Y")
    return r.status, [f.message for f in r.findings]


@pytest.mark.parametrize("folder", ["webui", "data/guide"])
def test_app_and_guide_pass_their_own_accessibility_check(folder):
    status, findings = _a11y(PKG / folder)
    assert status == "pass", findings


@pytest.mark.parametrize("render_fn", [render, render_simple])
def test_reports_pass_their_own_accessibility_check(render_fn, tmp_path):
    (tmp_path / "index.html").write_text(render_fn(_eshop_report()), encoding="utf-8")
    status, findings = _a11y(tmp_path)
    assert status == "pass", findings

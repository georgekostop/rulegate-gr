"""Desktop app: import, helpers, and an off-screen window build (skipped where there is no display)."""

from pathlib import Path

import pytest

from rulegate_gr import gui
from rulegate_gr.serve import LocalSite
from rulegate_gr import scan

REPO = Path(__file__).parent.parent


def test_helpers():
    assert gui.slug("https://www.example.gr/x") == "www.example.gr"
    assert gui.install_browser_command()[-2:] == ["install", "chromium"]
    assert gui.browsers_dir().name in ("ms-playwright",) or gui.browsers_dir().exists()


def test_selftest_builds_window():
    try:
        import tkinter
        tkinter.Tk().destroy()
    except Exception:  # noqa: BLE001 - no display (CI)
        pytest.skip("no display")
    assert gui.main(["--selftest"]) == 0


def test_example_site_passes_the_gate():
    with LocalSite(REPO / "examples" / "my-site") as base:
        rep = scan(base + "/", settle_ms=800, stub_external=True, max_pages=2)
    assert not rep.blockers, [(r.rule_id, [f.message for f in r.findings]) for r in rep.results if r.status == "fail"]
    assert rep.result("P4") == "pass" and rep.result("A11Y") == "pass"

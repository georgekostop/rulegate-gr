"""Day 15: gate a static directory (CI / pre-commit) and sanity-check the workflow files."""

from pathlib import Path

import pytest
import yaml

from rulegate_gr.cli import main
from rulegate_gr.serve import LocalSite

REPO = Path(__file__).parent.parent
FIX = Path(__file__).parent / "fixtures"


def test_gate_serve_compliant_site_passes():
    assert main(["gate", "--serve", str(FIX / "p4_reject_respected"), "--settle", "500"]) == 0


def test_gate_serve_non_compliant_site_blocked(tmp_path):
    out = tmp_path / "r.json"
    assert main(["gate", "--serve", str(FIX / "p1_cookie_before_consent"), "--settle", "500", "--json", str(out)]) == 1
    assert '"blocked": true' in out.read_text(encoding="utf-8")


def test_serve_with_subpath():
    # --serve DIR plus a path under it
    assert main(["gate", "--serve", str(FIX), "p1_clean/", "--settle", "500"]) == 0


def test_missing_url_and_serve_is_usage_error(capsys):
    assert main(["gate", "--settle", "0"]) == 2
    assert "--serve" in capsys.readouterr().err


def test_serve_missing_dir():
    with pytest.raises(FileNotFoundError):
        with LocalSite(FIX / "does_not_exist"):
            pass


@pytest.mark.parametrize("path", [".github/workflows/ci.yml", "examples/ci/rulegate.yml"])
def test_workflow_files_are_valid_yaml_and_call_the_gate(path):
    data = yaml.safe_load((REPO / path).read_text(encoding="utf-8"))
    assert "jobs" in data and (True in data or "on" in data)  # PyYAML reads `on:` as True
    steps = [s for job in data["jobs"].values() for s in job["steps"]]
    assert any("rulegate-gr gate" in (s.get("run") or "") for s in steps)


def test_pre_commit_template():
    data = yaml.safe_load((REPO / "examples/pre-commit-config.yaml").read_text(encoding="utf-8"))
    (hook,) = data["repos"][0]["hooks"]
    assert hook["entry"].startswith("rulegate-gr gate --serve")
    assert hook["stages"] == ["pre-push"]

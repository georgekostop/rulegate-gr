"""Days 18–19: dashboard, evaluation metrics, WEC comparison, demo repo fail → fix → pass."""

import json
import sys
from pathlib import Path

import pytest

from rulegate_gr import scan
from rulegate_gr.config import Config
from rulegate_gr.dashboard import build
from rulegate_gr.evaluate import load_labels, metrics, predictions_from_reports, slug, table
from rulegate_gr.serve import LocalSite

REPO = Path(__file__).parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from compare_wec import compare  # noqa: E402


# ---- demo repo (Day 18)

def _gate(directory):
    # the demo shop is declared an EAA service (--scope eaa in its workflow), as a real owner would
    cfg = Config(a11y_scope="eaa")
    with LocalSite(directory) as base:
        return scan(base + "/", settle_ms=800, stub_external=True, max_pages=2, config=cfg)


def test_demo_site_is_blocked():
    rep = _gate(REPO / "demo_repo" / "site")
    ids = {r.rule_id for r in rep.blockers}
    assert {"P1", "P2", "A11Y", "T1"} <= ids, ids


def test_demo_site_fixed_passes():
    rep = _gate(REPO / "demo_repo" / "site-fixed")
    assert not rep.blockers, [(r.rule_id, [f.message for f in r.findings]) for r in rep.blockers]
    assert rep.result("P4") == "pass"  # reject is clicked and respected


# ---- dashboard

def test_dashboard_build(tmp_path):
    a = _gate(REPO / "demo_repo" / "site").to_dict()
    b = _gate(REPO / "demo_repo" / "site-fixed").to_dict()
    html = build([a, b])
    assert "2 sites" in html and "1 θα μπλοκάρονταν" in html
    assert "BLOCKED" in html and ">pass<" in html
    for rid in ("P1", "P4", "A11Y", "T1", "T2"):
        assert f"<th>{rid}</th>" in html


# ---- evaluation metrics (Day 19)

def test_metrics_and_table(tmp_path):
    labels = [
        {"url": "https://a.gr/", "rule": "P1", "truth": "fail"},
        {"url": "https://a.gr/", "rule": "P2", "truth": "pass"},
        {"url": "https://b.gr/", "rule": "P1", "truth": "pass"},
        {"url": "https://b.gr/", "rule": "P2", "truth": "fail"},
        {"url": "https://c.gr/", "rule": "P1", "truth": "fail"},   # no report -> missing
    ]
    preds = {"https://a.gr/": {"P1": "fail", "P2": "warn"}, "https://b.gr/": {"P1": "fail", "P2": "pass"}}
    m = metrics(labels, preds)
    assert m["P1"] == {"tp": 1, "fp": 1, "fn": 0, "tn": 0, "missing": 1, "n": 2,
                       "precision": 0.5, "recall": 1.0, "f1": pytest.approx(2 / 3)}
    assert m["P2"]["fn"] == 1 and m["P2"]["tn"] == 1 and m["P2"]["precision"] is None
    assert m["_all"]["n"] == 4 and m["_all"]["missing"] == 1
    # warn counted as positive flips P2 on a.gr into a false positive
    assert metrics(labels, preds, warn_as="fail")["P2"]["fp"] == 1
    t = table(m)
    assert "ΟΛΑ" in t and "P1" in t


def test_labels_csv_and_reports_dir(tmp_path):
    labels = load_labels(REPO / "evaluation" / "labels.example.csv")
    assert len(labels) == 14 and {l["truth"] for l in labels} == {"fail", "pass"}
    bad = tmp_path / "bad.csv"
    bad.write_text("url,rule,truth\nhttps://x/,P1,maybe\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_labels(bad)
    rep = _gate(REPO / "demo_repo" / "site").to_dict()
    (tmp_path / "r.json").write_text(json.dumps(rep), encoding="utf-8")
    preds = predictions_from_reports(tmp_path)
    assert preds[rep["url"]]["P1"] == "fail"
    assert slug("https://www.example.gr/") == "www_example_gr" and slug("https://a.gr/x/y") == "a_gr_x_y"


# ---- WEC comparison

def test_compare_wec():
    wec = {"cookies": [{"name": "_ga"}, {"name": "PHPSESSID"}],
           "beacons": [{"url": "https://www.google-analytics.com/collect"}],
           "hosts": {"requests": {"thirdParty": ["fonts.gstatic.com"]}}}
    rg = {"results": [
        {"rule_id": "P1", "findings": [{"detail": {"name": "_ga"}}, {"detail": {"name": "_fbp"}}]},
        {"rule_id": "P2", "findings": [{"detail": {"host": "www.google-analytics.com"}}]},
    ]}
    res = compare(wec, rg)
    assert res["cookies"] == {"both": ["_ga"], "only_wec": ["PHPSESSID"], "only_rulegate": ["_fbp"]}
    assert res["hosts"]["both"] == ["www.google-analytics.com"] and res["hosts"]["only_wec"] == ["fonts.gstatic.com"]

"""Day 13: repeated runs must agree."""

from rulegate_gr.stability import run_many, summarize


def test_fixture_is_stable_across_runs(local_server):
    res = run_many(f"{local_server}/p2_tracker_preconsent/", runs=3, settle_ms=400,
                   stub_external=True, interact=False)
    assert res["stable"] is True and res["unstable"] == {}
    assert res["statuses"]["P2"] == ["fail"] * 3
    assert res["blocked"] == [True] * 3
    text = summarize(res)
    assert "ΣΤΑΘΕΡΟ" in text and "P2     fail    fail    fail" in text


def test_summarize_flags_unstable():
    res = {"url": "u", "runs": 2, "statuses": {"P1": ["pass", "fail"], "P2": ["pass", "pass"]},
           "blocked": [False, True], "stable": False, "unstable": {"P1": ["pass", "fail"]}}
    text = summarize(res)
    assert "ΑΣΤΑΘΕΣ: P1" in text and "P1     pass    fail     ΟΧΙ" in text

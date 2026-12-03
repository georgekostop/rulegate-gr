"""A bot-challenge / IP-block page must never be rated as a compliant site."""

import pytest

from rulegate_gr import scan
from rulegate_gr.scanner import CHALLENGE_RE


def test_challenge_page_is_not_rated(local_server):
    rep = scan(f"{local_server}/challenge_page/", settle_ms=300, stub_external=True, interact=False)
    assert rep.meta["challenge"] == "Just a moment..."
    assert all(r.status == "skipped" for r in rep.results)
    assert not rep.blockers and not rep.to_dict()["blocked"]
    (f,) = rep.get("P1").findings
    assert "ελέγχου bot" in f.message and f.detail["challenge"] == "Just a moment..."


def test_normal_fixture_is_not_a_challenge(local_server):
    rep = scan(f"{local_server}/a11y_clean/", settle_ms=300, stub_external=True, interact=False)
    assert rep.meta["challenge"] is None
    assert any(r.status != "skipped" for r in rep.results)


@pytest.mark.parametrize("text", [
    "Just a moment...", "Attention Required! | Cloudflare", "Access Denied",
    "Request unsuccessful. Incapsula incident ID: 1", "Verify you are human",
    "Η διεύθυνση IP σου έχει αποκλειστεί.", "Η πρόσβασή σας έχει περιοριστεί λόγω ύποπτης δραστηριότητας",
])
def test_challenge_phrases(text):
    assert CHALLENGE_RE.search(text)


@pytest.mark.parametrize("text", [
    "Οικονομικό Πανεπιστήμιο Αθηνών", "Shopexample - Σύγκριση τιμών", "Πολιτική cookies και απορρήτου",
    "Η πρόσβαση στις υπηρεσίες γίνεται με κωδικούς TaxisNet",
])
def test_ordinary_titles_are_not_challenges(text):
    assert not CHALLENGE_RE.search(text)

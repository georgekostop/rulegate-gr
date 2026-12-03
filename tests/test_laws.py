"""Verbatim law text (rulegate_gr/data/laws.json) behind every rule's legal basis."""

import pytest
import yaml

from rulegate_gr import scope
from rulegate_gr.laws import BASIS, JUDGEMENT, MARK, SHORT, annotate, gap, provisions, refs_for

RULES = yaml.safe_load((__import__("pathlib").Path(__file__).parents[1] / "rulegate_gr" / "rules.yaml").read_text(encoding="utf-8"))["rules"]


def test_every_provision_has_text_source_and_url():
    for k, law in provisions().items():
        assert law["cite"] and law["title"] and law["url"].startswith("https://") and law["source"], k
        if k != "en301549":
            assert law["text"] and all(len(t) > 40 for t in law["text"]), k
            assert law["retrieved"], k


def test_marked_phrases_occur_verbatim():
    laws = provisions()
    for table in (MARK, JUDGEMENT):
        for k, phrases in table.items():
            text = " ".join(laws[k]["text"])
            for p in phrases:
                assert p in text, (k, p)


def test_known_verbatim_anchors():
    """Spot checks against the official wording (EUR-Lex EL, ν. 3471/2006 as replaced by ν. 4070/2012)."""
    laws = provisions()
    assert "επιτρέπεται μόνον εάν ο συγκεκριμένος συνδρομητής ή χρήστης έχει δώσει τη συγκατάθεσή του" in laws["eprivacy_5_3"]["text"][0]
    assert laws["n3471_4_5"]["text"][0].startswith("5. Η αποθήκευση πληροφοριών")
    assert "Η ανάκληση της συγκατάθεσης είναι εξίσου εύκολη με την παροχή της." in laws["gdpr_7_3"]["text"][0]
    assert "το αργότερο κατά τη στιγμή της πρώτης αλληλεπίδρασης ή έκθεσης" in laws["ai_50_5"]["text"][0]
    assert laws["ai_50_4"]["text"][1].startswith("Οι φορείς εφαρμογής συστήματος ΤΝ που δημιουργεί ή χειρίζεται κείμενο")


@pytest.mark.parametrize("rule_id", list(RULES))
def test_every_basis_line_links_to_a_provision(rule_id):
    basis = RULES[rule_id]["legal_basis"]
    refs = refs_for({"rule_id": rule_id, "status": "fail", "legal_basis": basis, "findings": []})
    assert len(refs) == len(basis)
    for b in refs:
        assert b["laws"], (rule_id, b["basis"])
        for law in b["laws"]:
            assert law["short"] == SHORT[law["id"]]


def test_a11y_bases_from_scope_link_too():
    for declared in ("public", "eaa"):
        _sev, basis, _why = scope.a11y_law({}, declared)
        refs = refs_for({"rule_id": "A11Y", "status": "fail", "legal_basis": basis, "findings": []})
        assert all(b["laws"] for b in refs), declared
    ids = {law["id"] for b in refs_for({"rule_id": "A11Y", "status": "fail", "legal_basis": scope.PUBLIC_BASIS, "findings": []})
           for law in b["laws"]}
    assert {"wad_4", "n4727_39_1"} <= ids


def test_image_alt_adds_the_non_text_content_point():
    basis = scope.EAA_BASIS
    f = [{"message": "x", "detail": {"rule": "image-alt", "criteria": [{"sc": "1.1.1"}]}}]
    ids = [law["id"] for b in refs_for({"rule_id": "A11Y", "status": "fail", "legal_basis": basis, "findings": f}) for law in b["laws"]]
    assert "eaa_annex1_3_b_vi" in ids
    ids = [law["id"] for b in refs_for({"rule_id": "A11Y", "status": "fail", "legal_basis": basis, "findings": []}) for law in b["laws"]]
    assert "eaa_annex1_3_b_vi" not in ids


def test_gap_sentences_follow_the_findings():
    cookies = [{"detail": {"name": "_ga"}}, {"detail": {"name": "_gid"}}]
    kind, s = gap("P1", "fail", cookies, {})
    assert kind == "missing" and "_ga, _gid" in s
    kind, s = gap("P1", "warn", cookies, {})
    assert kind == "review" and "απολύτως αναγκαία" in s
    reqs = [{"detail": {"host": "www.googletagmanager.com", "category": "tag-manager"}},
            {"detail": {"host": "connect.facebook.net", "category": "marketing"}}]
    kind, s = gap("P2", "fail", reqs, {})
    assert "connect.facebook.net" in s and "googletagmanager" not in s     # the tag manager alone is not the evidence
    assert gap("P4", "skipped", [], {})[0] == "not_checked"
    assert gap("T1", "pass", [], {})[0] == "met"
    assert gap("T2", "warn", [], {})[0] == "review"


def test_annotate_does_not_touch_other_fields():
    rep = {"meta": {}, "results": [{"rule_id": "T1", "status": "fail", "legal_basis": RULES["T1"]["legal_basis"], "findings": []}]}
    out = annotate(rep)
    assert out is rep and set(rep["results"][0]) == {"rule_id", "status", "legal_basis", "findings", "basis_refs", "finding_refs", "pass_reason"}


def test_basis_fragments_are_distinct_enough():
    # «50(3)-(4)» must not also be read as «50(4)», and «άρθρο 25» must not catch «25.2.2020»
    frags = [f for f, _ in BASIS]
    assert "50(4)" not in "AI Act άρθρο 50(3)-(4)"
    assert "άρθρο 25" not in "ΑΠΔΠΧ Συστάσεις 25.2.2020"
    assert len(frags) == len(set(frags))


def test_every_finding_sentence_is_verbatim():
    from rulegate_gr.laws import SENT
    laws = provisions()
    for key, (lid, sentence) in SENT.items():
        assert sentence in " ".join(laws[lid]["text"]), key


def test_findings_map_to_the_sentence_they_rest_on():
    from rulegate_gr.laws import judge_finding
    ga = {"message": "Tracking cookie '_ga'", "detail": {"name": "_ga", "class": "tracking", "label": "Google Analytics (analytics)"}}
    j = judge_finding("P1", "fail", ga, set())
    assert j["verdict"] == "violation" and [r["id"] for r in j["refs"]] == ["eprivacy_5_3", "n3471_4_5", "dpa_A4"]
    assert "έχει δώσει τη συγκατάθεσή του" in j["refs"][0]["sentence"] and "_ga" in j["why"]
    fbp = {"message": "x", "detail": {"name": "_fbp", "class": "tracking", "label": "Meta Pixel (marketing)"}}
    assert judge_finding("P1", "fail", fbp, set())["refs"][-1]["id"] == "dpa_A3"
    unknown = {"message": "Μη ταξινομημένο cookie 'cp_x'", "detail": {"name": "cp_x", "class": "unknown"}}
    j = judge_finding("P1", "warn", unknown, set())
    assert j["verdict"] == "review" and "απολύτως αναγκαία" in j["refs"][0]["sentence"] and j["refs"][-1]["id"] == "dpa_A2"
    gtm = {"message": "Φόρτωση Google Tag Manager", "detail": {"host": "www.googletagmanager.com", "category": "tag-manager", "vendor": "GTM"}}
    assert judge_finding("P2", "warn", gtm, set())["verdict"] == "review"
    ga_req = {"message": "Request", "detail": {"host": "www.google-analytics.com", "category": "analytics", "vendor": "Google Analytics"}}
    j = judge_finding("P2", "fail", ga_req, set())
    assert j["verdict"] == "violation" and "dpa_A4" in [r["id"] for r in j["refs"]]
    after = judge_finding("P4", "fail", ga_req, set())
    assert "Απόρριψη" in after["why"] and after["refs"][0]["id"] == "gdpr_6_1_a"
    no_reject = judge_finding("P4", "skipped", {"message": "Δεν υπάρχει κουμπί «Απόρριψη» στο banner, δεν ελέγχεται", "detail": {}}, set())
    assert no_reject["verdict"] == "not_checked" and no_reject["refs"][0]["id"] == "dpa_C4"
    alt = {"message": "Images must have alternative text", "detail": {"rule": "image-alt", "criteria": [{"sc": "1.1.1"}]}}
    j = judge_finding("A11Y", "fail", alt, {"eaa_4_3", "eaa_annex1_3_c", "n4994_5_2"})
    assert [r["id"] for r in j["refs"]] == ["eaa_annex1_3_b_vi", "n4994_5_2"]
    assert [r["id"] for r in judge_finding("A11Y", "fail", alt, {"wad_4", "n4727_39_1"})["refs"]] == ["wad_4", "n4727_39_1"]
    bot = judge_finding("T1", "fail", {"message": "Chatbot", "detail": {}}, set())
    assert bot["verdict"] == "violation" and bot["refs"][-1]["sentence"].startswith("εκτός εάν αυτό είναι προφανές")
    assert judge_finding("T1", "pass", {"message": "Δεν εντοπίστηκε chat/chatbot widget", "detail": {}}, set()) is None


def test_annotate_adds_one_reason_slot_per_finding():
    rep = {"meta": {}, "results": [{"rule_id": "P1", "status": "fail", "legal_basis": RULES["P1"]["legal_basis"],
                                    "findings": [{"message": "a", "detail": {"name": "_ga", "class": "tracking", "label": "GA (analytics)"}},
                                                 {"message": "b", "detail": {}}]}]}
    r = annotate(rep)["results"][0]
    assert len(r["finding_refs"]) == 2 and r["finding_refs"][0]["verdict"] == "violation" and r["finding_refs"][1] is None


def test_pass_reason_says_what_was_checked():
    from rulegate_gr.laws import pass_reason
    none = pass_reason("P1", "pass", {"checked": {"cookies_preconsent": 0, "cookies_essential": []}})
    assert none["case"] == "nothing" and "κανένα cookie" in none["why"] and none["refs"][0]["id"] == "eprivacy_5_3"
    ess = pass_reason("P1", "pass", {"checked": {"cookies_preconsent": 2, "cookies_essential": ["PHPSESSID", "rg_consent"]}})
    assert ess["case"] == "allowed" and "PHPSESSID, rg_consent" in ess["why"] and "απολύτως αναγκαία" in ess["refs"][0]["sentence"]
    own = pass_reason("P2", "pass", {"checked": {"requests_preconsent": 12, "third_party_count_preconsent": 0}})
    assert own["case"] == "nothing" and "12 requests" in own["why"]
    cdn = pass_reason("P2", "pass", {"checked": {"requests_preconsent": 9, "third_party_count_preconsent": 2,
                                                  "third_party_hosts_preconsent": ["fonts.gstatic.com", "cdn.example.net"]}})
    assert cdn["case"] == "allowed" and "fonts.gstatic.com" in cdn["why"]
    assert pass_reason("P4", "pass", {"reject_clicked": False}) is None
    clean = pass_reason("P4", "pass", {"reject_clicked": True, "reject_layer": 1, "checked": {"requests_postreject": 3}})
    assert clean["case"] == "nothing" and "τηρήθηκε" in clean["why"]
    kept = pass_reason("P4", "pass", {"reject_clicked": True, "checked": {"cookies_postreject_names": ["rg_consent"]}})
    assert kept["case"] == "allowed" and "rg_consent" in kept["why"]
    assert pass_reason("T2", "pass", {"images_checked": 0})["case"] == "nothing"
    assert pass_reason("T1", "pass", {"chat_vendors": []})["case"] == "nothing"
    assert pass_reason("P1", "fail", {"checked": {"cookies_preconsent": 1}}) is None


def test_p4_not_checked_tells_no_banner_from_banner_without_reject():
    from rulegate_gr.laws import judge_finding
    msg = {"message": "Δεν υπάρχει κουμπί «Απόρριψη» στο banner, δεν ελέγχεται"}
    no_banner = judge_finding("P4", "skipped", {**msg, "detail": {"_banner_found": False}}, set())
    assert "Δεν βρέθηκε banner" in no_banner["why"] and no_banner["refs"][0]["id"] == "dpa_C3"
    banner = judge_finding("P4", "skipped", {**msg, "detail": {"_banner_found": True}}, set())
    assert "Υπάρχει banner" in banner["why"] and banner["refs"][0]["id"] == "dpa_C4"

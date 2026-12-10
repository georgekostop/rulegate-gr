"""Simple report: the same findings in plain Greek, grouped as the full report judges them."""

from rulegate_gr.cli import main
from rulegate_gr.models import Finding, Report, RuleResult
from rulegate_gr.report_simple import render_simple


def _tracker(vendor, cat, host, t):
    return Finding(f"Request προς {vendor} ({cat}): αμφιλεγόμενο", {"host": host, "vendor": vendor, "category": cat, "t_ms": t,
                                                                      "third_party": True})


def _eshop_report() -> Report:
    """Shaped like a real e-shop scan: a11y fails (scope undeclared), GTM and analytics before and after reject."""
    gtm = Finding("Φόρτωση Google Tag Manager πριν τη συναίνεση: ελέγξτε αν στέλνει δεδομένα",
                  {"host": "www.googletagmanager.com", "vendor": "Google Tag Manager", "category": "tag-manager", "t_ms": 2890})
    gtm_after = Finding("Φόρτωση Google Tag Manager μετά την «Απόρριψη»: ελέγξτε αν στέλνει δεδομένα",
                        {**gtm.detail, "t_ms": 16640})
    cf = _tracker("Cloudflare Web Analytics (cookieless)", "analytics-cookieless", "static.cloudflareinsights.com", 1343)
    axe = lambda rule, sc, n: Finding(f"{rule} [{rule}, serious]", {  # noqa: E731
        "rule": rule, "impact": "serious", "help": rule, "nodes": n, "criteria": [{"sc": sc, "title": "x"}]})
    return Report("https://www.e-shop.example/", "https://www.e-shop.example/", "2026-12-03T21:04:00+00:00", [
        RuleResult("P1", "Cookies", ["ePrivacy"], "blocker", "warn", [
            Finding("Μη ταξινομημένο cookie '__cf_ob': χρειάζεται έλεγχος", {"name": "__cf_ob", "class": "unknown",
                                                                            "label": "unclassified"}),
            Finding("Λειτουργικό cookie '__zlcmid'", {"name": "__zlcmid", "class": "functional", "label": "Zendesk (functional)"})]),
        RuleResult("P2", "Trackers", ["ePrivacy"], "blocker", "warn", [cf, gtm]),
        RuleResult("P4", "Reject", ["GDPR 7(3)"], "blocker", "warn", [Finding(cf.message, {**cf.detail, "t_ms": 16702}), gtm_after]),
        RuleResult("A11Y", "WCAG", ["ν. 4994/2022"], "warning", "fail",
                   [axe("color-contrast", "1.4.3", 3), axe("link-name", "2.4.4", 1)]),
        RuleResult("T1", "Chat", ["AI Act 50"], "blocker", "warn", [Finding("Chat widget (Zendesk Chat) χωρίς ένδειξη AI", {
            "widgets": [], "vendors": [{"vendor": "Zendesk Chat", "kind": "livechat"}], "open": False})]),
        RuleResult("T2", "Images", ["AI Act 50"], "warning", "pass", [Finding("Καμία σήμανση AI σε 25 εικόνες",
                                                                              {"images_checked": 25})]),
    ], {"tool_version": "0.3.0", "reject_clicked": True, "banner": {"found": True}, "observation": {"observe_ms": 15000},
        "a11y_law": {"declared": None}, "scope": {"public": False, "eaa": ["ecommerce"]}, "anonymized": True})


def test_groups_and_counts_follow_the_full_report():
    html = render_simple(_eshop_report())
    assert '<div class="num v"><b>2</b>' in html        # two a11y violations
    assert '<div class="num r"><b>5</b>' in html        # 2 cookies + 2 trackers (merged) + chat
    assert '<div class="num o"><b>1</b>' in html        # images
    assert "Κείμενο με χαμηλή αντίθεση (3 σημεία)" in html and "Σύνδεσμος χωρίς κείμενο (1 στοιχείο)" in html
    assert "Τρία στοιχεία της σελίδας" in html and "Ένας σύνδεσμος (συνήθως εικονίδιο)" in html
    assert "Δεν μπλόκαρε" in html and "Αν δηλωθεί ως e-shop, τα ίδια ευρήματα μπλοκάρουν" in html
    assert "ανώνυμη αναφορά" in html and "3 Δεκεμβρίου 2026" in html


def test_a_tracker_before_and_after_reject_is_one_item():
    html = render_simple(_eshop_report())
    assert html.count("<h3>Google Tag Manager:") == 1
    assert "Google Tag Manager: πριν την επιλογή και μετά την «Απόρριψη»" in html
    assert "Φόρτωσε στα 2,9 δευτ. και ξανά μετά την άρνηση" in html
    assert "<h3>Cloudflare Web Analytics:" in html      # the category is said in words, not in brackets
    assert "Breyer" in html and "Τι να ελέγξεις" in html


def test_the_banner_buttons_are_named_as_the_site_writes_them():
    rep = _eshop_report()
    rep.meta["banner"] = {"found": True, "buttons": [{"role": "accept", "label": "συμφωνω"},
                                                     {"role": "reject", "label": "δε συμφωνω"}]}
    html = render_simple(rep)
    assert "πάτησε «Δε συμφωνώ» στο banner" in html and "«Απόρριψη»" not in html
    assert "Google Tag Manager: πριν την επιλογή και μετά το «Δε συμφωνώ»" in html
    assert "να φορτώνουν μόνο μετά το «Συμφωνώ»" in html


def test_summary_counts_in_words_and_chat_cookie_says_chat():
    html = render_simple(_eshop_report())
    assert "Βρήκε δύο προβλήματα προσβασιμότητας" in html
    assert ("Βρήκε επίσης τέσσερα cookies και υπηρεσίες τρίτων που φορτώνουν πριν ο επισκέπτης επιλέξει, δύο από αυτές "
            "και μετά την άρνησή του, καθώς και ένα chat") in html
    assert "Ανήκει στο chat του Zendesk" in html and "<h3>Chat (Zendesk) χωρίς" in html
    # trackers back after the refusal come in the order they came back: GTM (16,6 s) before Cloudflare (16,7 s)
    assert html.index("<h3>Google Tag Manager:") < html.index("<h3>Cloudflare Web Analytics:")


def test_hard_tracker_is_a_violation_and_blocks():
    rep = Report("https://s.example/", "https://s.example/", "2026-12-03T10:00:00+00:00", [
        RuleResult("P2", "Trackers", ["ePrivacy"], "blocker", "fail", [Finding(
            "Request προς Meta Pixel (advertising): connect.facebook.net, πριν τη συναίνεση",
            {"host": "connect.facebook.net", "vendor": "Meta Pixel", "category": "advertising", "t_ms": 900})])],
        {"banner": {"found": True}})
    html = render_simple(rep)
    assert '<div class="num v"><b>1</b>' in html and "Μπλόκαρε" in html
    assert "Meta Pixel: πριν από κάθε επιλογή" in html and "υπηρεσία διαφήμισης" in html


def test_escapes_untrusted_text():
    rep = Report("http://x/", "http://x/", "", [RuleResult("P1", "t", [], "blocker", "warn", [
        Finding("m", {"name": "<script>alert(1)</script>", "class": "unknown", "label": ""})])], {})
    html = render_simple(rep)
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html


def test_saved_json_renders_the_same():
    rep = _eshop_report()
    assert render_simple(Report.from_dict(rep.to_dict())) == render_simple(rep)


def test_cli_writes_the_simple_report(local_server, tmp_path):
    out = tmp_path / "apli.html"
    code = main(["scan", f"{local_server}/p1_cookie_before_consent/", "--settle", "300", "--observe", "0",
                 "--simple", str(out)])
    assert code == 0
    html = out.read_text(encoding="utf-8")
    assert "RULEGATE GR · ΑΝΑΦΟΡΑ ΕΛΕΓΧΟΥ" in html and "Με λίγα λόγια" in html and "Τι δεν ελέγχθηκε" in html

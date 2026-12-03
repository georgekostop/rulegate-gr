"""Evidence-based cookie classification, majority voting over runs, article-13 completeness."""

import time

from rulegate_gr.cli import majority_report
from rulegate_gr.data.cookies import _entropy_ok, classify_cookie
from rulegate_gr.models import Finding, Report, RuleResult

NOW = 1_800_000_000.0
YEAR = NOW + 400 * 86400


def _c(name, domain, value="x", expires=-1, http_only=False):
    return {"name": name, "domain": domain, "value": value, "expires": expires, "httpOnly": http_only}


def test_known_names_keep_their_class():
    assert classify_cookie(_c("_ga", ".site.gr"), None, "www.site.gr", NOW)[0] == "tracking"
    assert classify_cookie(_c("PHPSESSID", "www.site.gr"), None, "www.site.gr", NOW)[0] == "essential"


SBJS = "typ%3Dtypein%7C%7C%7Csrc%3D%28direct%29%7C%7C%7Cmdm%3D%28none%29%7C%7C%7Ccmp%3D%28none%29"


def test_list_tracking_name_needs_hard_evidence():
    # WooCommerce sbjs_*: Open Cookie Database says tracking; first-party, session, structured value -> soft
    cls, label = classify_cookie(_c("sbjs_first", ".shop-example.gr", SBJS), None, "www.shop-example.gr", NOW)
    assert cls == "tracking_soft" and "συνεδρίας" in label
    # same name, third-party domain -> hard
    assert classify_cookie(_c("sbjs_first", ".other.gr", SBJS), None, "www.shop-example.gr", NOW)[0] == "tracking"
    # same name, written by a tracker host -> hard
    assert classify_cookie(_c("sbjs_first", ".shop-example.gr", SBJS), "www.google-analytics.com", "www.shop-example.gr", NOW)[0] == "tracking"
    # same name, declared Targeting by the site's CMP -> hard
    assert classify_cookie(_c("sbjs_first", ".shop-example.gr", SBJS), None, "www.shop-example.gr", NOW,
                           declared="Cookies στόχευσης")[0] == "tracking"
    # Klaviyo __kla_id: identifier value persisting a year -> hard
    kla = _c("__kla_id", ".shop.gr", "eyJjaWQiOiJNbU0yWkRrNFlqZ3RNak01TXkwME5HVmlMV0ZtTXpndFpXRTRaVEJr", expires=YEAR)
    assert classify_cookie(kla, None, "www.shop.gr", NOW)[0] == "tracking"
    # same identifier but session-only -> soft
    assert classify_cookie(_c("__kla_id", ".shop.gr", "eyJjaWQiOiJNbU0yWkRrNFlqZ3RNak01TXkwME5HVmlM"), None, "www.shop.gr", NOW)[0] == "tracking_soft"


def test_curated_vendors_never_need_evidence():
    # classic GA __utm*: first-party, but on the curated list (ΑΠΔΠΧ 2020 names Google Analytics)
    assert classify_cookie(_c("__utma", ".site.gr", "1.2.3.4.5.1"), None, "www.site.gr", NOW)[0] == "tracking"
    assert classify_cookie(_c("_fbp", ".site.gr", "fb.1.1.2"), None, "www.site.gr", NOW)[0] == "tracking"


def test_entropy_rejects_structured_values():
    assert not _entropy_ok("typ%3Dtypein%7C%7C%7Csrc%3D%28direct%29%7C%7C%7Cmdm%3D%28none%29")
    assert not _entropy_ok("analytics=0;marketing=1;functional=1")
    assert _entropy_ok("fb.1.1698765432.1234567890")
    assert _entropy_ok("GA1.1.1234567890.1698765432")


def test_unknown_cookie_set_by_tracker_host_is_tracking():
    cls, label = classify_cookie(_c("zz9", ".doubleclick.net", "abc", YEAR), "googleads.g.doubleclick.net", "www.site.gr", NOW)
    assert cls == "tracking" and "doubleclick" in label


def test_unknown_long_lived_third_party_identifier_is_tracking():
    cls, label = classify_cookie(_c("8078_u", ".newsroom.bi", "a1b2c3d4e5f6g7h8i9j0k1l2", YEAR), None, "www.news-example.gr", NOW)
    assert cls == "tracking" and "τρίτου" in label


def test_first_party_httponly_session_cookie_is_essential():
    cls, label = classify_cookie(_c("TS877be74a027", "www.bank-example.gr", "x" * 40, -1, True), "www.bank-example.gr",
                                 "www.bank-example.gr", NOW)
    assert cls == "essential" and "session" in label


def test_cmp_declaration_is_the_sites_own_statement():
    from rulegate_gr.evidence import declared_class
    assert declared_class("Targeting Cookies") == "tracking" and declared_class("Cookies Επιδόσεων") == "tracking"
    assert declared_class("Strictly Necessary Cookies") == "essential" and declared_class("Απολύτως απαραίτητα") == "essential"
    assert declared_class("Functional Cookies") == "functional" and declared_class("") is None
    c = _c("OptanonXYZ", "www.site.gr", "abc", YEAR)
    assert classify_cookie(c, None, "www.site.gr", NOW, declared="Targeting Cookies")[0] == "tracking"
    assert classify_cookie(c, None, "www.site.gr", NOW, declared="Strictly Necessary Cookies")[0] == "essential"
    assert classify_cookie(_c("_ga", ".site.gr"), None, "www.site.gr", NOW, declared="Strictly Necessary")[0] == "tracking"  # a known tracker stays one


def test_script_writer_attribution():
    cls, label = classify_cookie(_c("___nrbi", ".news-example.gr", "a1b2c3d4e5f6g7h8", YEAR), "events.newsroom.bi", "www.news-example.gr", NOW)
    assert cls == "tracking" and "newsroom" in label


def test_cookie_writer_hook_runs_in_browser(local_server):
    from rulegate_gr import scan
    rep = scan(f"{local_server}/p1_cookie_before_consent/", settle_ms=300, stub_external=True, interact=False)
    (f,) = [f for f in rep.get("P1").findings if f.detail.get("name") == "_ga"]
    assert f.detail["set_by"] == "127.0.0.1"  # written by the page's own inline script
    assert rep.meta["cookie_evidence"]["written_by_script"] >= 1


def test_unknown_first_party_persistent_cookie_stays_unknown():
    cls, _ = classify_cookie(_c("ORA_FPC", ".bank-example.gr", "id=abcdef1234567890abcdef", YEAR), None, "www.bank-example.gr", NOW)
    assert cls == "unknown"


def _rep(statuses):
    r = Report(url="u", final_url="u")
    for rid, st in statuses.items():
        r.results.append(RuleResult(rule_id=rid, title=rid, legal_basis=[], severity="blocker", status=st,
                                    findings=[Finding(f"{rid}:{st}", {})]))
    return r


def test_majority_report_votes_per_rule():
    runs = [_rep({"P1": "fail", "P4": "warn"}), _rep({"P1": "warn", "P4": "warn"}), _rep({"P1": "fail", "P4": "fail"})]
    m = majority_report(runs)
    assert m.result("P1") == "fail" and m.result("P4") == "warn"
    assert m.get("P4").findings[0].message == "P4:warn"  # findings come from a run with the winning status
    assert m.meta["runs"]["n"] == 3 and set(m.meta["runs"]["unstable"]) == {"P1", "P4"}
    assert majority_report([_rep({"P1": "pass"})]).meta.get("runs") is None



def test_waf_security_cookies_are_essential_even_as_third_party_identifiers():
    # Imperva visitor id set by the CDN's own domain (the agency's CDN for a furniture e-shop): identifier, 365 days, third-party,
    # but a security cookie (ΑΠΔΠΧ 2020) -> essential, never tracking
    c = _c("visid_incap_2405546", ".atcom.gr", "Yx8sL2kQT1eR9pV3mN7bFw==", expires=YEAR)
    assert classify_cookie(c, "cookiemon.atcom.gr", "www.furniture-example.gr", NOW)[0] == "essential"
    assert classify_cookie(_c("_abck", ".site.gr", "A1B2C3D4E5F6G7H8I9J0~0~YAAQ", expires=YEAR), None, "www.site.gr", NOW)[0] == "essential"
    assert classify_cookie(_c("reese84", ".site.gr", "3:abcdefghijklmnopqrstuvwxyz0123456789", expires=YEAR), None, "www.site.gr", NOW)[0] == "essential"


def test_cloudflare_rate_limit_cookie_is_essential():
    # a cross-check site: _cfuvid written while a third-party script loaded; it is Cloudflare's rate-limiting cookie
    cls, _ = classify_cookie({"name": "_cfuvid", "domain": ".openai.com", "value": "a1B2c3D4e5F6g7H8i9J0-1793446995123-0.0.1.1-604800000",
                              "expires": -1}, "bzrcdn.openai.com", "shop-example.gr")
    assert cls == "essential"


def test_one_or_two_letter_ocd_wildcards_are_ignored():
    # the OCD "_s*" (Marfeel) wildcard turned Shopify's _shop_app_essential into analytics (cross-check 300)
    from rulegate_gr.data.cookies import classify
    assert classify("_shop_app_essential")[0] != "tracking"
    assert classify("_ga_ABC123")[0] == "tracking"        # curated list, unaffected
    assert classify("_gat_UA-1234-5")[0] == "tracking"

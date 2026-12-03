"""A11Y is a statutory obligation only for public bodies and EAA services (scope.py)."""

import pytest

from rulegate_gr import scan
from rulegate_gr.config import Config
from rulegate_gr.scope import a11y_law, classify, hint


def _c(host="example.gr", title="", text="", hrefs=(), ld=()):
    return classify(host, title, text, list(hrefs), list(ld))


@pytest.mark.parametrize("host,title,text", [
    ("www.portal.gov.gr", "Ψηφιακή Πύλη", "Ενιαία Ψηφιακή Πύλη"),
    ("www.agency.gov.gr", "e-ΕΦΚΑ", ""),
    ("www.uni-example.gr", "Οικονομικό Πανεπιστήμιο Αθηνών", "Ανακοινώσεις"),
    ("www.poly-example.gr", "Εθνικό Μετσόβιο Πολυτεχνείο", ""),
    ("www.thessaloniki.gr", "Δήμος Θεσσαλονίκης", "Ο Δήμος ανακοινώνει"),
    ("www.registry-example.gr", "Ελληνικό Κτηματολόγιο", ""),
    ("www.eett.gr", "ΕΕΤΤ", ""),                                    # independent authority, by host
    ("www.example.gr", "Εθνική Επιτροπή Τηλεπικοινωνιών και Ταχυδρομείων", ""),
    ("www.bankofgreece.gr", "Τράπεζα της Ελλάδος", ""),
])
def test_public_bodies(host, title, text):
    s = _c(host, title, text)
    assert s["public"] and "δημόσιο" in hint(s)
    # the heuristic is only a hint: undeclared -> warning; declared public (or auto) -> blocker, ν. 4727/2020
    assert a11y_law(s)[0] == "warning" and "μη δηλωμένο" in a11y_law(s)[2]
    assert a11y_law(s, "auto")[0] == "blocker"
    sev, basis, why = a11y_law(s, "public")
    assert sev == "blocker" and any("4727/2020" in b and "4591/2019" in b for b in basis)


def test_eshop_is_eaa():
    s = _c("www.shop.gr", "Shop", "Προσθήκη στο καλάθι · Δωρεάν μεταφορικά", ["/cart", "/checkout", "/products/1"])
    assert s["eaa"] == ["ecommerce"] and not s["public"]
    assert a11y_law(s)[0] == "warning" and "εμπόριο" in hint(s)        # undeclared: hint only
    sev, basis, why = a11y_law(s, "eaa")
    assert sev == "blocker" and any("4994/2022" in b for b in basis)
    sev, basis, why = a11y_law(s, "auto")
    assert sev == "blocker" and "εμπόριο" in why


def test_payment_platform_is_ecommerce_evidence():
    s = classify("www.mikromagazi.gr", "Μικρό μαγαζί", "Καλώς ήρθατε", [], [],
                 scripts=["https://www.vivawallet.com/web/checkout.js"], generator="")
    assert "ecommerce" in s["eaa"] and "vivawallet" in s["why"][0]
    s = classify("www.blog.gr", "Blog", "κείμενο", [], [], scripts=["https://cdn.site.gr/app.js"], generator="WordPress 6.5")
    assert s["eaa"] == []


def test_bank_telecom_transport():
    assert "banking" in _c("www.bank-example.gr", "Τράπεζα Παραδείγματος", "")["eaa"]
    assert "telecom" in _c("www.telekom.gr", "Telekom", "")["eaa"]
    assert "transport" in _c("www.aegeanair.com", "Aegean", "")["eaa"]
    assert "transport" in _c("www.ktel-example.gr", "ΚΤΕΛ", "εισιτήρια δρομολόγια εισιτήρια online κράτηση θέσης")["eaa"]


def test_news_site_is_out_of_scope():
    s = _c("www.news-example.gr", "News | Ειδήσεις", "Πολιτική Οικονομία Αθλητικά Κόσμος " * 50,
           ["/politics", "/economy", "/sports"])
    assert not s["public"] and s["eaa"] == []
    sev, basis, why = a11y_law(s, "auto")
    assert sev == "warning" and "καμία ρητή" in basis[0]


def test_declarations():
    s = _c("www.news-example.gr", "News", "")
    assert a11y_law(s, "always")[0] == "blocker"
    assert a11y_law(s, "public")[0] == "blocker" and any("4727/2020" in b for b in a11y_law(s, "public")[1])
    assert a11y_law(s, "eaa")[0] == "blocker" and any("4994/2022" in b for b in a11y_law(s, "eaa")[1])
    assert a11y_law(_c("www.portal.gov.gr", "Ψηφιακή Πύλη", ""), "never")[0] == "warning"
    assert a11y_law(_c("www.portal.gov.gr", "Ψηφιακή Πύλη", ""), "none")[0] == "warning"
    assert a11y_law(_c("www.portal.gov.gr", "Ψηφιακή Πύλη", ""))[0] == "warning"      # undeclared, even if it looks public


def test_scan_reports_scope_and_severity(local_server):
    # a11y fixture: no public/EAA signals -> findings stay, severity warning, gate not blocked by A11Y
    rep = scan(f"{local_server}/a11y_missing_alt/", settle_ms=300, stub_external=True, interact=False)
    a = rep.get("A11Y")
    assert a.status == "fail" and a.severity == "warning" and "μη δηλωμένο" in a.legal_basis[0]
    assert rep.meta["scope"] == {"public": False, "eaa": [], "why": []}
    assert rep.meta["a11y_law"]["declared"] is None and "δεν μοιάζει" in rep.meta["a11y_law"]["hint"]
    assert "A11Y" not in [r.rule_id for r in rep.blockers]
    # declared in scope -> blocker with the matching law
    rep = scan(f"{local_server}/a11y_missing_alt/", settle_ms=300, stub_external=True, interact=False,
               config=Config(a11y_scope="eaa"))
    assert rep.get("A11Y").severity == "blocker" and "A11Y" in [r.rule_id for r in rep.blockers]
    assert any("4994/2022" in b for b in rep.get("A11Y").legal_basis)


def test_prices_plus_shop_words_anywhere_is_ecommerce():
    # a hosting company: no cart link on the landing page, but prices in € and an "eshop" mention
    s = _c("www.hosting-example.gr", "Hosting", "Domain names από 9,90 € · Hosting · Δες το eshop μας")
    assert s["eaa"] == ["ecommerce"]
    # a news site with no prices stays out even if it links to a shop section
    s = _c("www.magazine-example.gr", "Magazine", "Ειδήσεις Πολιτισμός Πόλη " * 100, ["/shop", "/shop/books", "/shop/cart-less"])
    assert s["eaa"] == []


def test_scope_merges_over_crawled_pages():
    from rulegate_gr.scope import merge
    landing = _c("www.compare-example.gr", "Compare", "Αναζήτηση προϊόντων")
    product = _c("www.compare-example.gr", "Compare", "Προσθήκη στο καλάθι · 199,00 €", ["/cart"])
    assert landing["eaa"] == [] and merge(landing, product)["eaa"] == ["ecommerce"]
    assert merge(product, landing)["why"] == product["why"]


def test_cart_link_regex_has_word_boundaries():
    """The cart-link pattern once held backspace characters instead of \b and never matched "/cart"."""
    from pathlib import Path

    from rulegate_gr.scope import CART_HREF
    assert "\x08" not in Path(__file__).resolve().parent.parent.joinpath("rulegate_gr", "scope.py").read_text(encoding="utf-8")
    assert CART_HREF.search("/cart") and CART_HREF.search("https://shop.gr/checkout?step=1")
    assert not CART_HREF.search("/cartoons")
    shop = classify("www.shop.gr", "Αγόρασε εύκολα", "προσθηκη κινητο 299,00 €", ["/cart"], ["WebSite"])
    assert shop["eaa"] == ["ecommerce"]
    news = classify("www.news.gr", "Ειδήσεις", "η τιμη του πετρελαιου 1,80 €", ["/article/1"], [])
    assert news["eaa"] == []

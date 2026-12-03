"""Which accessibility law, if any, applies to this site (A11Y severity).

WCAG 2.1 AA is a statutory obligation only for:
  * public-sector bodies: Directive (EU) 2016/2102, ν. 4727/2020 άρθρα 36-47 (πρώην ν. 4591/2019) (ministries, municipalities,
    regions, universities, hospitals, independent authorities, ΝΠΔΔ ...), and
  * the services of the European Accessibility Act, Directive (EU) 2019/882 art. 2(2),
    ν. 4994/2022 άρθρο 3 (from 28.6.2025): electronic communications, access to audiovisual
    media, passenger transport (websites, tickets), consumer banking, e-books, e-commerce.
For every other site (news, blogs, brochure sites of small businesses) the WCAG findings are
still reported, but as a warning: there is no law to block on.

Who the site is, is NOT decided by the code: the owner declares it in rulegate.yml (a11y_scope:
public | eaa | none) and undeclared sites get a warning. The heuristics below only produce a HINT
(meta.scope) so the owner knows what to declare; `a11y_scope: auto` lets them decide, for research.

Detection is heuristic, from the landing page only: host, <title>, visible text, links,
schema.org types. rulegate.yml `a11y_scope: always|never` overrides it.
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

from playwright.sync_api import Error as PWError

SIGNALS_JS = r"""
() => {
  const hrefs = Array.from(document.querySelectorAll('a[href]')).slice(0, 800).map(a => (a.getAttribute('href') || '').toLowerCase());
  const text = (document.body ? document.body.innerText : '').slice(0, 20000);
  const ld = Array.from(document.querySelectorAll('script[type="application/ld+json"]')).map(s => s.textContent || '').join(' ').slice(0, 20000);
  const types = (ld.match(/"@type"\s*:\s*"([A-Za-z]+)"/g) || []).map(m => m.replace(/.*"([A-Za-z]+)"$/, '$1'));
  const scripts = Array.from(document.scripts).map(s => s.src || '').filter(Boolean).slice(0, 300);
  const gen = (document.querySelector('meta[name="generator"]') || {}).content || '';
  return { title: document.title || '', text, hrefs, ld_types: Array.from(new Set(types)), scripts, generator: gen };
}
"""


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "")
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).lower()


PUBLIC_HOST = re.compile(r"(^|\.)(gov|gr\.gov)\.gr$|(^|\.)(ypes|minedu|mindigital|moh|minfin|et|efka|aade|dypa|oaed|ktimatologio|"
                         r"gsis|ermis|eody|elstat|hcg|hellenicparliament|primeminister|presidency|epsa|ekdd|asep|"
                         # independent authorities (άρθρο 37 ν. 4727/2020 (πρώην άρθρο 2 ν. 4591/2019): φορείς του δημόσιου τομέα)
                         r"eett|dpa|synigoros|adae|rae|raaey|esr|epant|eap|ekt|bankofgreece|hcmc)\.gr$")
PUBLIC_TEXT = re.compile(r"υπουργει|γενικη γραμματεια|ελληνικη δημοκρατια|ανεξαρτητη αρχη|ανεξαρτητη διοικητικη|δημοσιος τομεας|"
                         r"\bδημος\b|\bδημου\b|δημοτικ[οη]|περιφερει[αο]|πανεπιστημι|πολυτεχνει|\bαει\b|\bτει\b|ερευνητικο κεντρο|"
                         r"νοσοκομει|υγειονομικη περιφερεια|ν\.?π\.?δ\.?δ|\bεφκα\b|\bααδε\b|\bδυπα\b|οαεδ|κτηματολογι|εκπα|"
                         r"αποκεντρωμενη διοικηση|εθνικη επιτροπη|ρυθμιστικη αρχη|επιτροπη ανταγωνισμου|συνηγορος του πολιτη|"
                         r"βουλη των ελληνων|τραπεζα της ελλαδος|ελληνικο ανοικτο πανεπιστημιο|"
                         r"ministry of|municipality|university|republic of greece|hellenic republic|bank of greece|hellenic parliament")
ECOM_HREF = re.compile(r"/cart|/checkout|/basket|/kalathi|/add-to-cart|/order|/eshop|/e-shop|/shop\b|/product[s]?/")
# payment / checkout vendors loaded on the page: the strongest e-commerce signal there is
PAYMENT_HOST = re.compile(r"vivawallet|vivapayments|everypay|stripe\.com|paypal(objects)?\.com|klarna|alphaecommerce|"
                          r"paycenter\.piraeusbank|eurobankecommerce|nbg\.gr/ecommerce|cardlink|skroutzpay|revolut|"
                          r"shopify|woocommerce|magento|prestashop|opencart|bigcommerce", re.I)
ECOM_TEXT = re.compile(r"προσθηκη στο καλαθι|στο καλαθι|καλαθι αγορων|ολοκληρωση αγορας|ολοκληρωση παραγγελιας|add to cart|"
                       r"checkout|e-shop|eshop|ηλεκτρονικο καταστημα|δωρεαν μεταφορικα|δωρεαν αποστολη|αγορασε|αγοραστε")
CART_HREF = re.compile(r"/cart\b|/checkout\b|/basket\b|/kalathi\b|/add-to-cart|cart=|/warenkorb")
STRONG_ECOM_TEXT = re.compile(r"προσθηκη στο καλαθι|ολοκληρωση αγορας|ολοκληρωση παραγγελιας|add to cart|\bcheckout\b|"
                              r"δωρεαν μεταφορικα|δωρεαν αποστολη|το καλαθι (μου|σου|σας)")
BANK_TITLE = re.compile(r"\bτραπεζ|\bbank\b")
BANK_SERVICE = re.compile(r"e-banking|web banking|ebanking|internet banking|mobile banking|ανοιγμα λογαριασμου|"
                          r"καταθετικ|στεγαστικ[οα] δανει|καταναλωτικ[οα] δανει|πιστωτικ[ηε]ς? καρτ|χρεωστικ[ηε]ς? καρτ|iban")
TRANSPORT_ACTION = re.compile(r"κρατηση|book|αγορα εισιτηρι|εισιτηρια online|online ticket")
ORDER_TEXT = re.compile(r"παραγγει|παραγγελ|order (now|online)|παραδοση (σε|στο|εντος)|\bdelivery\b|take ?away|κανε την παραγγελια")
BANK_TEXT = re.compile(r"\bτραπεζ|e-banking|web banking|ebanking|internet banking|\bbank\b|καταθεσ|δανει[αο]|πιστωτικ[ηε]ς? καρτ|"
                       r"χρεωστικ[ηε]ς? καρτ|επενδυτικ|ασφαλιστικ[αε]ς? υπηρεσ|iban")
TELECOM_HOST = re.compile(r"(^|\.)(cosmote|vodafone|nova|wind|cyta|forthnet|otenet|telekom)\.gr$")
TELECOM_TEXT = re.compile(r"κινητη τηλεφωνια|σταθερη τηλεφωνια|συνδρομ[ηι] ?(κινητ|internet|σταθερ)|προγραμματα κινητης|"
                          r"\bfiber\b|οπτικη ινα|mobile plans|\b5g\b|καρτοκινητ")
TRANSPORT_TEXT = re.compile(r"εισιτηρι|δρομολογι|πτησ(η|εις)|ακτοπλο|αεροπορικ|λεωφορει|τρενο|τραιν|\bktel\b|\bferry\b|\bflights?\b|"
                            r"\btickets?\b|κρατηση θεσ|boarding")
TRANSPORT_HOST = re.compile(r"(^|\.)(aegeanair|olympicair|skyexpress|ferryhopper|hellenictrain|trainose|ktel\w*|oasa|stasy|athensairport|"
                            r"ametro|thessalonikimetro|bluestarferries|anek|minoan|seajets)\.(gr|com)$")
EBOOK_TEXT = re.compile(r"\be-?books?\b|ηλεκτρονικ[αο] βιβλι|audiobook|ακουστικ[αο] βιβλι")
AV_HOST = re.compile(r"(^|\.)(ert|ertflix|cosmotetv|novasports|ant1|alphatv|star|skai|megatv|open)\.gr$")
AV_TEXT = re.compile(r"\bstreaming\b|on demand|ζωντανη μεταδοση|live tv|επεισοδι|σειρες και ταινιες")

EAA_LABELS = {
    "ecommerce": "υπηρεσίες ηλεκτρονικού εμπορίου",
    "banking": "τραπεζικές υπηρεσίες για καταναλωτές",
    "telecom": "υπηρεσίες ηλεκτρονικών επικοινωνιών",
    "transport": "υπηρεσίες επιβατικών μεταφορών (ιστότοπος, εισιτήρια)",
    "ebook": "ηλεκτρονικά βιβλία",
    "audiovisual": "πρόσβαση σε υπηρεσίες οπτικοακουστικών μέσων",
}


def collect(page, final_url: str) -> dict:
    """Gather landing-page signals and classify. -> see classify()."""
    host = (urlparse(final_url).hostname or "").lower()
    try:
        sig = page.evaluate(SIGNALS_JS) or {}
    except PWError:
        sig = {"title": "", "text": "", "hrefs": [], "ld_types": []}
    return classify(host, sig.get("title", ""), sig.get("text", ""), sig.get("hrefs", []), sig.get("ld_types", []),
                    sig.get("scripts", []), sig.get("generator", ""))


def classify(host: str, title: str, text: str, hrefs: list[str], ld_types: list[str],
             scripts: list[str] = (), generator: str = "") -> dict:
    """-> {"public": bool, "eaa": [category...], "why": [reason...]}

    Deliberately conservative: a news site whose headlines mention ministries, loans or tickets is
    neither a public body nor a bank. Public bodies are recognised from the host or the <title>;
    EAA services from things only a seller / bank / carrier has on its own page."""
    t_title, t_text = _norm(title), _norm(text)
    head = t_text[:3000]  # header / hero area: strongest signals
    why: list[str] = []
    public = False
    if PUBLIC_HOST.search(host):
        public, why = True, why + [f"δημόσιος φορέας (host {host})"]
    elif PUBLIC_TEXT.search(t_title):
        m = PUBLIC_TEXT.search(t_title)
        public, why = True, why + [f"δημόσιος φορέας («{m.group(0).strip()}» στον τίτλο)"]

    eaa: list[str] = []
    n_cart_href = sum(1 for h in hrefs if CART_HREF.search(h))
    pay = next((s for s in list(scripts) + [generator] if PAYMENT_HOST.search(s or "")), None)
    schema = any(t in ("Product", "Offer", "AggregateOffer") for t in ld_types)
    strong = bool(STRONG_ECOM_TEXT.search(head))
    priced = "€" in t_text or bool(re.search(r"\bτιμ(η|ες)\b", t_text))
    # sells on the landing page (a supermarket: cart + prices) or takes orders online (a food-delivery site)
    sells = priced and (ECOM_TEXT.search(t_text) or "καλαθι" in t_text or ORDER_TEXT.search(head) or n_cart_href >= 1)
    if pay or schema or n_cart_href >= 2 or strong or sells:
        eaa.append("ecommerce")
        why.append("ηλεκτρονικό εμπόριο (" + (
            "πλατφόρμα/πληρωμές: " + (urlparse(pay).hostname or pay)[:60] if pay else
            "schema.org Product/Offer" if schema else
            "καλάθι/checkout" if (n_cart_href >= 2 or strong) else "παραγγελίες/τιμές") + ")")
    if "bank" in host or BANK_TITLE.search(t_title) or len(set(BANK_SERVICE.findall(head))) >= 2:
        eaa.append("banking")
        why.append("τραπεζικές υπηρεσίες")
    if TELECOM_HOST.search(host) or TELECOM_TEXT.search(t_title) or len(set(TELECOM_TEXT.findall(head))) >= 2:
        eaa.append("telecom")
        why.append("ηλεκτρονικές επικοινωνίες")
    if TRANSPORT_HOST.search(host) or (len(TRANSPORT_TEXT.findall(head)) >= 3 and TRANSPORT_ACTION.search(head)):
        eaa.append("transport")
        why.append("επιβατικές μεταφορές")
    if EBOOK_TEXT.search(t_title) or len(EBOOK_TEXT.findall(head)) >= 2:
        eaa.append("ebook")
        why.append("ηλεκτρονικά βιβλία")
    if AV_HOST.search(host) or (AV_TEXT.search(t_title) and AV_TEXT.search(head)):
        eaa.append("audiovisual")
        why.append("οπτικοακουστικά μέσα")
    return {"public": public, "eaa": eaa, "why": why}


PUBLIC_BASIS = ["Οδηγία (ΕΕ) 2016/2102, ν. 4727/2020 άρθρα 36-47 (πρώην ν. 4591/2019 άρθρα 2, 4) (ιστότοποι φορέων του δημόσιου τομέα)",
                "EN 301 549 v3.2.1 §9 (WCAG 2.1 A/AA)"]
EAA_BASIS = ["Οδηγία (ΕΕ) 2019/882 (EAA) άρθρο 2 παρ. 2, Παράρτημα I",
             "ν. 4994/2022 άρθρα 3, 5, Παράρτημα Ι, εφαρμογή από 28.6.2025 (άρθρο 46)",
             "EN 301 549 v3.2.1 §9 (WCAG 2.1 A/AA)"]
DECLARATIONS = ("public", "eaa", "always", "none", "never", "auto")


def hint(scope: dict) -> str:
    """What the landing-page heuristics suggest: information for the report, never a verdict."""
    if scope.get("public"):
        return "μοιάζει με δημόσιο φορέα: " + "; ".join(scope.get("why", []))
    if scope.get("eaa"):
        return "μοιάζει με υπηρεσία της EAA (" + ", ".join(EAA_LABELS[c] for c in scope["eaa"]) + "): " + "; ".join(scope.get("why", []))
    return "δεν μοιάζει με δημόσιο φορέα ούτε με υπηρεσία της EAA"


_DECL = {"public": "δημόσιος φορέας", "always": "δημόσιος φορέας και EAA", "eaa": "υπηρεσία της EAA (π.χ. e-shop)",
         "none": "κανένας από τους δύο", "never": "κανένας από τους δύο"}


def a11y_law(scope: dict, declared: str | None = None) -> tuple[str, list[str], str]:
    """-> (severity, legal_basis, explanation) for the A11Y rule on this site.

    The WCAG finding itself is a measured fact. Whether a LAW makes it an obligation depends on who runs the
    site, and that is not for the code to guess: the owner declares it in rulegate.yml (`a11y_scope`):
      public  -> blocker, ν. 4727/2020 (public-sector body)
      eaa     -> blocker, ν. 4994/2022 (e-commerce, banking, telecoms, transport, e-books, audiovisual)
      always  -> blocker, both laws cited (legacy alias)
      none / never -> warning: declared outside both laws
      auto    -> the landing-page heuristics decide (research use only; a gate should not rely on it)
    Undeclared -> warning, with the heuristic hint attached so the owner knows what to declare."""
    if declared in ("public", "always"):
        basis = PUBLIC_BASIS if declared == "public" else [PUBLIC_BASIS[0], EAA_BASIS[0], EAA_BASIS[1], EAA_BASIS[2]]
        return "blocker", basis, f"πεδίο εφαρμογής δηλωμένο από τον ιστότοπο: {_DECL[declared]}"
    if declared == "eaa":
        return "blocker", EAA_BASIS, "πεδίο εφαρμογής δηλωμένο από τον ιστότοπο: " + _DECL["eaa"]
    if declared in ("none", "never"):
        return "warning", [f"καμία ρητή υποχρέωση WCAG (δηλωμένο: {_DECL[declared]})",
                           "EN 301 549 v3.2.1 §9 (WCAG 2.1 A/AA) ως καλή πρακτική"], "εκτός πεδίου εφαρμογής κατά δήλωση"
    if declared == "auto":
        if scope.get("public"):
            return "blocker", PUBLIC_BASIS, "δημόσιος φορέας (ευρετική ένδειξη, a11y_scope: auto): " + "; ".join(scope.get("why", []))
        if scope.get("eaa"):
            cats = ", ".join(EAA_LABELS[c] for c in scope["eaa"])
            return "blocker", [f"Οδηγία (ΕΕ) 2019/882 (EAA) άρθρο 2 παρ. 2, Παράρτημα I ({cats})", EAA_BASIS[1], EAA_BASIS[2]], \
                "υπηρεσία της EAA (ευρετική ένδειξη, a11y_scope: auto): " + "; ".join(scope.get("why", []))
        return "warning", ["καμία ρητή νομική υποχρέωση WCAG για αυτή την κατηγορία ιστότοπου (εκτός EAA και δημόσιου τομέα)",
                           "EN 301 549 v3.2.1 §9 (WCAG 2.1 A/AA) ως καλή πρακτική· ν. 4443/2016 (ίση μεταχείριση) κατά περίπτωση"], \
            "δεν εντοπίστηκε δημόσιος φορέας ούτε υπηρεσία της EAA (ευρετική ένδειξη)"
    return "warning", ["πεδίο εφαρμογής μη δηλωμένο: η υποχρέωση WCAG ισχύει για δημόσιους φορείς (ν. 4727/2020 άρθρα 36-47) και "
                       "υπηρεσίες της EAA (ν. 4994/2022)· δήλωσέ το στο «Ποιος έχει το site;» της εφαρμογής ή --scope (public | eaa | none)",
                       "EN 301 549 v3.2.1 §9 (WCAG 2.1 A/AA)"], "μη δηλωμένο πεδίο εφαρμογής· ένδειξη: " + hint(scope)


def merge(a: dict, b: dict) -> dict:
    """Scope of a site = evidence from every crawled page (a price-comparison site shows prices and a cart only past the landing page)."""
    return {"public": bool(a.get("public") or b.get("public")),
            "eaa": list(dict.fromkeys(list(a.get("eaa", [])) + list(b.get("eaa", [])))),
            "why": list(dict.fromkeys(list(a.get("why", [])) + list(b.get("why", []))))}

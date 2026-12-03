"""Build rulegate_gr/data/laws.json: the verbatim Greek text of every provision the rules cite.

    python scripts/build_laws.py [CACHE_DIR]

EU acts come from EUR-Lex (official Greek HTML) and Greek statutes from taxheaven.gr (law database, not the ΦΕΚ);
both are cut out of the downloaded page by code, so the text is the source's, not a re-typing. The Hellenic DPA
Recommendations 1/2020 are an image-only PDF on dpa.gr: the few points used are transcribed from it, with point and
page, and marked as such. Run again to refresh; the output records the source URL and the retrieval date.
"""
from __future__ import annotations

import html
import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "rulegate_gr" / "data" / "laws.json"
EURLEX = "https://eur-lex.europa.eu/legal-content/EL/TXT/HTML/?uri=CELEX:{}"
EURLEX_LINK = "https://eur-lex.europa.eu/legal-content/EL/TXT/?uri=CELEX:{}"
TAX = "https://www.taxheaven.gr/law/{}/arthro/{}"
DPA_PDF = "https://www.dpa.gr/sites/default/files/2020-12/Sistaseis_1_2020.pdf"


def fetch(url: str, cache: Path) -> str:
    f = cache / (re.sub(r"[^\w]+", "_", url)[-120:] + ".html")
    if not f.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (rulegate-gr build_laws)"})
        f.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return f.read_text(encoding="utf-8", errors="replace")


def to_lines(page: str) -> list[str]:
    s = re.sub(r"(?is)<(script|style).*?</\1>", "", page)
    s = re.sub(r"(?i)<(br|/p|/div|/tr|/h\d|/li|/table)[^>]*>", "\n", s)
    s = re.sub(r"(?i)</td>", " ", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\xa0", " ")
    return [ln for ln in (re.sub(r"\s+", " ", x).strip() for x in s.split("\n")) if ln and not ln.startswith("▼")]


def article(lines: list[str], n: str, start: int = 0) -> list[str]:
    """Lines of «Άρθρο n» (after its title line) up to the next article or annex."""
    i = lines.index(f"Άρθρο {n}", start)
    out = []
    for ln in lines[i + 2:]:
        if re.fullmatch(r"Άρθρο \d+", ln) or ln.startswith(("ΚΕΦΑΛΑΙΟ", "ΠΑΡΑΡΤΗΜΑ", "ΤΜΗΜΑ")):
            break
        out.append(ln)
    return out


def paragraph(art: list[str], p: int) -> list[str]:
    """Numbered paragraph p with its unnumbered subparagraphs and points, as list of lines (points joined)."""
    i = next(k for k, ln in enumerate(art) if ln.startswith(f"{p}. "))
    out = [art[i]]
    for ln in art[i + 1:]:
        if re.match(rf"{p + 1}\. ", ln):
            break
        out.append(ln)
    return join_points(out)


def join_points(ls: list[str]) -> list[str]:
    """EUR-Lex puts a point label («α)», «vi)») on its own line: glue it to the text that follows."""
    out: list[str] = []
    for ln in ls:
        if out and re.fullmatch(r"(\(?[α-ωa-z]{1,4}\)|[ivx]+\))", out[-1]):
            out[-1] = f"{out[-1]} {ln}"
        else:
            out.append(ln)
    return out


def point(art: list[str], label: str) -> str:
    """«11) …» or «4)» + next line, inside a definitions article."""
    for k, ln in enumerate(art):
        if ln.startswith(f"{label} "):
            return ln
        if ln == label:
            return f"{label} {art[k + 1]}"
    raise KeyError(label)


def tax_par(lines: list[str], p: int) -> str:
    i = lines.index(f"§ {p}")
    return lines[i + 1]


def build(cache: Path) -> dict:
    cache.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    L: dict[str, dict] = {}

    def add(key, cite, title, text, url, source, note=""):
        L[key] = {"cite": cite, "title": title, "text": text if isinstance(text, list) else [text], "url": url,
                  "source": source, "retrieved": today, **({"note": note} if note else {})}

    # --- ePrivacy (consolidated, as amended by 2009/136/ΕΚ)
    c = "02002L0058-20091219"
    ep = to_lines(fetch(EURLEX.format(c), cache))
    add("eprivacy_5_3", "Οδηγία 2002/58/ΕΚ, άρθρο 5 παρ. 3", "Απόρρητο των επικοινωνιών",
        paragraph(article(ep, "5"), 3), EURLEX_LINK.format(c), "EUR-Lex, ενοποιημένο κείμενο (EL)")

    # --- GDPR
    c = "32016R0679"
    g = to_lines(fetch(EURLEX.format(c), cache))
    add("gdpr_4_11", "Κανονισμός (ΕΕ) 2016/679 (GDPR), άρθρο 4 σημείο 11", "Ορισμός της συγκατάθεσης",
        point(article(g, "4"), "11)"), EURLEX_LINK.format(c), "EUR-Lex (EL)")
    p61 = paragraph(article(g, "6"), 1)
    add("gdpr_6_1_a", "GDPR, άρθρο 6 παρ. 1 στοιχείο α)", "Νομιμότητα της επεξεργασίας",
        [p61[0], next(x for x in p61 if x.startswith("α) "))], EURLEX_LINK.format(c), "EUR-Lex (EL)")
    add("gdpr_7_3", "GDPR, άρθρο 7 παρ. 3", "Προϋποθέσεις για συγκατάθεση",
        paragraph(article(g, "7"), 3), EURLEX_LINK.format(c), "EUR-Lex (EL)")
    add("gdpr_25_2", "GDPR, άρθρο 25 παρ. 2", "Προστασία των δεδομένων εξ ορισμού",
        paragraph(article(g, "25"), 2), EURLEX_LINK.format(c), "EUR-Lex (EL)")

    # --- AI Act
    c = "32024R1689"
    a = to_lines(fetch(EURLEX.format(c), cache))
    a50 = article(a, "50")
    for p, title in ((1, "Ενημέρωση ότι ο χρήστης αλληλεπιδρά με σύστημα ΤΝ"), (2, "Μηχαναγνώσιμη σήμανση περιεχομένου ΤΝ"),
                     (4, "Γνωστοποίηση προϊόντος βαθυπαραποίησης"), (5, "Πότε και πώς δίνεται η ενημέρωση")):
        add(f"ai_50_{p}", f"Κανονισμός (ΕΕ) 2024/1689 (AI Act), άρθρο 50 παρ. {p}", title, paragraph(a50, p),
            EURLEX_LINK.format(c), "EUR-Lex (EL)")
    a3 = article(a, "3")
    add("ai_3_4", "AI Act, άρθρο 3 σημείο 4", "Ορισμός του φορέα εφαρμογής", point(a3, "4)"), EURLEX_LINK.format(c), "EUR-Lex (EL)")
    k = a.index("(132)")
    add("ai_rec_132", "AI Act, αιτιολογική σκέψη 132", "Γιατί υπάρχουν υποχρεώσεις διαφάνειας", a[k + 1],
        EURLEX_LINK.format(c), "EUR-Lex (EL)")

    # --- European Accessibility Act
    c = "32019L0882"
    e = to_lines(fetch(EURLEX.format(c), cache))
    e4 = article(e, "4")
    p3 = paragraph(e4, 3)
    add("eaa_4_3", "Οδηγία (ΕΕ) 2019/882 (EAA), άρθρο 4 παρ. 3", "Απαιτήσεις προσβασιμότητας για τις υπηρεσίες", p3,
        EURLEX_LINK.format(c), "EUR-Lex (EL)")
    ann = e.index("ΠΑΡΑΡΤΗΜΑ I")
    s3 = e.index("Τμήμα III", ann)
    sec = join_points(e[s3:e.index("Τμήμα IV", s3)])
    intro = sec[2]
    beta = next(x for x in sec if x.startswith("β) "))
    vi = next(x for x in sec[sec.index(beta):] if x.startswith("vi) "))
    gamma = next(x for x in sec if x.startswith("γ) "))
    add("eaa_annex1_3_b_vi", "EAA, Παράρτημα I, Τμήμα III, στοιχείο β) περίπτωση vi)",
        "Εναλλακτική παρουσίαση για ό,τι δεν είναι κείμενο", [intro, beta, vi], EURLEX_LINK.format(c), "EUR-Lex (EL)")
    add("eaa_annex1_3_c", "EAA, Παράρτημα I, Τμήμα III, στοιχείο γ)", "Προσβασιμότητα των διαδικτυακών τόπων",
        [intro, gamma], EURLEX_LINK.format(c), "EUR-Lex (EL)")

    # --- Web Accessibility Directive
    c = "32016L2102"
    w = to_lines(fetch(EURLEX.format(c), cache))
    add("wad_4", "Οδηγία (ΕΕ) 2016/2102, άρθρο 4", "Προσβασιμότητα ιστότοπων του δημόσιου τομέα", article(w, "4"),
        EURLEX_LINK.format(c), "EUR-Lex (EL)")

    # --- Greek statutes (taxheaven.gr law database)
    t = to_lines(fetch(TAX.format("4070/2012", 170), cache))
    i = next(k for k, ln in enumerate(t) if ln.startswith("«5. Η αποθήκευση"))
    j = next(k for k in range(i, len(t)) if t[k].endswith("συγκατάθεσης.»"))
    add("n3471_4_5", "ν. 3471/2006, άρθρο 4 παρ. 5", "Αποθήκευση πληροφοριών στον τερματικό εξοπλισμό (cookies)",
        " ".join(t[i:j + 1]).strip("«»"), TAX.format("4070/2012", 170), "taxheaven.gr (βάση νομοθεσίας, όχι ΦΕΚ)",
        "Όπως αντικαταστάθηκε με το άρθρο 170 παρ. 1 του ν. 4070/2012.")
    t = to_lines(fetch(TAX.format("4994/2022", 5), cache))
    add("n4994_5_2", "ν. 4994/2022, άρθρο 5 παρ. 2", "Απαιτήσεις προσβασιμότητας (ενσωμάτωση της EAA)",
        tax_par(t, 2), TAX.format("4994/2022", 5), "taxheaven.gr (βάση νομοθεσίας, όχι ΦΕΚ)")
    t = to_lines(fetch(TAX.format("4727/2020", 39), cache))
    add("n4727_39_1", "ν. 4727/2020, άρθρο 39 παρ. 1", "Προσβασιμότητα ιστότοπων του δημόσιου τομέα",
        tax_par(t, 1), TAX.format("4727/2020", 39), "taxheaven.gr (βάση νομοθεσίας, όχι ΦΕΚ)")

    # --- Hellenic DPA Recommendations 1/2020 (image-only PDF: transcribed points, with page)
    dpa = "ΑΠΔΠΧ, Συστάσεις 1/2020 (Γ/ΕΞ/1525/25-02-2020)"
    src = "dpa.gr, επίσημο PDF (μεταγραφή σημείων από το PDF, που είναι εικόνα)"
    add("dpa_A1", f"{dpa}, σημείο Α.1 (σελ. 2)", "Υποχρέωση λήψης συγκατάθεσης",
        "Για την τοποθέτηση ενός ιχνηλάτη σε τερματική συσκευή απαιτείται κατ’ αρχήν η συγκατάθεση του χρήστη, "
        "ανεξάρτητα αν μέσω αυτού πραγματοποιείται τελικά επεξεργασία προσωπικών δεδομένων.", DPA_PDF, src)
    add("dpa_A2", f"{dpa}, σημείο Α.2 (σελ. 2)", "Ποιοι ιχνηλάτες εξαιρούνται",
        "Οι ιχνηλάτες που εξαιρούνται από την υποχρέωση λήψης συγκατάθεσης είναι εκείνοι που θεωρούνται τεχνικά "
        "απαραίτητοι για την πραγματοποίηση της σύνδεσης στην ιστοσελίδα ή για την παροχή της υπηρεσίας διαδικτύου την "
        "οποία έχει ζητήσει ο ίδιος ο χρήστης.", DPA_PDF, src)
    add("dpa_A3", f"{dpa}, σημείο Α.3 (σελ. 3)", "Ιχνηλάτες διαφήμισης μόνο με συγκατάθεση",
        "Οι ιχνηλάτες που εγκαθίστανται με σκοπό τη διαδικτυακή διαφήμιση (online advertizing) δεν εμπίπτουν στην "
        "εξαίρεση, επομένως επιτρέπονται μόνο εφόσον έχει ληφθεί προηγουμένως η συγκατάθεση του χρήστη κατόπιν "
        "κατάλληλης ενημέρωσης.", DPA_PDF, src)
    add("dpa_A4", f"{dpa}, σημείο Α.4 (σελ. 3)", "Analytics τρίτων μόνο με συγκατάθεση",
        "Η χρήση ιχνηλατών τρίτων, όπως η υπηρεσία Google Analytics με σκοπό την στατιστική ανάλυση (web analytics), "
        "μπορεί να γίνει μόνο κατόπιν συγκατάθεσης του χρήστη της ιστοσελίδας.", DPA_PDF, src)
    add("dpa_C3", f"{dpa}, σημείο Γ.3 (σελ. 5)", "Χωρίς επιλογή, κανένας μη απαραίτητος ιχνηλάτης",
        "Ελλείψει οποιασδήποτε εκδήλωσης επιλογής (ούτε αποδοχής ούτε απόρριψης), δεν πρέπει να γίνεται χρήση "
        "κανενός μη απαραίτητου ιχνηλάτη.", DPA_PDF, src)
    add("dpa_C4", f"{dpa}, σημείο Γ.4 (σελ. 5)", "Αποδοχή και απόρριψη με τον ίδιο κόπο",
        "Θα πρέπει ο χρήστης να μπορεί, με τον ίδιο αριθμό ενεργειών («κλικ») και από το ίδιο επίπεδο, είτε να "
        "αποδέχεται τη χρήση των ιχνηλατών (εκείνων για τους οποίους απαιτείται συγκατάθεση) είτε να την απορρίπτει, "
        "είτε όλους είτε κάθε κατηγορία ξεχωριστά.", DPA_PDF, src)
    add("dpa_C5", f"{dpa}, σημείο Γ.5 (σελ. 5)", "Ανάκληση με την ίδια ευκολία",
        "Ο χρήστης πρέπει να έχει τη δυνατότητα να ανακαλέσει τη συγκατάθεσή του με τον ίδιο τρόπο και με την ίδια "
        "ευκολία με τον οποίο τη δήλωσε.", DPA_PDF, src)
    return L


if __name__ == "__main__":
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "law_sources"
    laws = build(cache)
    OUT.write_text(json.dumps(laws, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(laws), "provisions ->", OUT.relative_to(ROOT))

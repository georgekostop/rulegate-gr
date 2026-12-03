"""Generate A11Y (Day 8) and crawl (Day 10) fixture sites.
Run: python tests/make_fixtures_a11y.py

Each fixture's correct verdict is known in advance (ground truth); the
expected values live in tests/test_a11y.py and tests/test_crawl.py.
No fixture has a cookie banner or tracking, so P1–P2 pass and P4 is skipped:
A11Y is the only rule under test.
"""

from pathlib import Path

ROOT = Path(__file__).parent / "fixtures"

PIXEL = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"


def page(title: str, body: str, html_attrs: str = 'lang="el"', head: str = "") -> str:
    return (f'<!doctype html><html {html_attrs}><head><meta charset="utf-8">'
            f'<title>{title}</title>{head}</head><body>{body}</body></html>')


def write(name: str, html: str, file: str = "index.html") -> None:
    d = ROOT / name
    d.mkdir(parents=True, exist_ok=True)
    (d / file).write_text(html, encoding="utf-8")


def a11y() -> None:
    write("a11y_clean", page("A11Y PASS: καθαρή σελίδα",
          f'<main><h1>Καθαρή σελίδα</h1><p>Κείμενο με καλή αντίθεση.</p>'
          f'<img src="{PIXEL}" alt="Λογότυπο"><p><a href="index.html">Αρχική</a></p>'
          f'<form><label for="q">Αναζήτηση</label> <input id="q" type="text">'
          f'<button type="submit">Αναζήτηση</button></form></main>'))

    write("a11y_missing_alt", page("A11Y FAIL: εικόνα χωρίς alt",
          f'<main><h1>Εικόνα χωρίς alt</h1><img src="{PIXEL}"><img src="{PIXEL}"></main>'))

    write("a11y_low_contrast", page("A11Y FAIL: χαμηλή αντίθεση",
          '<main><h1>Χαμηλή αντίθεση</h1>'
          '<p style="color:#aaa;background:#fff">Αυτό το κείμενο είναι δυσανάγνωστο.</p></main>'))

    write("a11y_unlabeled_form", page("A11Y FAIL: φόρμα χωρίς ετικέτες",
          '<main><h1>Φόρμα</h1><form><input type="text"><button></button></form></main>'))

    # html-xml-lang-mismatch: WCAG 3.1.1, impact moderate -> WARN, not blocker
    write("a11y_lang_mismatch", page("A11Y WARN: lang/xml:lang ασυμφωνία",
          '<main><h1>Γλώσσα</h1><p>Το lang λέει ελληνικά, το xml:lang αγγλικά.</p></main>',
          html_attrs='lang="el" xml:lang="en"'))

    # no <h1>, no landmarks, no skip link: all axe best-practice rules, none is WCAG A/AA
    write("a11y_best_practice_only", page("A11Y PASS: μόνο best-practice ευρήματα",
          '<div><p>Σελίδα χωρίς επικεφαλίδα και χωρίς landmarks, αλλά χωρίς παραβίαση WCAG.</p>'
          '<p><a href="index.html">Σύνδεσμος</a></p></div>'))

    # violation only inside a same-origin iframe
    write("a11y_iframe_violation", page("A11Y FAIL: παραβίαση μέσα σε iframe",
          '<main><h1>Σελίδα με iframe</h1>'
          '<iframe src="frame.html" title="Ενσωματωμένο περιεχόμενο" style="width:400px;height:120px"></iframe></main>'))
    write("a11y_iframe_violation", page("Frame", f'<p>Μέσα στο frame:</p><img src="{PIXEL}">'), "frame.html")


    # Regression (a film-archive site): the <body> itself is the scroll container and holds nothing focusable.
    # The scan scrolls while looking for a late banner; axe must run with the page back at the top.
    write("a11y_scrollable_body", page("A11Y: κυλιόμενο body χωρίς εστιάσιμο περιεχόμενο",
          '<main><h1>Κυλιόμενο body</h1><p style="height:1400px">Μόνο κείμενο, τίποτα εστιάσιμο.</p></main>',
          head='<style>html,body{margin:0;height:100%;overflow:auto}</style>'))


def crawl() -> None:
    """5-page site: the only violation is on page3, reachable index -> page1 -> page3."""
    def p(title, body, links):
        nav = "".join(f'<li><a href="{h}">{t}</a></li>' for h, t in links)
        return page(title, f'<main><h1>{title}</h1>{body}<nav><ul>{nav}</ul></nav></main>')

    write("crawl_site", p("Crawl: αρχική", "<p>Καθαρή.</p>", [
        ("page1.html", "Σελίδα 1"), ("page2.html", "Σελίδα 2"),
        ("page1.html#top", "Σελίδα 1 (fragment, ίδια σελίδα)"),
        ("doc.pdf", "Έγγραφο PDF (παραλείπεται)"),
        ("mailto:info@example.gr", "Email (παραλείπεται)"),
        ("http://localhost:1/external.html", "Εξωτερικός σύνδεσμος (άλλος host)"),
    ]))
    write("crawl_site", p("Crawl: σελίδα 1", "<p>Καθαρή.</p>", [
        ("index.html", "Αρχική"), ("page3.html", "Σελίδα 3")]), "page1.html")
    write("crawl_site", p("Crawl: σελίδα 2", "<p>Καθαρή, χωρίς συνδέσμους.</p>", []), "page2.html")
    write("crawl_site", p("Crawl: σελίδα 3", f'<p>Εδώ η παραβίαση:</p><img src="{PIXEL}">', [
        ("page4.html", "Σελίδα 4")]), "page3.html")
    write("crawl_site", p("Crawl: σελίδα 4", "<p>Καθαρή.</p>", []), "page4.html")


if __name__ == "__main__":
    a11y()
    crawl()
    print("fixtures written:", sorted(p.name for p in ROOT.iterdir()
                                      if p.name.startswith(("a11y_", "crawl_"))))

"""Generate fixtures for v0.2 features: functional cookies, robots crawl.
Run: poetry run python tests/make_fixtures_prod.py
"""

from pathlib import Path

ROOT = Path(__file__).parent / "fixtures"

HEAD = ('<!doctype html><html lang="el"><head><meta charset="utf-8"><title>{t}</title>'
        '<style>#cb{{position:fixed;bottom:0;left:0;right:0;padding:16px;background:#eee}}'
        '#cb button{{padding:8px 16px;margin-right:8px}}</style></head><body><main><h1>{t}</h1>{body}</main>')
TAIL = "</body></html>"
BANNER = ('<div id="cb"><p>Χρησιμοποιούμε cookies για στατιστικά και διαφήμιση.{extra}</p>'
          '<button id="accept">Αποδοχή όλων</button><button id="reject">Απόρριψη όλων</button></div>')



def write(name: str, html: str, file: str = "index.html") -> None:
    d = ROOT / name
    d.mkdir(parents=True, exist_ok=True)
    (d / file).write_text(html, encoding="utf-8")


def page(name: str, title: str, body: str, banner: str = "", js: str = "") -> None:
    script = f"<script>{js}</script>" if js else ""
    write(name, HEAD.format(t=title, body=body) + banner + script + TAIL)


def p1() -> None:
    page("p1_functional_cookie", "P1 WARN: λειτουργικό cookie (Open Cookie Database)", "",
         BANNER.format(extra=""), 'document.cookie = "cookiePreferences=analytics:0; path=/";')
    # WooCommerce order attribution: list says tracking, but first-party, session, structured value -> WARN
    page("p1_first_party_attribution", "P1 WARN: sbjs_* πρώτου μέρους, συνεδρίας, χωρίς αναγνωριστικό", "",
         BANNER.format(extra=""),
         'document.cookie = "sbjs_first=typ%3Dtypein%7C%7C%7Csrc%3D%28direct%29%7C%7C%7Cmdm%3D%28none%29; path=/";'
         'document.cookie = "sbjs_current=typ%3Dtypein%7C%7C%7Csrc%3D%28direct%29%7C%7C%7Cmdm%3D%28none%29; path=/";')
    # tracker that fires only on scroll: the pre-consent observation includes one scroll, so it is caught
    TALL = '<div style="height:3000px">Μακρύ περιεχόμενο…</div>'
    page("p1_cookie_on_scroll", "P1 FAIL: _ga γράφεται στο πρώτο scroll", TALL, BANNER.format(extra=""),
         'window.addEventListener("scroll", () => { document.cookie = "_ga=GA1.1.555.666; path=/"; }, { once: true });')
    page("p2_tracker_on_scroll", "P2 FAIL: GA φορτώνει στο πρώτο scroll", TALL, BANNER.format(extra=""),
         'window.addEventListener("scroll", () => { const s = document.createElement("script"); '
         's.src = "https://www.google-analytics.com/analytics.js"; document.head.appendChild(s); }, { once: true });')
    # Klaviyo: list says tracking AND identifier value persisting a year -> FAIL
    page("p1_first_party_identifier", "P1 FAIL: __kla_id αναγνωριστικό 365 ημερών", "",
         BANNER.format(extra=""),
         'document.cookie = "__kla_id=eyJjaWQiOiJNbU0yWkRrNFlqZ3RNak01TXkwME5HVmlMV0ZtTXpndFpXRTRaVEJrWmpnME5UaGoifQ; '
         'max-age=31536000; path=/";')




def crawl_robots() -> None:
    """Served with crawl_robots/ as the site root, so /robots.txt applies."""
    def p(title, links):
        nav = "".join(f'<li><a href="{h}">{t}</a></li>' for h, t in links)
        return f'<!doctype html><html lang="el"><head><meta charset="utf-8"><title>{title}</title></head><body><main><h1>{title}</h1><nav><ul>{nav}</ul></nav></main></body></html>'
    write("crawl_robots", p("Robots: αρχική", [("page1.html", "1"), ("page2.html", "2"), ("page3.html", "3")]))
    write("crawl_robots", p("Robots: σελίδα 1", []), "page1.html")
    write("crawl_robots", p("Robots: σελίδα 2 (disallowed)", []), "page2.html")
    write("crawl_robots", p("Robots: σελίδα 3", []), "page3.html")
    write("crawl_robots", "User-agent: *\nDisallow: /page2.html\n", "robots.txt")


if __name__ == "__main__":
    p1()
    crawl_robots()
    print("fixtures written")

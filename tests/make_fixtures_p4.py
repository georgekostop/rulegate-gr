"""Generate P4 fixture sites. Run: python tests/make_fixtures_p4.py

Each fixture is a tiny site whose correct verdict is known in advance
(ground truth). Expected values live in tests/test_p3.py / test_p4.py.
"""

from pathlib import Path

ROOT = Path(__file__).parent / "fixtures"

HEAD = '<!doctype html><html lang="el"><head><meta charset="utf-8"><title>{t}</title>' \
       '<style>#cb{{position:fixed;bottom:0;left:0;right:0;padding:16px;background:#eee}}' \
       '#cb button{{padding:8px 16px;margin-right:8px}}</style></head><body><h1>{t}</h1>'
TAIL = '</body></html>'

BANNER = ('<div id="cb"><p>Χρησιμοποιούμε cookies για στατιστικά και διαφήμιση.</p>'
          '<button id="accept">Αποδοχή όλων</button><button id="reject">Απόρριψη όλων</button></div>')

# A consent-respecting site: remembers the choice, loads trackers only on "all".
CMP_JS = """
const FB = "https://connect.facebook.net/en_US/fbevents.js";
const GTM = "https://www.googletagmanager.com/gtm.js?id=GTM-XXXX";
const load = src => { const s = document.createElement("script"); s.src = src; document.head.appendChild(s); };
const choice = (document.cookie.match(/rg_consent=(\\w+)/) || [])[1];
const hide = () => { const b = document.getElementById("cb"); if (b) b.remove(); };
const save = v => { document.cookie = "rg_consent=" + v + "; path=/"; };
if (choice) hide();
"""


def write(name: str, title: str, body: str, js: str = "") -> None:
    d = ROOT / name
    d.mkdir(parents=True, exist_ok=True)
    script = f"<script>{js}</script>" if js else ""
    (d / "index.html").write_text(HEAD.format(t=title) + body + script + TAIL, encoding="utf-8")


def banners() -> None:
    write("p4_accept_reject", "Banner: αποδοχή + απόρριψη (reject button for P4)", BANNER)
    write("p4_iframe_cmp", "Banner: CMP μέσα σε iframe τρίτου", "",
          'const f = document.createElement("iframe"); f.style.cssText="width:600px;height:200px";'
          'f.src = "http://localhost:" + location.port + "/_thirdparty/cmp.html"; document.body.appendChild(f);')
    (ROOT / "_thirdparty" / "cmp.html").write_text(
        '<!doctype html><html><head><meta charset="utf-8"></head><body>'
        '<div><p>Ρυθμίσεις απορρήτου και cookies</p><button id="a">Αποδοχή</button>'
        '<button id="r" onclick="this.textContent=\'ok\'">Απόρριψη</button></div></body></html>',
        encoding="utf-8")


def p4() -> None:
    respectful = CMP_JS + """
if (choice === "all") load(FB);
document.getElementById("accept")?.addEventListener("click", () => { save("all"); load(FB); hide(); });
document.getElementById("reject")?.addEventListener("click", () => { save("none"); hide(); });
"""
    write("p4_reject_respected", "P4 PASS: η απόρριψη τηρείται", BANNER, respectful)

    # banner that is an <article> with «Συμφωνώ» / «Δε συμφωνώ» (seen on a large Greek e-shop): it is still the banner
    write("p4_article_banner", "P4 PASS: banner σε <article>, «Δε συμφωνώ» τηρείται",
          '<article id="cb"><p>Χρησιμοποιούμε cookies και συναφείς μηχανισμούς ιχνηλάτησης για στατιστικά και διαφήμιση.</p>'
          '<button id="reject">Δε συμφωνώ</button><button>Προσαρμογή</button><button id="accept">Συμφωνώ</button></article>',
          respectful)
    # an ordinary article with an «I agree» poll button is not a consent banner
    write("p4_article_poll", "P4 SKIPPED: «Συμφωνώ» σε άρθρο, όχι banner",
          '<article><h2>Νέο ωράριο καταστημάτων</h2><p>Από τη Δευτέρα τα καταστήματα ανοίγουν στις 8.</p>'
          '<p>Συμφωνείς με την αλλαγή;</p><button>Συμφωνώ</button><button>Δε συμφωνώ</button></article>')

    write("p4_reject_ignored", "P4 FAIL: η απόρριψη φορτώνει tracker", BANNER, CMP_JS + """
document.getElementById("reject")?.addEventListener("click", () => { save("none"); load(FB); hide(); });
""")

    write("p4_ignored_after_reload", "P4 FAIL: στο reload φορτώνει παρά την απόρριψη", BANNER, CMP_JS + """
if (choice) load(FB);   // bug: any stored choice loads the pixel
document.getElementById("reject")?.addEventListener("click", () => { save("none"); hide(); });
""")

    write("p4_keeps_pinging", "P4 FAIL: tracker συνεχίζει μετά την απόρριψη", BANNER, CMP_JS + """
setInterval(() => { new Image().src = "https://www.google-analytics.com/collect?v=1&z=" + Date.now(); }, 400);
document.getElementById("reject")?.addEventListener("click", () => { save("none"); hide(); });
""")

    write("p4_reject_sets_cookie", "P4 FAIL: η απόρριψη γράφει tracking cookie", BANNER, CMP_JS + """
document.getElementById("reject")?.addEventListener("click", () => {
  save("none"); document.cookie = "_fbp=fb.1.123.456; path=/"; hide(); });
""")

    # Regression (a university site, self-hosted Matomo): the analytics cookie exists before the click and the script
    # keeps rewriting it after reject (expiry pushed forward on every page view); its hits go to the site's
    # own domain, so no tracker request shows up. The rewrite is the evidence.
    MATOMO = """
const vid = (document.cookie.match(/_pk_id[.]1[.]ab12=([^;]+)/) || [])[1] || ("9f3c2a7b41d8e6f0." + Math.floor(Date.now() / 1000));
document.cookie = "_pk_id.1.ab12=" + vid + "; max-age=" + (393 * 86400) + "; path=/";   // expiry = now + 393 d: later on every write
"""
    write("p4_cookie_rewritten", "P4 FAIL: tracking cookie ξαναγράφεται μετά την απόρριψη", BANNER, CMP_JS + MATOMO + """
document.getElementById("reject")?.addEventListener("click", () => { save("none"); hide(); });
""")
    write("p4_cookie_left_over", "P4 PASS: tracking cookie από πριν, δεν ξαναγράφεται", BANNER, CMP_JS + """
if (!choice) document.cookie = "_pk_id.1.ab12=9f3c2a7b41d8e6f0.1793000000; max-age=" + (393 * 86400) + "; path=/";
document.getElementById("reject")?.addEventListener("click", () => { save("none"); hide(); });
""")

    write("p4_tag_manager_after_reject", "P4 WARN: GTM φορτώνει και μετά την απόρριψη", BANNER, CMP_JS + """
if (choice) load(GTM);
document.getElementById("reject")?.addEventListener("click", () => { save("none"); hide(); });
""")

    # «Απαραίτητα» alone is the refusal (a festival site, hand check 03.12.2026): it must be found and clicked
    write("p4_bare_necessary_ignored", "P4 FAIL: «Απαραίτητα» πατιέται, αλλά φορτώνει tracker",
          '<div id="cb"><p>Η ιστοσελίδα μας χρησιμοποιεί cookies.</p><button id="accept">ΑΠΟΔΟΧΗ ΟΛΩΝ</button>'
          '<button id="reject">ΑΠΑΡΑΙΤΗΤΑ</button><button>ΠΡΟΣΑΡΜΟΓΗ</button></div>', CMP_JS + """
document.getElementById("reject")?.addEventListener("click", () => { save("none"); load(FB); hide(); });
""")
    # a tracker that the page loads on its own 2 s after load (a carousel slide with a video): only an
    # observation floor longer than settle sees it before consent
    write("p2_late_tracker", "P2: tracker που φορτώνει 2 δευτ. μετά τη σελίδα", "",
          'setTimeout(() => { const s = document.createElement("script"); '
          's.src = "https://connect.facebook.net/en_US/fbevents.js"; document.head.appendChild(s); }, 2000);')

    write("p4_no_reject", "P4 SKIPPED: δεν υπάρχει απόρριψη",
          '<div id="cb"><p>Χρησιμοποιούμε cookies.</p><button id="accept">Αποδοχή</button></div>')

    # reject only inside the settings layer (2 clicks): still the user's refusal, P4 runs on it
    SECOND = ('<div id="cb"><p>Χρησιμοποιούμε cookies για στατιστικά και διαφήμιση.</p>'
              '<button id="accept">Αποδοχή όλων</button><button id="settings">Ρυθμίσεις</button>'
              '<div id="panel" style="display:none"><p>Επιλογές cookies</p><button id="reject">Απόρριψη όλων</button></div></div>')
    OPEN = 'document.getElementById("settings")?.addEventListener("click", () => { document.getElementById("panel").style.display = "block"; });'
    write("p4_second_layer_reject_respected", "P4 PASS: απόρριψη στο 2ο επίπεδο, τηρείται", SECOND, CMP_JS + OPEN + """
if (choice === "all") load(FB);
document.getElementById("accept")?.addEventListener("click", () => { save("all"); load(FB); hide(); });
document.getElementById("reject")?.addEventListener("click", () => { save("none"); hide(); });
""")
    write("p4_second_layer_reject_ignored", "P4 FAIL: απόρριψη στο 2ο επίπεδο, αγνοείται", SECOND, CMP_JS + OPEN + """
document.getElementById("reject")?.addEventListener("click", () => { save("none"); load(FB); hide(); });
""")


if __name__ == "__main__":
    banners()
    p4()
    print("fixtures written:", sorted(p.name for p in ROOT.iterdir() if p.name.startswith("p4_")))

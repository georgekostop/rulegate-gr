"""Headless scan in two phases, then run the rules.

Phase 1, pre-consent: load the page in a fresh context, zero clicks, settle,
         then one scroll down and back with a short wait (scrolling is not consent).
         Snapshot cookies + requests (P1, P2), detect the banner (for P4),
         run axe-core (A11Y), chat widgets (T1), image provenance (T2).
         If the banner has no first-layer reject, open its settings layer
         once so a second-layer reject can still be clicked (P4).
Crawl (optional, --pages N): follow same-site links breadth-first, up to N
         pages in total, each in its own fresh context; axe-core only.
         Consent rules are a first-visit property of the site, so P1–P4
         are judged on the landing page; accessibility is a per-page
         property, so A11Y aggregates over every crawled page.
         robots.txt is honoured for crawled pages (agent "RuleGateGR").
Phase 2, post-reject: click the reject button (first layer, or inside the
         settings layer when there is none on the first), settle, reload, settle.
         Snapshot what happened after the click (P4).
"""

from __future__ import annotations

import ipaddress
import os
import re
import threading
import time
import urllib.robotparser
from collections import deque
from dataclasses import dataclass, field
from urllib.parse import urldefrag, urljoin, urlparse

from playwright.sync_api import Error as PWError
from playwright.sync_api import sync_playwright

from . import a11y, ai, consent, evidence, scope
from .config import Config
from .models import SKIPPED, Finding, Report, RuleResult, load_catalog
from .rules import REGISTRY

__version__ = "0.3.0"

DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)
MOBILE_UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Mobile Safari/537.36"
)
ROBOTS_AGENT = "RuleGateGR"

VIEWPORTS = {
    "desktop": {"viewport": {"width": 1366, "height": 768}, "user_agent": DESKTOP_UA},
    "mobile": {"viewport": {"width": 390, "height": 844}, "user_agent": MOBILE_UA,
               "device_scale_factor": 3, "is_mobile": True, "has_touch": True},
}

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

# links to these are documents/media, not pages
SKIP_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".zip", ".rar",
            ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".mp3", ".mp4", ".ics", ".xml")

# What a scan does NOT look at. Reported with every result so a PASS is never read as "compliant".
NOT_CHECKED = [
    "σελίδες πίσω από login",
    "ό,τι εμφανίζεται μόνο μετά από click (μενού, modals, συνομιλία chat)",
    "ό,τι φορτώνει μετά το παράθυρο παρατήρησης (φόρτωση + αναμονή + ένα scroll + αναμονή)",
    "trackers μέσω first-party proxy/server-side (μερική ευρετική μόνο)",
    "κριτήρια WCAG που απαιτούν ανθρώπινη κρίση (~60–70%)",
    "εικόνες AI χωρίς μεταδεδομένα C2PA/IPTC, κείμενο AI",
    "η νομική βάση που επικαλείται ο ιστότοπος (έννομο συμφέρον κ.λπ.)",
    "ύπαρξη και περιεχόμενο πολιτικής απορρήτου (άρθρα 12-13 GDPR)",
    "ύπαρξη/ισότιμη προβολή κουμπιού «Απόρριψη» στο banner (dark patterns): κρίνεται μόνο ό,τι συμβαίνει ΜΕΤΑ την απόρριψη (P4)",
]


class ScanTimeout(Exception):
    """The whole scan exceeded max_seconds; the browser was killed by the watchdog."""


# Bot-protection interstitials (Cloudflare, Imperva, Akamai, reCAPTCHA): the page we got is not the site.
# Rating such a page would produce a clean PASS for a site that was never seen (two large sites of the labelled set).
CHALLENGE_RE = re.compile(
    r"just a moment|attention required|access denied|verify you are (a )?human|are you a robot|"
    r"checking your browser|enable javascript and cookies|request unsuccessful|incapsula|"
    r"pardon our interruption|bot detection|captcha|403 forbidden|επαλήθευση ότι είστε άνθρωπος|"
    r"έχει αποκλειστεί|πρόσβασή σου έχει περιοριστεί|πρόσβασή σας έχει περιοριστεί", re.I)
BLOCKED_STATUS = {401, 403, 429, 503}


def detect_challenge(page, n_requests: int, status: int | None = None) -> str | None:
    """Title or body snippet that identifies a bot-challenge / IP-block page, else None."""
    try:
        title = page.title() or ""
        body = page.evaluate("() => (document.body && document.body.innerText || '').slice(0, 3000)") or ""
    except PWError:
        return None
    snippet = title.strip() or (body.strip().splitlines()[0] if body.strip() else "")
    if status in BLOCKED_STATUS:
        return f"HTTP {status}: {snippet}"[:80]
    if CHALLENGE_RE.search(title):
        return title.strip()[:80]
    # a near-empty page with a challenge phrase in the text, or almost no network activity at all
    if len(body) < 1500 and CHALLENGE_RE.search(body):
        return (title.strip() or body.strip().splitlines()[0])[:80]
    return None


def _browser_pids(browser) -> list[int]:
    try:
        info = browser.new_browser_cdp_session().send("SystemInfo.getProcessInfo")
        return [p["id"] for p in info.get("processInfo", []) if p.get("type") == "browser"]
    except PWError:
        return []


class _Watchdog:
    """Kills the browser process after `seconds`, which makes every pending Playwright
    call fail fast instead of hanging forever (ad iframes, infinite SPAs, stuck TLS)."""

    def __init__(self, browser, seconds: float | None):
        self.fired = False
        self._timer = None
        if seconds:
            pids = _browser_pids(browser)

            def kill():
                self.fired = True
                for pid in pids:
                    try:
                        os.kill(pid, 9)
                    except OSError:
                        pass
            self._timer = threading.Timer(seconds, kill)
            self._timer.daemon = True
            self._timer.start()

    def cancel(self):
        if self._timer:
            self._timer.cancel()


def _site_root(host: str) -> str:
    """Approximate registrable domain (last two labels). IPs/localhost unchanged."""
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    parts = host.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def same_site(host: str, other: str, include_subdomains: bool = False) -> bool:
    """Is `other` part of the site at `host` for crawling purposes?"""
    if not other:
        return False
    if other == host:
        return True
    if not include_subdomains:
        return False
    root = _site_root(host)
    return other == root or other.endswith("." + root)


@dataclass
class ScanContext:
    url: str
    final_url: str
    viewport: str = "desktop"
    # phase 1
    preconsent_cookies: list[dict] = field(default_factory=list)
    preconsent_requests: list[dict] = field(default_factory=list)
    banner: dict = field(default_factory=lambda: {"found": False})
    # a11y: one entry per scanned page (landing first), see a11y.run()
    a11y: list[dict] = field(default_factory=list)
    # AI transparency (landing page): chat widgets + image provenance, see ai.py
    chat: dict = field(default_factory=lambda: {"widgets": [], "vendors": [], "frames_disclosed": False})
    images: list[dict] = field(default_factory=list)
    # phase 2
    reject_clicked: bool = False
    reject_layer: int = 0            # 1 = first-layer button, 2 = inside the settings layer (2 clicks)
    reject_error: str | None = None
    # what the pre-consent observation covered (settle, one scroll): see scan() docstring
    observation: dict = field(default_factory=dict)
    postreject_cookies: list[dict] = field(default_factory=list)
    postreject_requests: list[dict] = field(default_factory=list)
    # per-site configuration (rulegate.yml)
    config: Config = field(default_factory=Config)
    # crawl bookkeeping
    robots_blocked: list[str] = field(default_factory=list)
    # bot-protection interstitial instead of the site (title/snippet), see detect_challenge()
    challenge: str | None = None
    # which accessibility law applies (public body / EAA service / none), see scope.py
    scope: dict = field(default_factory=lambda: {"public": False, "eaa": [], "why": []})
    # cookie name -> host of the response whose Set-Cookie created it (evidence for P1/P4 classification)
    cookie_setters: dict = field(default_factory=dict)
    # cookie name -> host of the script that wrote it via document.cookie (evidence.py)
    cookie_writers: dict = field(default_factory=dict)
    # cookie name -> {"group", "host", "cmp"} as declared by the site's own CMP (OneTrust)
    cmp_declared: dict = field(default_factory=dict)

    def cookie_origin(self, name: str) -> str | None:
        return self.cookie_setters.get(name) or self.cookie_writers.get(name)

    def classify_cookie(self, cookie: dict) -> tuple[str, str]:
        from .data.cookies import classify_cookie
        name = cookie.get("name", "")
        return classify_cookie(cookie, self.cookie_origin(name), self.host,
                               declared=(self.cmp_declared.get(name) or {}).get("group"))

    def is_essential(self, cookie_name: str) -> bool:
        """Site-declared strictly-necessary cookie (rulegate.yml essential_cookies)."""
        return self.config.is_essential(cookie_name)

    @property
    def host(self) -> str:
        return urlparse(self.final_url).hostname or ""

    @property
    def pages(self) -> list[str]:
        return [p["url"] for p in self.a11y]

    def is_third_party(self, domain: str) -> bool:
        d = domain.lstrip(".")
        root = _site_root(self.host)
        return not (d == self.host or self.host.endswith("." + d) or d == root or d.endswith("." + root))


def _launch(p):
    """Headless Chromium that looks like a browser, not like automation.

    Playwright's default headless=True runs the "headless shell" with navigator.webdriver=true;
    several Greek sites answer it with HTTP 403 (four sites of the labelled set) or serve
    fewer scripts (a price-comparison site loads Google Analytics only for a real-looking browser).
    channel="chromium" = full Chromium in new headless mode; the Blink flag hides the
    automation marker. Falls back to the plain launch if that build is not installed."""
    args = ["--disable-blink-features=AutomationControlled"]
    try:
        return p.chromium.launch(headless=True, channel="chromium", args=args)
    except PWError:
        return p.chromium.launch(headless=True, args=args)


def _settle(page, settle_ms: int, idle_ms: int = 10000) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=idle_ms)
    except PWError:
        pass  # long-polling sites never go idle; settle time still applies
    if settle_ms > 0:
        page.wait_for_timeout(settle_ms)


def _observe(page, since: float, observe_ms: int) -> None:
    """Keep watching until `observe_ms` have passed since `since` (time.monotonic() at navigation).
    A floor, not an extra wait: a slow page that already took longer costs nothing. Catches what a
    page loads late on its own, e.g. a hero carousel whose YouTube slide arrives ~14 s after load
    (a festival site, hand check 03.12.2026), which settle + one scroll missed."""
    left = observe_ms - (time.monotonic() - since) * 1000
    if left > 0:
        page.wait_for_timeout(int(left))


def _new_context(browser, stub_external: bool, viewport: str = "desktop"):
    context = browser.new_context(locale="el-GR", timezone_id="Europe/Athens", **VIEWPORTS[viewport])
    evidence.install(context)  # records which script writes each cookie (document.cookie)
    if stub_external:
        def _stub(route):
            host = urlparse(route.request.url).hostname or ""
            if host in LOCAL_HOSTS:
                route.continue_()
            else:
                route.fulfill(status=204, body="")
        context.route("**/*", _stub)
    return context


def _goto(page, url: str, timeout_ms: int, retries: int):
    """page.goto with retries on navigation errors (flaky hosts, slow TLS). Returns the main response (or None)."""
    last: PWError | None = None
    for attempt in range(retries + 1):
        try:
            return page.goto(url, wait_until="load", timeout=timeout_ms)
        except PWError as e:
            last = e
            if attempt < retries:
                page.wait_for_timeout(1000 * (attempt + 1))
    assert last is not None
    raise last


def _normalise(url: str) -> str:
    """Drop the fragment; treat .../index.html as the directory it serves."""
    u = urldefrag(url)[0]
    for idx in ("index.html", "index.htm", "index.php"):
        if u.endswith("/" + idx):
            return u[: -len(idx)]
    return u


def internal_links(page, host: str, include_subdomains: bool = False) -> list[str]:
    """Same-site, http(s), non-document links on the page, de-duplicated, in DOM order."""
    try:
        hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
    except PWError:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for h in hrefs:
        u = urlparse(h)
        if u.scheme not in ("http", "https") or not same_site(host, u.hostname or "", include_subdomains):
            continue
        if u.path.lower().endswith(SKIP_EXT):
            continue
        n = _normalise(h)
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def _robots(page, base_url: str):
    """RobotFileParser for the site, or None when robots.txt is absent/unreadable."""
    rp = urllib.robotparser.RobotFileParser()
    try:
        resp = page.request.get(urljoin(base_url, "/robots.txt"), timeout=10000)
        if resp.status != 200:
            return None
        # not resp.text(): a robots.txt in cp1253 raised UnicodeDecodeError (a large e-shop)
        rp.parse(resp.body().decode("utf-8", errors="replace").splitlines())
        return rp
    except PWError:
        return None


def _crawl(browser, ctx: ScanContext, start_links: list[str], max_pages: int, settle_ms: int,
           timeout_ms: int, stub_external: bool, include_subdomains: bool, robots, retries: int) -> None:
    """Breadth-first over same-site links; a11y only; one fresh context per page."""
    visited = {_normalise(ctx.final_url), _normalise(ctx.url)}
    queue = deque(l for l in start_links if l not in visited)
    while queue and len(ctx.a11y) < max_pages:
        link = queue.popleft()
        if link in visited:
            continue
        visited.add(link)
        if robots is not None and not robots.can_fetch(ROBOTS_AGENT, link):
            ctx.robots_blocked.append(link)
            continue
        context = _new_context(browser, stub_external, ctx.viewport)
        try:
            page = context.new_page()
            _goto(page, link, timeout_ms, retries)
            _settle(page, settle_ms)
            ctx.a11y.append(a11y.run(page))
            ctx.scope = scope.merge(ctx.scope, scope.collect(page, link))  # a shop may show prices only past the landing page
            for l in internal_links(page, ctx.host, include_subdomains):
                if l not in visited:
                    queue.append(l)
        except PWError as e:
            ctx.a11y.append({"url": link, "violations": [], "frames": 0,
                             "error": str(e).splitlines()[0]})
        finally:
            context.close()


def collect(url: str, settle_ms: int = 3000, timeout_ms: int = 30000,
            stub_external: bool = False, interact: bool = True,
            max_pages: int = 1, mobile: bool = False, include_subdomains: bool = False,
            respect_robots: bool = True, retries: int = 1, max_seconds: float | None = 300,
            observe_ms: int = 0) -> ScanContext:
    """stub_external: answer every non-local request with an empty 204 instead of
    hitting the network. Requests are still recorded (the request event fires
    before routing), so tests stay offline and deterministic.
    interact: run phase 2 (click reject + reload) and open the settings layer
    when there is no first-layer reject. False = passive scan only.
    max_pages: total pages to run axe-core on (1 = landing page only).
    mobile: emulate a phone (390×844, touch, mobile UA) instead of a desktop.
    max_seconds: hard deadline for the whole scan; raises ScanTimeout. None = no limit.
    observe_ms: minimum time from navigation (and from the reload after reject) to the snapshot;
    0 = settle only. The CLI and the app use 15000 for real sites.
    """
    viewport = "mobile" if mobile else "desktop"
    requests: list[dict] = []
    with sync_playwright() as p:
        browser = _launch(p)
        dog = _Watchdog(browser, max_seconds)
        try:
            return _collect(browser, url, requests, viewport, settle_ms, timeout_ms, stub_external, interact,
                            max_pages, include_subdomains, respect_robots, retries, observe_ms)
        except PWError as e:
            if dog.fired:
                raise ScanTimeout(f"η σάρωση δεν ολοκληρώθηκε σε {max_seconds:.0f} δευτερόλεπτα") from e
            raise
        finally:
            dog.cancel()
            try:
                browser.close()
            except PWError:
                pass


def _collect(browser, url, requests, viewport, settle_ms, timeout_ms, stub_external, interact,
             max_pages, include_subdomains, respect_robots, retries, observe_ms=0) -> ScanContext:
    if True:
        try:
            context = _new_context(browser, stub_external, viewport)
            t0 = time.monotonic()
            context.on("request", lambda r: requests.append({
                "url": r.url,
                "method": r.method,
                "resource_type": r.resource_type,
                "t_ms": int((time.monotonic() - t0) * 1000),
            }))
            setters: dict[str, str] = {}

            def on_response(resp):  # who wrote each cookie (first Set-Cookie wins)
                try:
                    for h in resp.headers_array():
                        if h["name"].lower() == "set-cookie":
                            name = h["value"].split("=", 1)[0].strip()
                            setters.setdefault(name, urlparse(resp.url).hostname or "")
                except PWError:
                    pass
            context.on("response", on_response)

            # ---- phase 1: pre-consent
            page = context.new_page()
            nav = time.monotonic()
            main_resp = _goto(page, url, timeout_ms, retries)
            if observe_ms > 0:
                # the floor below waits anyway: scroll, banner, axe, chat and images run inside it instead of
                # after it, and the pre-consent snapshot is taken again when it ends (55 s -> ~35 s on a heavy
                # e-shop, the same evidence). Nothing here is a choice, so it is all still "before consent".
                _settle(page, 0, idle_ms=5000)
            else:
                _settle(page, settle_ms)
            ctx = ScanContext(url=url, final_url=page.url, viewport=viewport,
                              preconsent_cookies=context.cookies(),
                              preconsent_requests=list(requests))
            ctx.cookie_setters = setters  # live dict: phase 2 setters are visible to P4 as well
            ctx.challenge = detect_challenge(page, len(ctx.preconsent_requests),
                                             main_resp.status if main_resp else None)
            if ctx.challenge:
                return ctx  # nothing to rate: the site did not show itself to a headless browser
            # ---- second look, still pre-consent: one scroll down and back (scrolling is not consent,
            # EDPB Guidelines 05/2020 §86), then a short wait. Catches trackers and cookies that fire
            # on scroll or lazily; anything that arrived after the scroll is marked `after_scroll`.
            scroll_wait = min(3000, settle_ms)
            before_scroll = len(requests)
            try:
                page.mouse.wheel(0, 800)
                page.wait_for_timeout(scroll_wait)
                page.mouse.wheel(0, -800)
                page.wait_for_timeout(500)
            except PWError:
                pass
            ctx.preconsent_cookies = context.cookies()
            ctx.preconsent_requests = list(requests)
            for r in ctx.preconsent_requests[before_scroll:]:
                r["after_scroll"] = True
            ctx.observation = {"settle_ms": settle_ms, "observe_ms": observe_ms, "scroll": True, "scroll_wait_ms": scroll_wait + 500,
                               "requests_before_scroll": before_scroll, "requests_after_scroll": len(requests) - before_scroll}
            ctx.cookie_writers = evidence.cookie_writers(page)
            ctx.cmp_declared = evidence.cmp_declaration(page)
            banner = consent.detect(page)
            if not banner["found"] or consent.first(banner, "reject") is None:
                # banner με καθυστέρηση ή on-scroll (π.χ. Google CMP): ένα scroll, μικρή αναμονή, νέο detect.
                # Τα P1/P2 δεν επηρεάζονται: το pre-consent snapshot έχει ήδη ληφθεί παραπάνω.
                try:
                    page.mouse.wheel(0, 600)
                    page.wait_for_timeout(min(3000, settle_ms))
                    again = consent.detect(page)
                    if not again["found"] and not banner["found"]:
                        page.wait_for_timeout(3000)   # late CMP (Google Funding Choices): one last look
                        again = consent.detect(page)
                    if again["found"]:
                        # πάντα το νεότερο: το δεύτερο detect ξαναγράφει τα data-rulegate ids των κουμπιών,
                        # οπότε το παλιό banner dict δεν θα έβρισκε πλέον τα στοιχεία του για click
                        banner = again
                    page.mouse.wheel(0, -600)   # back to the top: axe must see the page as it loaded
                    page.wait_for_timeout(500)
                except PWError:
                    pass
            try:
                # also scroll containers other than the viewport (a scrollable <body> stays scrolled after a
                # wheel and axe then misses scrollable-region-focusable on it, seen on a film-archive site)
                page.evaluate("() => { scrollTo(0, 0); if (document.body) document.body.scrollTop = 0; "
                              "if (document.scrollingElement) document.scrollingElement.scrollTop = 0; }")
            except PWError:
                pass
            ctx.banner = consent.public(banner)
            ctx.scope = scope.collect(page, ctx.final_url)
            ctx.a11y.append(a11y.run(page))
            ctx.chat = ai.detect_chat(page, ctx.preconsent_requests)
            ctx.images = ai.collect_images(page)
            if observe_ms > 0:
                _observe(page, nav, observe_ms)
                ctx.preconsent_cookies = context.cookies()
                ctx.preconsent_requests = list(requests)
                for r in ctx.preconsent_requests[before_scroll:]:
                    r["after_scroll"] = True
                ctx.observation["requests_after_scroll"] = len(requests) - before_scroll
                for name, host in evidence.cookie_writers(page).items():
                    ctx.cookie_writers.setdefault(name, host)
                if banner["found"]:  # fresh element ids for the click: the page had 15 s to re-render
                    again = consent.detect(page)
                    if again["found"]:
                        banner = again

            # ---- crawl: more pages, a11y only, isolated contexts
            if max_pages > 1:
                robots = _robots(page, ctx.final_url) if respect_robots else None
                _crawl(browser, ctx, internal_links(page, ctx.host, include_subdomains), max_pages,
                       settle_ms, timeout_ms, stub_external, include_subdomains, robots, retries)

            # ---- phase 2: reject, then reload
            reject = consent.first(banner, "reject") if banner["found"] else None
            settings = consent.first(banner, "settings") if banner["found"] else None
            click_in, layer = banner, 1
            if interact and banner["found"] and not reject and settings:
                # no first-layer reject: open the settings layer once; if a reject lives there, use it
                # (2 clicks). It is still the user's refusal, so P4 applies; meta.reject_layer records the depth.
                second = consent.reveal(page, banner, settings)
                ctx.banner["second_layer"] = consent.public(second)
                if second.get("_reject"):
                    reject, click_in, layer = second["_reject"], second, 2
            if interact and reject:
                mark = len(requests)
                err = consent.click(click_in, reject)
                if err:
                    ctx.reject_error = err
                else:
                    ctx.reject_clicked = True
                    ctx.reject_layer = layer
                    if observe_ms > 0:  # the CMP stores the refusal; the floor after the reload does the watching
                        _settle(page, 1000, idle_ms=3000)
                    else:
                        _settle(page, settle_ms)
                    try:
                        nav = time.monotonic()
                        page.reload(wait_until="load", timeout=timeout_ms)
                        _settle(page, settle_ms)
                        _observe(page, nav, observe_ms)
                    except PWError as e:
                        ctx.reject_error = f"reload: {str(e).splitlines()[0]}"
                    ctx.postreject_requests = list(requests[mark:])
                    ctx.postreject_cookies = context.cookies()
                    for name, host in evidence.cookie_writers(page).items():
                        ctx.cookie_writers.setdefault(name, host)
        finally:
            pass  # the browser is closed by collect()
    return ctx


def scan(url: str, settle_ms: int = 3000, timeout_ms: int = 30000,
         stub_external: bool = False, interact: bool = True,
         max_pages: int = 1, config: Config | None = None, mobile: bool = False,
         include_subdomains: bool = False, respect_robots: bool = True, retries: int = 1,
         max_seconds: float | None = 300, observe_ms: int = 0) -> Report:
    config = config or Config()
    ctx = collect(url, settle_ms=settle_ms, timeout_ms=timeout_ms, stub_external=stub_external,
                  interact=interact, max_pages=max_pages, mobile=mobile,
                  include_subdomains=include_subdomains, respect_robots=respect_robots, retries=retries,
                  max_seconds=max_seconds, observe_ms=observe_ms)
    ctx.config = config
    catalog = load_catalog()
    report = Report(url=url, final_url=ctx.final_url, meta={
        "tool_version": __version__,
        "viewport": ctx.viewport,
        "config": config.to_dict(),
        "banner": ctx.banner,
        "reject_clicked": ctx.reject_clicked,
        "reject_layer": ctx.reject_layer,
        "reject_error": ctx.reject_error,
        "observation": ctx.observation,
        "requests_preconsent": len(ctx.preconsent_requests),
        "requests_postreject": len(ctx.postreject_requests),
        "pages": ctx.pages,
        "robots_blocked": ctx.robots_blocked,
        "a11y_errors": {p["url"]: p["error"] for p in ctx.a11y if p["error"]},
        "chat_vendors": [v["vendor"] for v in ctx.chat["vendors"]],
        "images_checked": len(ctx.images),
        "challenge": ctx.challenge,
        "scope": ctx.scope,
        "cookie_evidence": {"set_by_http": len(ctx.cookie_setters), "written_by_script": len(ctx.cookie_writers),
                            "declared_by_cmp": len(ctx.cmp_declared)},
        "not_checked": NOT_CHECKED,
    })
    # what each rule actually looked at, so a PASS can say "nothing there" vs "there, but allowed"
    essential = [c["name"] for c in ctx.preconsent_cookies
                 if not config.is_tracking(c["name"])
                 and (ctx.classify_cookie(c)[0] == "essential" or ctx.is_essential(c["name"]))]
    def third_party_hosts(reqs: list[dict]) -> list[str]:
        hosts = {urlparse(r["url"]).hostname or "" for r in reqs if r.get("url", "").startswith("http")}
        return sorted(h for h in hosts if h and ctx.is_third_party(h))

    pre_3p, post_3p = third_party_hosts(ctx.preconsent_requests), third_party_hosts(ctx.postreject_requests)
    report.meta["checked"] = {
        "cookies_preconsent": len(ctx.preconsent_cookies),
        "cookies_essential": sorted(set(essential))[:20],
        "requests_preconsent": len(ctx.preconsent_requests),
        "third_party_hosts_preconsent": pre_3p[:12], "third_party_count_preconsent": len(pre_3p),
        "requests_postreject": len(ctx.postreject_requests),
        "third_party_hosts_postreject": post_3p[:12], "third_party_count_postreject": len(post_3p),
        "cookies_postreject": len(ctx.postreject_cookies),
        "cookies_postreject_names": sorted({c["name"] for c in ctx.postreject_cookies})[:12],
    }
    a11y_sev, a11y_basis, a11y_why = scope.a11y_law(ctx.scope, config.a11y_scope)
    report.meta["a11y_law"] = {"severity": a11y_sev, "why": a11y_why, "declared": config.a11y_scope, "hint": scope.hint(ctx.scope)}
    for rule_id, meta in catalog.items():
        severity, basis = meta["severity"], meta["legal_basis"]
        if rule_id == "A11Y":
            # WCAG is a statutory obligation only for public bodies and EAA services (scope.py)
            severity, basis = a11y_sev, a11y_basis
        base = dict(
            rule_id=rule_id,
            title=meta["title"],
            legal_basis=basis,
            severity=config.severity_of(rule_id, severity),
        )
        check = REGISTRY.get(rule_id)
        if ctx.challenge:
            report.results.append(RuleResult(status=SKIPPED, findings=[Finding(
                f"Δεν αξιολογήθηκε: ο ιστότοπος επέστρεψε σελίδα ελέγχου bot («{ctx.challenge}») αντί για περιεχόμενο· "
                "έλεγχος μόνο με κανονικό browser", {"challenge": ctx.challenge})], **base))
            continue
        if check is None:
            report.results.append(RuleResult(status=SKIPPED, **base))
            continue
        if rule_id in config.disable:
            report.results.append(RuleResult(status=SKIPPED, findings=[Finding(
                f"Απενεργοποιημένος στο {config.source or 'rulegate.yml'}", {"disabled": True})], **base))
            continue
        status, findings = check(ctx)
        report.results.append(RuleResult(status=status, findings=findings, **base))
    return report

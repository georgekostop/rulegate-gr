"""Run axe-core inside the loaded page (Day 8).

axe-core (Deque, MPL-2.0, vendored in data/axe/) is injected into every
frame of the page and run once from the top frame with only the WCAG 2.1
A/AA rule set. Only *violations* are kept; "incomplete" (needs human
review) and "passes" are dropped to keep the report deterministic.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Error as PWError

from .frames import frame_eval

AXE_PATH = Path(__file__).parent / "data" / "axe" / "axe.min.js"

# WCAG 2.1 A + AA. Best-practice / experimental / AAA / 2.2 are not requested.
AXE_TIMEOUT_MS = 60000  # huge SPAs can keep axe busy for minutes; give up and report SKIPPED instead of hanging

RUN_JS = """
async (timeoutMs) => {
  const run = axe.run(document, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    resultTypes: ['violations'],
    iframes: true,
  });
  const timeout = new Promise((_, reject) => setTimeout(() => reject(new Error('axe timeout after ' + timeoutMs + ' ms')), timeoutMs));
  const r = await Promise.race([run, timeout]);
  return r.violations.map(v => ({
    id: v.id, impact: v.impact, help: v.help, help_url: v.helpUrl, tags: v.tags,
    nodes: v.nodes.length,
    targets: v.nodes.slice(0, 5).map(n => n.target.join(' ')),
  }));
}
"""


def _inject(frame) -> bool:
    try:
        if frame_eval(frame, "() => typeof window.axe !== 'undefined'"):
            return True
        frame.add_script_tag(path=str(AXE_PATH))
        return True
    except PWError:
        return False  # detached / navigating / sandboxed frame


def _same_site(page_host: str, frame_url: str) -> bool:
    h = urlparse(frame_url).hostname or ""
    if not h:
        return False
    return h == page_host or h.endswith("." + page_host) or page_host.endswith("." + h)


def run(page) -> dict:
    """-> {"url", "violations": [...], "frames": n_injected, "error": None | str}

    axe is injected into the main frame and same-site frames only. Third-party
    iframes (ads, captchas, embeds) are skipped: they are not the site's own
    content, and injecting into dozens of churning ad frames can stall forever."""
    page_host = urlparse(page.url).hostname or ""
    frames = [f for f in page.frames if f == page.main_frame or _same_site(page_host, f.url)]
    injected = sum(_inject(f) for f in frames)
    if not injected:
        return {"url": page.url, "violations": [], "frames": 0,
                "error": "axe-core could not be injected"}
    try:
        violations = page.main_frame.evaluate(RUN_JS, AXE_TIMEOUT_MS) or []
        return {"url": page.url, "violations": violations, "frames": injected, "error": None}
    except PWError as e:
        return {"url": page.url, "violations": [], "frames": injected,
                "error": str(e).splitlines()[0]}

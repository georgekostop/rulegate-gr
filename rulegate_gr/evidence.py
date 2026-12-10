"""Evidence from the site's own code: who writes each cookie, and what the site's CMP declares.

Two questions a human answers by reading the page source are automated here:

1. Which script wrote a cookie that was set from JavaScript (document.cookie), e.g. `_fbp` by
   connect.facebook.net, `___nrbi` by newsroom.bi. An init script wraps the `document.cookie`
   setter in every frame and records, per cookie name, the URL of the script on the call stack.
   HTTP Set-Cookie headers are attributed separately by the scanner (response hook).

2. What the site's consent manager itself declares about each cookie. OneTrust exposes the
   domain's cookie declaration at runtime (`OneTrust.GetDomainData().Groups[].Cookies[]`, group
   names like "Strictly Necessary", "Performance", "Targeting"). If the site itself files a cookie
   under "Targeting" and still sets it before consent, the classification needs no guessing.
   The declaration is the site's own statement, so it is reported as such ("κατά δήλωση του ιστότοπου").
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from playwright.sync_api import Error as PWError

from .frames import frame_eval

COOKIE_WRITER_JS = r"""
(() => {
  if (window.__rg_cookie_writers) return;
  const writers = (window.__rg_cookie_writers = {});
  const proto = Document.prototype;
  const desc = Object.getOwnPropertyDescriptor(proto, 'cookie');
  if (!desc || !desc.set) return;
  Object.defineProperty(proto, 'cookie', {
    configurable: true,
    get() { return desc.get.call(this); },
    set(v) {
      try {
        const name = String(v).split('=')[0].trim();
        if (name && !(name in writers)) {
          const stack = (new Error()).stack || '';
          const urls = stack.match(/https?:\/\/[^\s)'"]+/g) || [];
          // the first URL that is not this page itself is the writing script
          const here = location.href.split('#')[0];
          const src = urls.find(u => u.split(':')[0] + ':' + u.split(':')[1] !== here && !u.startsWith(here)) || urls[0] || '';
          writers[name] = src.replace(/:\d+:\d+$/, '');
        }
      } catch (e) {}
      return desc.set.call(this, v);
    },
  });
})();
"""

READ_WRITERS_JS = "() => window.__rg_cookie_writers || {}"

ONETRUST_JS = r"""
() => {
  try {
    const d = window.OneTrust && OneTrust.GetDomainData && OneTrust.GetDomainData();
    if (!d || !d.Groups) return null;
    const out = {};
    for (const g of d.Groups) {
      const group = (g.GroupName || g.OptanonGroupId || '').toString();
      for (const c of (g.Cookies || [])) {
        if (c && c.Name && !(c.Name in out)) out[c.Name] = { group, host: c.Host || '', cmp: 'OneTrust' };
      }
      for (const h of (g.Hosts || [])) for (const c of (h.Cookies || [])) {
        if (c && c.Name && !(c.Name in out)) out[c.Name] = { group, host: c.Host || h.HostName || '', cmp: 'OneTrust' };
      }
    }
    return out;
  } catch (e) { return null; }
}
"""

# CMP group names -> our classes (the site's own categorisation)
_DECLARED = [
    (re.compile(r"strictly|necessary|απαραιτητ|αναγκαι|essential|required|technical|τεχνικ", re.I), "essential"),
    (re.compile(r"target|advertis|marketing|διαφημ|στοχευ|social|κοινωνικ", re.I), "tracking"),
    (re.compile(r"performance|analytic|statistic|στατιστικ|επιδοσ|αναλυ|measurement|μετρησ", re.I), "tracking"),
    (re.compile(r"functional|λειτουργικ|preference|προτιμησ|personali", re.I), "functional"),
]


def declared_class(group: str) -> str | None:
    import unicodedata
    g = "".join(c for c in unicodedata.normalize("NFD", group or "") if unicodedata.category(c) != "Mn")
    for rx, cls in _DECLARED:
        if rx.search(g):
            return cls
    return None


def install(context) -> None:
    """Hook document.cookie in every frame of the context (must run before any page script)."""
    try:
        context.add_init_script(COOKIE_WRITER_JS)
    except PWError:
        pass


def cookie_writers(page) -> dict[str, str]:
    """cookie name -> host of the script that wrote it from JavaScript, over all frames."""
    out: dict[str, str] = {}
    for frame in page.frames:
        try:
            for name, src in (frame_eval(frame, READ_WRITERS_JS) or {}).items():
                host = urlparse(src).hostname or ""
                if host and name not in out:
                    out[name] = host
        except PWError:
            continue
    return out


def cmp_declaration(page) -> dict[str, dict]:
    """cookie name -> {"group", "host", "cmp"} as declared by the site's CMP (OneTrust), else {}."""
    try:
        return page.evaluate(ONETRUST_JS) or {}
    except PWError:
        return {}

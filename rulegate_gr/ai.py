"""AI-transparency evidence collection (T1 chat widgets, T2 image provenance).

T1: find chat-like widgets in every frame (class/id/tag/aria hints, known
    vendor iframes) and check whether the text the visitor sees near the
    widget discloses that an AI / bot is on the other side (AI Act 50(1)).
T2: list visible <img> elements on the landing page, download the bytes
    and read C2PA / IPTC provenance; remember the human-visible labels
    (alt, title, aria-label, <figcaption>, nearby text) for the rule.
"""

from __future__ import annotations

from urllib.parse import urlparse

from playwright.sync_api import Error as PWError

from .frames import frame_eval

from .data import provenance
from .data.chatbots import match_vendor

# runs inside a frame; labels normalised (lower-case, no accents)
CHAT_JS = r"""
() => {
  const norm = s => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '')
                             .toLowerCase().replace(/\s+/g, ' ').trim();
  const HINT = /chat|messenger|livechat|chatbot|\bbot\b|assistant|βοηθος|συνομιλ/;
  const BOTTY = /chatbot|\bbot\b|assistant|βοηθος|dialogflow|df-messenger|watson|voiceflow|botpress|landbot/;
  const AI = /\bai\b|a\.i\.|artificial intelligence|τεχνητη νοημοσυν|τεχνητης νοημοσυνης|chatbot|\bbot\b|ρομποτ|virtual assistant|εικονικ[οη]ς? βοηθ|ψηφιακ[οη]ς? βοηθ|αυτοματοποιημεν|αυτοματ[οη]ς? βοηθ|automated/;
  const visible = el => {
    const r = el.getBoundingClientRect();
    if (r.width < 8 || r.height < 8) return false;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const s = getComputedStyle(e);
      // visibility is inherited but a child may set it back to visible (CSS 2.1 §11.2): only the element's own value counts
      if (s.display === 'none' || (e === el && s.visibility !== 'visible') || parseFloat(s.opacity) < 0.05) return false;
    }
    return true;
  };
  // "AI" in capitals inside a name (mAIgov): an implicit indication. Whether it is "obvious to a reasonably
  // well-informed person" (art. 50(1)) is a human call, so it is recorded and the rule does not FAIL on it.
  const IMPLICIT = /[A-Za-z]AI[A-Za-z]|[a-z]AI\b|\bAI[a-z]|aibot/;   // mAIgov, mAIBot, aibot.gov.gr
  const rawOf = el => [el.id, el.className && el.className.baseVal === undefined ? el.className : '',
                       el.getAttribute('aria-label'), el.getAttribute('title'), el.getAttribute('data-testid'),
                       el.getAttribute('src'), el.getAttribute('name'), (el.innerText || '').slice(0, 400)].filter(Boolean).join(' ');
  const hintOf = el => norm([el.tagName, el.id, el.className && el.className.baseVal === undefined ? el.className : '',
                             el.getAttribute('aria-label'), el.getAttribute('title'),
                             el.getAttribute('data-testid'), el.getAttribute('src')].filter(Boolean).join(' '));
  // label-only hint (aria-label/title) vs. structural hint (tag/id/class/testid/src): a news card whose
  // title is a headline ("AI chatbots και προσωπικά δεδομένα…", "συνομιλίες στο Πεκίνο…") is not a widget
  const structOf = el => norm([el.tagName, el.id, el.className && el.className.baseVal === undefined ? el.className : '',
                               el.getAttribute('data-testid'), el.getAttribute('src')].filter(Boolean).join(' '));
  const labelOf = el => norm([el.getAttribute('aria-label'), el.getAttribute('title')].filter(Boolean).join(' '));
  const CARD = /article|post|card|teaser|story|news|headline/;
  // every element, including those inside open shadow roots (some chatbots render there)
  const allEls = (root, out = []) => {
    for (const el of root.querySelectorAll('*')) {
      out.push(el);
      if (el.shadowRoot) allEls(el.shadowRoot, out);
    }
    return out;
  };
  const seenText = el => norm((el.innerText || '') + ' ' + (el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('title') || ''));

  // Media and text-level elements are never a chat widget, whatever their src/class says
  // (a news photo named chatgpt-logo.jpg is editorial content, not a widget).
  // ... and page structure (a <header class="...department-bot"> with a search box is not an open chatbot)
  const NOT_WIDGET = /^(img|picture|source|svg|video|audio|figure|figcaption|h[1-6]|p|em|strong|time|li|td|th|header|nav|footer|main|section|article|form|table|ul|ol)$/i;
  const EDITORIAL = /chat-?_?gpt|chatgpt|openai|\/(blog|news|article|wp-content)\//;
  const cands = [];
  for (const el of allEls(document)) {
    if (NOT_WIDGET.test(el.tagName)) continue;
    if (!visible(el)) continue;
    const h = hintOf(el);
    if (!HINT.test(h)) continue;
    if (el === document.body || el === document.documentElement) continue;
    const st = structOf(el);
    if (!HINT.test(st) && (labelOf(el).length > 60 || CARD.test(st))) continue;   // headline, not a launcher
    if ((el.innerText || '').length > 1500) continue;   // a chat widget does not contain the site's whole menu
    if (el.tagName === 'A' && /\/(blog|news|chat-gpt|chatgpt)/.test(el.getAttribute('href') || '')) continue;
    // hint only matched because of editorial/ChatGPT wording and nothing widget-like
    if (EDITORIAL.test(h) && !/widget|launcher|messenger|livechat|intercom|tawk|crisp|zendesk|drift|hubspot|tidio|botpress|dialogflow|landbot|voiceflow/.test(h)) continue;
    cands.push(el);
  }
  // keep outermost only
  const outer = cands.filter(el => !cands.some(o => o !== el && o.contains(el)));
  // Disclosure must sit at the widget: its own text, or an immediately adjacent
  // label. Never the whole parent: a position:fixed widget's parent is <body>/<main>,
  // and a page that merely mentions "chatbot" in an article is not a disclosure.
  const BLOCKY = /^(article|section|main|nav|header|footer|aside|ul|ol|table|form)$/i;
  const nearby = el => {
    const parts = [];
    for (const s of [el.previousElementSibling, el.nextElementSibling]) {
      if (!s || !visible(s) || BLOCKY.test(s.tagName)) continue;
      const t = norm(s.innerText);
      if (t.length <= 160) parts.push(t);   // caption-sized only, not an adjacent article
    }
    const p = el.parentElement;
    if (p && !/^(body|main|html)$/i.test(p.tagName)) {
      const t = norm(p.innerText);
      if (t.length <= 300) parts.push(t);   // a small wrapper (e.g. widget + caption)
    }
    return parts.join(' ');
  };
  // an OPEN conversation UI = the visitor can type right now (input/textarea/contenteditable visible)
  const isOpen = el => [...el.querySelectorAll('input:not([type=hidden]), textarea, [contenteditable=true]')].some(visible);
  return outer.slice(0, 5).map(el => {
    const own = seenText(el).slice(0, 400);
    const around = nearby(el);
    const h = hintOf(el);
    return {
      tag: el.tagName.toLowerCase(),
      hint: h.slice(0, 120),
      text: own,
      botty: BOTTY.test(h),
      disclosed: AI.test(own) || AI.test(around),   // only what the visitor can see/hear
      implicit: IMPLICIT.test(rawOf(el)),
      open: el.tagName === 'IFRAME' ? false : isOpen(el),  // iframes: decided once their text is read
      is_iframe: el.tagName === 'IFRAME',
      src: el.tagName === 'IFRAME' ? (el.getAttribute('src') || '') : '',
    };
  });
}
"""

FRAME_TEXT_JS = r"""
() => {
  const norm = s => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
  const AI = /\bai\b|a\.i\.|artificial intelligence|τεχνητη νοημοσυν|τεχνητης νοημοσυνης|chatbot|\bbot\b|ρομποτ|virtual assistant|εικονικ[οη]ς? βοηθ|ψηφιακ[οη]ς? βοηθ|αυτοματοποιημεν|automated/;
  const t = norm(document.body ? document.body.innerText : '');
  const raw = (document.title || '') + ' ' + (document.body ? document.body.innerText.slice(0, 600) : '');
  const open = !!document.querySelector('input:not([type=hidden]), textarea, [contenteditable=true]');
  return { text: t.slice(0, 400), disclosed: AI.test(t), implicit: /[A-Za-z]AI[A-Za-z]|[a-z]AI\b|\bAI[a-z]|aibot/.test(raw + ' ' + location.hostname), open };
}
"""


def _same_url(src: str, frame_url: str) -> bool:
    """The iframe's src as written vs. the URL the browser reports for the frame
    ('https://x.gr?lang=el' is reported as 'https://x.gr/?lang=el')."""
    a, b = urlparse(src), urlparse(frame_url)
    if not a.hostname or a.hostname != b.hostname:
        return False
    return (a.path.rstrip("/") or "/") == (b.path.rstrip("/") or "/") and a.query == b.query

IMAGES_JS = r"""
(limit) => {
  const norm = s => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
  const out = [];
  for (const img of document.querySelectorAll('img[src]')) {
    const r = img.getBoundingClientRect();
    if (r.width < 50 || r.height < 50) continue;
    const src = img.currentSrc || img.src;
    if (!/^https?:/.test(src) || /\.svg(\?|$)/i.test(src)) continue;
    const fig = img.closest('figure');
    const cap = fig ? fig.querySelector('figcaption') : null;
    // A label must be *at* the image: alt/title/aria, its <figcaption>, or a small
    // wrapper's text. Not the whole <main>/<body>: an article that mentions "AI"
    // elsewhere does not label this picture.
    const p = img.parentElement;
    const wrapper = (p && !/^(body|main|html|article|section)$/i.test(p.tagName) && (p.innerText || '').length <= 300)
                    ? p.innerText : '';
    // caption-like neighbours only (a body <p> next to an image is article text, not a label)
    const sib = [img.previousElementSibling, img.nextElementSibling]
                  .filter(s => s && /^(figcaption|small|span|em|cite)$/i.test(s.tagName) && (s.innerText || '').length <= 160)
                  .map(s => s.innerText).join(' ');
    const labels = [img.alt, img.title, img.getAttribute('aria-label'),
                    cap ? cap.innerText : '', wrapper, sib].filter(Boolean).map(norm).join(' | ');
    out.push({ src, alt: img.alt || '', labels: labels.slice(0, 600),
               width: Math.round(r.width), height: Math.round(r.height) });
    if (out.length >= limit) break;
  }
  return out;
}
"""

AI_LABEL = (
    r"\bai\b|a\.i\.|artificial intelligence|τεχνητ[ηή]ς? νοημοσ|ai[- ]generated|generated|"
    r"δημιουργηθηκε (με|απο)|παραχθηκε|παραγωγ[ηή] (με|απο)|synthetic|συνθετικ|"
    r"midjourney|dall[- ]?e|stable diffusion|firefly|sora|imagen"
)


def detect_chat(page, requests: list[dict]) -> dict:
    """-> {"widgets": [...], "vendors": [{"vendor","kind","url"}], "frames_disclosed": bool}"""
    widgets: list[dict] = []
    for frame in page.frames:
        try:
            found = frame_eval(frame, CHAT_JS)
        except PWError:
            continue
        for w in (found or []):
            w["frame_url"] = frame.url
            w["in_iframe"] = frame != page.main_frame
            widgets.append(w)

    # chat widgets usually live in their own iframe: read what the visitor sees there
    frames_disclosed = False
    for frame in page.frames:
        if frame == page.main_frame:
            continue
        if not (match_vendor(frame.url) or any(w["is_iframe"] and w["src"] and _same_url(w["src"], frame.url) for w in widgets)
                or any(k in frame.url.lower() for k in ("chat", "bot", "assistant", "messenger"))):
            continue
        try:
            info = frame_eval(frame, FRAME_TEXT_JS)
        except PWError:
            continue
        if not info:
            continue
        if info["disclosed"]:
            frames_disclosed = True
        for w in widgets:
            if w["is_iframe"] and w["src"] and _same_url(w["src"], frame.url):
                w["disclosed"] = w["disclosed"] or info["disclosed"]
                w["implicit"] = w.get("implicit") or info.get("implicit", False)
                w["open"] = w["open"] or info["open"]
                w["text"] = (w["text"] + " | " + info["text"]).strip(" |")

    vendors: list[dict] = []
    seen: set[str] = set()
    for req in requests:
        m = match_vendor(req["url"])
        if m and m[0] not in seen:
            seen.add(m[0])
            vendors.append({"vendor": m[0], "kind": m[1], "url": req["url"][:200]})
    return {"widgets": widgets, "vendors": vendors, "frames_disclosed": frames_disclosed}


def collect_images(page, limit: int = 25, max_bytes: int = 5_000_000) -> list[dict]:
    """Visible images with their bytes inspected for provenance."""
    try:
        imgs = page.main_frame.evaluate(IMAGES_JS, limit)
    except PWError:
        return []
    out: list[dict] = []
    for im in (imgs or []):
        info = {"error": None}
        try:
            resp = page.request.get(im["src"], timeout=10000, max_redirects=3)
            data = resp.body() if resp.ok else b""
            if len(data) > max_bytes:
                data = data[:max_bytes]
            info.update(provenance.inspect(data) if data else {"format": "unknown", "c2pa": False,
                                                                 "xmp": False, "digital_source_type": None,
                                                                 "ai": False})
            info["bytes"] = len(data)
        except PWError as e:
            info.update({"format": "unknown", "c2pa": False, "xmp": False, "digital_source_type": None,
                         "ai": False, "bytes": 0, "error": str(e).splitlines()[0]})
        out.append({**im, **info, "host": urlparse(im["src"]).hostname or ""})
    return out

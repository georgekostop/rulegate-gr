"""Consent banner detection (used by P4: find and click the reject button).

Strategy: start from visible, clickable elements whose label looks like a
consent choice (accept / reject / settings), climb to the nearest ancestor
whose text mentions cookies/consent: that ancestor is the banner. Then
classify every visible clickable element inside the banner.

"First layer" = what is visible right now, without clicking anything.
A reject button hidden inside a settings panel is not a first-layer reject.
reveal() opens the settings layer afterwards and, if a reject lives there, hands
it back so the scanner can still click it (2 clicks) and run P4 on the refusal.

For every button we also record its visual weight (own background, effective
background, text colour, font weight, border); kept in meta.banner for review packs (the P3 rule was dropped), a reject that is
styled as a ghost link next to a solid accept button.

Handles: Greek + English, upper/lower case, with/without accents,
open shadow DOM, and iframes (each frame is scanned).
Not handled: closed shadow roots, canvas-rendered banners, image-only buttons.
"""

from __future__ import annotations

from playwright.sync_api import Error as PWError

from .frames import frame_eval

# Patterns run on labels that are lower-cased and stripped of accents.
DETECT_JS = r"""
() => {
  const norm = s => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '')
                             .toLowerCase().replace(/\s+/g, ' ').trim();
  const KW = /cookie|consent|gdpr|privacy|tracking|συναινεσ|συγκαταθεσ|απορρητ|ιδιωτικοτητ|προσωπικ/;
  const REJECT = /(^|[^a-z])(reject|decline|deny|refuse|disagree)|only (necessary|essential|required)|(necessary|essential|required) only|continue without|απορριψ|απορριπτ|αρνουμαι|αρνηση|διαφων|δε(ν)? (αποδεχομαι|συμφωνω|δεχομαι|επιτρεπω|συγκατατιθεμαι|θελω)|δε(ν)? συγκατατ|(^|\s)οχι(\s|,|$)|^(τα )?(απολυτως |αυστηρως )?(απαραιτητα|αναγκαια)( cookies)?$|^(strictly )?(necessary|essential)( cookies)? ?(only)?$|χωρις αποδοχη|without accepting|do(n't| not) (accept|agree|consent)|μονο (τα |των |τις )?(απολυτως |αυστηρως )?(υποχρεωτικ|απαραιτητ|αναγκαι|τεχνικ|βασικ)|(υποχρεωτικ|απαραιτητ|αναγκαι)\S*( cookies)? μονο|^αποδοχη (μονο )?(των |τα |τις )?(απολυτως |αυστηρως )?(υποχρεωτικ|απαραιτητ|αναγκαι|τεχνικ|βασικ)\S*( cookies)?$|^accept (only )?(the )?(strictly )?(necessary|essential|required|mandatory)( cookies)?( only)?$|only (the )?(strictly )?mandatory|mandatory( cookies)? only/;
  const ACCEPT = /(^|[^a-z])(accept|agree|allow)|^got it|^ok\b|^okay|^understood|^i understand|αποδοχ|αποδεχ|συμφωνω|συναιν|συγκατατ|συγκαταθ|δεχομαι|επιτρεπ|^ενταξει|^το καταλαβα|^καταλαβα|^κατανοητο/;
  const SETTINGS = /settings|preferences|customi[sz]e|manage|options|more info|learn more|ρυθμισ|προτιμησ|διαχειρισ|επιλογ|περισσοτερ|προσαρμογ/;
  const CLICKABLE = 'button, a, [role=button], input[type=button], input[type=submit]';
  const TRANSPARENT = c => !c || c === 'transparent' || c === 'rgba(0, 0, 0, 0)';

  const parentOf = e => e.parentElement || (e.getRootNode() && e.getRootNode().host) || null;
  const visible = el => {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    for (let e = el; e && e.nodeType === 1; e = parentOf(e)) {
      const s = getComputedStyle(e);
      // visibility is inherited but a child may set it back to visible (CSS 2.1 §11.2): only the element's own value counts
      if (s.display === 'none' || (e === el && s.visibility !== 'visible') || parseFloat(s.opacity) < 0.05) return false;
    }
    return true;
  };
  const labelOf = el => norm(el.innerText || el.value || el.getAttribute('aria-label') || el.title || '');
  const classify = l => !l || l.length > 60 || /[«»“”"]|[.:;!?]\s/.test(l) || l.split(' ').length > 8 ? null
                      : REJECT.test(l) ? 'reject' : ACCEPT.test(l) ? 'accept'
                      : SETTINGS.test(l) ? 'settings' : null;
  const walk = (root, out) => {
    for (const el of root.querySelectorAll('*')) { out.push(el); if (el.shadowRoot) walk(el.shadowRoot, out); }
    return out;
  };
  const textOf = el => norm(el.innerText || (el.shadowRoot ? el.shadowRoot.textContent : el.textContent));
  const effectiveBg = el => {
    let e = el, bg = getComputedStyle(el).backgroundColor;
    while (TRANSPARENT(bg) && (e = parentOf(e)) && e.nodeType === 1) bg = getComputedStyle(e).backgroundColor;
    return TRANSPARENT(bg) ? 'rgb(255, 255, 255)' : bg;
  };

  // 1. candidate choice buttons -> nearest ancestor that talks about cookies
  const run = (window.__rulegate_run = (window.__rulegate_run || 0) + 1);
  const banners = new Map();
  for (const el of walk(document, [])) {
    if (!el.matches(CLICKABLE) || !visible(el) || !classify(labelOf(el))) continue;
    // τίτλοι/μενού/άρθρα δεν είναι κουμπιά συναίνεσης, εκτός αν το <article>/<nav> είναι το ίδιο το banner
    // (σύντομο κείμενο που μιλά για cookies/συναίνεση, π.χ. <article> με «Συμφωνώ» / «Δε συμφωνώ»)
    const box = el.closest('h1,h2,h3,h4,h5,h6,article,nav');
    if (box && !(box.matches('article,nav') && textOf(box).length < 1500 && KW.test(textOf(box)))) continue;
    let c = parentOf(el);
    for (let i = 0; c && i < 10; i++, c = parentOf(c)) {
      if (c === document.body || c === document.documentElement) { c = null; break; }
      const t = textOf(c);
      if (t.length > 4000) { c = null; break; }
      if (KW.test(t)) break;
    }
    if (c && !banners.has(c)) banners.set(c, true);
  }

  // 2. classify every visible clickable inside each banner (shadow-aware)
  const result = [];
  let b = 0;
  for (const banner of banners.keys()) {
    const btns = [];
    for (const el of walk(banner, [])) {
      if (!el.matches(CLICKABLE) || !visible(el)) continue;
      const label = labelOf(el), role = classify(label);
      if (!role) continue;
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      // one element, one id per run: a nested panel can be listed as its own banner too
      const prev = el.getAttribute('data-rulegate');
      const id = (prev && prev.startsWith(`r${run}b`)) ? prev : `r${run}b${b}-${btns.length}`;
      el.setAttribute('data-rulegate', id);
      btns.push({ id, role, label: label.slice(0, 60), tag: el.tagName.toLowerCase(),
                  area: Math.round(r.width * r.height),
                  font_px: parseFloat(cs.fontSize),
                  color: cs.color, bg: cs.backgroundColor, bg_effective: effectiveBg(el),
                  own_bg: !TRANSPARENT(cs.backgroundColor),
                  bold: parseInt(cs.fontWeight, 10) >= 600,
                  border: cs.borderStyle !== 'none' && parseFloat(cs.borderWidth) > 0 });
    }
    banner.setAttribute('data-rulegate-banner', `r${run}b${b}`);
    result.push({ id: `r${run}b${b}`, text: textOf(banner).slice(0, 160), buttons: btns });
    b++;
  }
  return result;
}
"""


def detect(page) -> dict:
    """Scan all frames. Returns the best banner (most choice buttons) or found=False."""
    best = None
    for frame in page.frames:
        try:
            banners = frame_eval(frame, DETECT_JS)
        except PWError:
            continue  # detached / navigating frame
        for b in (banners or []):   # evaluate may return None (page tampered with serialisation)
            # a footer link like "Ρυθμίσεις cookies" alone is not a consent banner
            if not any(x["role"] in ("accept", "reject") for x in b["buttons"]):
                continue
            score = len({x["role"] for x in b["buttons"]}) * 10 + len(b["buttons"])
            if best is None or score > best["score"]:
                best = {**b, "score": score, "frame_url": frame.url,
                        "in_iframe": frame != page.main_frame, "_frame": frame}
    if best is None:
        return {"found": False}
    best["found"] = True
    return best


def first(banner: dict, role: str) -> dict | None:
    return next((x for x in banner.get("buttons", []) if x["role"] == role), None)


def click(banner: dict, button: dict) -> str | None:
    """Click a detected button. Returns None on success, error text otherwise."""
    loc = banner["_frame"].locator(f'[data-rulegate="{button["id"]}"]').first
    try:
        loc.click(timeout=5000)
        return None
    except PWError as e:
        try:  # obscured / animated: fall back to a DOM click
            loc.evaluate("e => e.click()", timeout=3000)
            return None
        except PWError:
            return str(e).splitlines()[0]


def reveal(page, banner: dict, settings: dict) -> dict:
    """Open the settings layer and look for a reject there (2nd layer).
    -> {"opened": bool, "reject": bool, "buttons": [(role, label)], "error": str|None}"""
    err = click(banner, settings)
    if err:
        return {"opened": False, "reject": False, "buttons": [], "error": err}
    page.wait_for_timeout(800)
    buttons, reject_btn, reject_frame = [], None, None
    try:
        for frame in page.frames:
            try:
                layers = frame_eval(frame, DETECT_JS)
            except PWError:
                continue
            seen_ids: set[str] = set()
            for layer in (layers or []):
                for x in layer["buttons"]:
                    if x["id"] in seen_ids:
                        continue
                    seen_ids.add(x["id"])
                    buttons.append((x["role"], x["label"]))
                    if x["role"] == "reject" and reject_btn is None:
                        reject_btn, reject_frame = x, frame
    except PWError as e:
        return {"opened": True, "reject": False, "buttons": [], "error": str(e).splitlines()[0]}
    # "_frame" / "_reject" let the scanner click the second-layer reject with click(); public() drops them
    return {"opened": True, "reject": reject_btn is not None, "buttons": buttons, "error": None,
            "_frame": reject_frame, "_reject": reject_btn}


def public(banner: dict) -> dict:
    """Banner info without the live frame handle (safe to serialise)."""
    return {k: v for k, v in banner.items() if not k.startswith("_")}

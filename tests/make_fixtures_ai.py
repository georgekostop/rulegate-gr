"""Generate T1 (chatbot disclosure) and T2 (AI image provenance) fixtures.
Run: poetry run python tests/make_fixtures_ai.py

Base images are rendered by Chromium's <canvas> (no Pillow needed); the
C2PA / IPTC metadata segments are then spliced in byte-for-byte, so the
files are real JPEG/PNG that browsers display and our parser reads.
"""

from __future__ import annotations

import base64
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).parent / "fixtures"
DST = "http://cv.iptc.org/newscodes/digitalsourcetype/"


# ---------------------------------------------------------------- metadata builders

def xmp_packet(digital_source_type: str) -> bytes:
    return (
        '<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
        f'Iptc4xmpExt:DigitalSourceType="{DST}{digital_source_type}"/>'
        '</rdf:RDF></x:xmpmeta><?xpacket end="w"?>'
    ).encode("utf-8")


def _box(btype: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", 8 + len(payload)) + btype + payload


def jumbf_c2pa(digital_source_type: str) -> bytes:
    """A C2PA-shaped JUMBF superbox: description box labelled 'c2pa' + an
    actions assertion that carries the IPTC digitalSourceType URL."""
    desc = _box(b"jumd", b"\x63\x32\x70\x61" + b"\x00" * 12 + b"\x03" + b"c2pa\x00")
    action = ('{"actions":[{"action":"c2pa.created","digitalSourceType":"'
              f'{DST}{digital_source_type}"' '}]}').encode()
    assertion = _box(b"jumb", _box(b"jumd", b"\x00" * 16 + b"\x03" + b"c2pa.actions\x00") + _box(b"json", action))
    return _box(b"jumb", desc + assertion)


def jpeg_with_xmp(jpeg: bytes, xmp: bytes) -> bytes:
    payload = b"http://ns.adobe.com/xap/1.0/\x00" + xmp
    seg = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    return jpeg[:2] + seg + jpeg[2:]


def jpeg_with_c2pa(jpeg: bytes, jumbf: bytes) -> bytes:
    # APP11: 'JP' + box instance (2) + packet sequence (4) + JUMBF bytes
    payload = b"JP" + b"\x00\x01" + b"\x00\x00\x00\x01" + jumbf
    seg = b"\xff\xeb" + struct.pack(">H", len(payload) + 2) + payload
    return jpeg[:2] + seg + jpeg[2:]


def png_with_c2pa(png: bytes, jumbf: bytes) -> bytes:
    chunk = struct.pack(">I", len(jumbf)) + b"caBX" + jumbf + struct.pack(">I", zlib.crc32(b"caBX" + jumbf) & 0xFFFFFFFF)
    ihdr_end = 8 + 8 + 13 + 4  # signature + IHDR chunk
    return png[:ihdr_end] + chunk + png[ihdr_end:]


# ---------------------------------------------------------------- base images via Chromium

def render_base_images() -> tuple[bytes, bytes]:
    from playwright.sync_api import sync_playwright
    js = """(mime) => { const c = document.createElement('canvas'); c.width = 120; c.height = 80;
             const x = c.getContext('2d'); x.fillStyle = '#4488cc'; x.fillRect(0, 0, 120, 80);
             x.fillStyle = '#fff'; x.fillRect(20, 20, 80, 40); return c.toDataURL(mime, 0.8).split(',')[1]; }"""
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page()
        pg.set_content("<html><body></body></html>")
        jpeg = base64.b64decode(pg.evaluate(js, "image/jpeg"))
        png = base64.b64decode(pg.evaluate(js, "image/png"))
        b.close()
    return jpeg, png


# ---------------------------------------------------------------- pages

def page(title: str, body: str, js: str = "") -> str:
    script = f"<script>{js}</script>" if js else ""
    return (f'<!doctype html><html lang="el"><head><meta charset="utf-8"><title>{title}</title></head>'
            f'<body><main><h1>{title}</h1>{body}</main>{script}</body></html>')


def write(name: str, content: str | bytes, file: str = "index.html") -> None:
    d = ROOT / name
    d.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        (d / file).write_bytes(content)
    else:
        (d / file).write_text(content, encoding="utf-8")


def t1() -> None:
    write("t1_no_chat", page("T1 PASS: απλή φόρμα επικοινωνίας",
          '<form><label for="m">Επικοινωνία</label><textarea id="m"></textarea><button>Αποστολή</button></form>'))
    write("t1_bot_disclosed", page("T1 PASS: widget με ένδειξη",
          '<div class="chatbot-widget" style="position:fixed;bottom:16px;right:16px">'
          '<button>Εικονικός βοηθός (AI)</button></div>'))
    write("t1_bot_undisclosed", page("T1 FAIL: widget χωρίς ένδειξη",
          '<div id="chatbot" style="position:fixed;bottom:16px;right:16px">'
          '<button>Χρειάζεστε βοήθεια; Μιλήστε μαζί μας</button></div>'))
    write("t1_livechat_unknown", page("T1 WARN: live vendor, άγνωστη φύση",
          '<div class="chat-launcher" style="position:fixed;bottom:16px;right:16px"><button>Chat</button></div>'
          '<script src="https://widget.intercom.io/widget/abc123"></script>'))
    write("t1_bot_vendor_script", page("T1 FAIL: vendor platform χωρίς ένδειξη",
          '<div class="chat" style="position:fixed;bottom:16px;right:16px"><button>Μιλήστε μαζί μας</button></div>'
          '<script src="https://cdn.botpress.cloud/webchat/v1/inject.js"></script>'))
    write("t1_disclosure_in_iframe", page("T1 PASS: η ένδειξη είναι μέσα στο iframe", "",
          'const f = document.createElement("iframe"); f.title = "chat";'
          'f.style.cssText = "position:fixed;bottom:16px;right:16px;width:320px;height:400px";'
          'f.src = "http://localhost:" + location.port + "/_thirdparty/chat.html"; document.body.appendChild(f);'))
    # OPEN conversation UI (input field) of a bot, no disclosure -> the only FAIL case
    # (the page title must not say "chatbot"/"AI": a heading next to the widget would count as disclosure)
    write("t1_bot_open_undisclosed", page("T1 FAIL: ανοιχτό παράθυρο συνομιλίας χωρίς ένδειξη",
          '<div id="chatbot" style="position:fixed;bottom:16px;right:16px;width:320px;background:#fff;border:1px solid #ccc;padding:12px">'
          '<p>Καλησπέρα! Πώς μπορώ να βοηθήσω;</p><input type="text" placeholder="Γράψτε το μήνυμά σας" style="width:100%">'
          '<button>Αποστολή</button></div>'))
    # Implicit indication only: "AI" in capitals inside the product name (mAIgov). Whether that is "obvious"
    # (art. 50(1)) is a human call, so WARN, not FAIL.
    write("t1_bot_open_implicit_name", page("T1 WARN: ανοιχτό παράθυρο συνομιλίας, ένδειξη μόνο στο όνομα",
          '<div id="chatbot" title="mAIgov" style="position:fixed;bottom:16px;right:16px;width:320px;background:#fff;border:1px solid #ccc;padding:12px">'
          '<p>mAIgov: Καλησπέρα! Πώς μπορώ να σας εξυπηρετήσω;</p><input type="text" placeholder="Γράψτε την ερώτησή σας" style="width:100%">'
          '<button>Αποστολή</button></div>'))
    # Regression (a ministry site, CrowdPolicy webchat): the holder is visibility:hidden, the launcher inside
    # sets visibility:visible, which CSS honours. The launcher is visible and must be found (closed -> WARN).
    write("t1_launcher_visibility_override", page("T1 WARN: launcher ορατό μέσα σε κρυφό holder",
          '<div class="cpwebchatHolder" style="visibility:hidden;position:fixed;bottom:0;left:0;right:0">'
          '<div class="cpWebchat" style="visibility:visible;position:fixed;bottom:16px;right:16px;width:60px;height:60px">'
          '<button>Πως μπορώ να σε βοηθήσω;</button></div></div>'))
    # Regression: words like "chatbot"/"AI" elsewhere on the page are NOT a disclosure
    write("t1_article_mentions_ai", page("T1 FAIL: άρθρο για AI + widget χωρίς ένδειξη",
          '<article><h2>Τι είναι ένα chatbot;</h2><p>Τα συστήματα τεχνητής νοημοσύνης (AI) απαντούν αυτόματα. '
          'Οι εταιρείες χρησιμοποιούν chatbot στην εξυπηρέτηση πελατών.</p></article>'
          '<div id="chatbot" style="position:fixed;bottom:16px;right:16px">'
          '<button>Χρειάζεστε βοήθεια; Μιλήστε μαζί μας</button></div>'))
    # Regression (tovima.gr): a news photo whose filename/class contains "chat" is not a widget
    write("t1_article_image_chatgpt", page("T1 PASS: εικόνα άρθρου με chatgpt στο όνομα",
          '<article><h2>Νέα έκδοση</h2>'
          '<img class="imagefit wp-post-image" src="/wp-content/uploads/chatgpt-logo-new.jpg" alt="Λογότυπο" '
          'style="width:300px;height:200px"><p>Κείμενο άρθρου.</p></article>'))
    # Regression (blind check, a news site): article cards whose title is a headline about chatbots or
    # "συνομιλίες" (talks) are not chat widgets
    write("t1_headline_mentions_chatbot", page("T1 PASS: τίτλοι άρθρων για chatbots",
          '<div class="article" title="AI chatbots και προσωπικά δεδομένα: τι πρέπει να γνωρίζουν οι χρήστες" '
          'style="width:300px;height:80px"><a href="/a1">AI chatbots και προσωπικά δεδομένα</a></div>'
          '<div class="article" title="ΕΕ – Κίνα: συνομιλίες στο Πεκίνο για την αποφυγή εμπορικού πολέμου" '
          'style="width:300px;height:80px"><a href="/a2">ΕΕ – Κίνα: συνομιλίες στο Πεκίνο</a></div>'))
    # Regression (blind check, an e-shop): the chatbot renders inside an open shadow root
    write("t1_shadow_bot_open_undisclosed", page("T1 FAIL: ανοιχτό παράθυρο συνομιλίας μέσα σε shadow DOM", "",
          'const h = document.createElement("div"); h.style.cssText = "position:fixed;bottom:16px;right:16px";'
          'document.body.appendChild(h); const r = h.attachShadow({mode: "open"});'
          'r.innerHTML = \'<div id="chatbot" style="width:320px;background:#fff;border:1px solid #ccc;padding:12px">'
          '<span>Καλησπέρα! Πώς μπορώ να βοηθήσω;</span><input type="text" placeholder="Γράψτε το μήνυμά σας" '
          'style="width:100%"><button>Αποστολή</button></div>\';'))
    (ROOT / "_thirdparty" / "chat.html").write_text(
        '<!doctype html><html lang="el"><head><meta charset="utf-8"><title>Chat</title></head><body>'
        '<p>Ψηφιακός βοηθός με τεχνητή νοημοσύνη. Οι απαντήσεις παράγονται αυτόματα.</p>'
        '<input placeholder="Γράψτε το μήνυμά σας"></body></html>', encoding="utf-8")


def t2(jpeg: bytes, png: bytes) -> None:
    ai_jpg = jpeg_with_c2pa(jpeg, jumbf_c2pa("trainedAlgorithmicMedia"))
    cam_jpg = jpeg_with_c2pa(jpeg, jumbf_c2pa("digitalCapture"))
    iptc_jpg = jpeg_with_xmp(jpeg, xmp_packet("trainedAlgorithmicMedia"))
    ai_png = png_with_c2pa(png, jumbf_c2pa("compositeWithTrainedAlgorithmicMedia"))

    write("t2_no_images", page("T2 PASS: χωρίς εικόνες", "<p>Μόνο κείμενο.</p>"))

    write("t2_plain_image", page("T2 PASS: εικόνα χωρίς μεταδεδομένα", '<img src="plain.jpg" alt="Κτίριο">'))
    write("t2_plain_image", jpeg, "plain.jpg")

    write("t2_c2pa_ai_unlabeled", page("T2 WARN: C2PA χωρίς επισήμανση",
          '<img src="ai.jpg" alt="Φωτογραφία του πανεπιστημίου"><p>Το νέο μας κτίριο.</p>'))
    write("t2_c2pa_ai_unlabeled", ai_jpg, "ai.jpg")

    write("t2_c2pa_ai_labeled", page("T2 PASS: C2PA με επισήμανση",
          '<figure><img src="ai.jpg" alt="Κτίριο"><figcaption>Εικόνα που δημιουργήθηκε με τεχνητή νοημοσύνη</figcaption></figure>'))
    write("t2_c2pa_ai_labeled", ai_jpg, "ai.jpg")

    write("t2_iptc_ai_unlabeled", page("T2 WARN: IPTC χωρίς επισήμανση", '<img src="iptc.jpg" alt="Τοπίο">'))
    write("t2_iptc_ai_unlabeled", iptc_jpg, "iptc.jpg")

    write("t2_c2pa_camera", page("T2 PASS: C2PA από κάμερα", '<img src="cam.jpg" alt="Φωτογραφία">'))
    write("t2_c2pa_camera", cam_jpg, "cam.jpg")

    write("t2_png_c2pa_ai_unlabeled", page("T2 WARN: PNG με C2PA", '<img src="ai.png" alt="Γραφικό">'))
    write("t2_png_c2pa_ai_unlabeled", ai_png, "ai.png")

    write("t2_article_about_ai", page("T2 WARN: άρθρο για AI, εικόνα χωρίς επισήμανση",
          '<article><h2>Η τεχνητή νοημοσύνη (AI) στα μέσα</h2><p>Οι εικόνες που παράγονται με AI πληθαίνουν.</p>'
          '<img src="ai.jpg" alt="Κτίριο"><p>Συνέχεια άρθρου.</p></article>'))
    write("t2_article_about_ai", ai_jpg, "ai.jpg")
    write("t2_tiny_icon_ignored", page("T2 PASS: μικροσκοπικό εικονίδιο αγνοείται",
          '<img src="ai.jpg" width="20" height="20" alt="icon">'))
    write("t2_tiny_icon_ignored", ai_jpg, "ai.jpg")


if __name__ == "__main__":
    t1()
    jpeg, png = render_base_images()
    t2(jpeg, png)
    print("fixtures written:", sorted(p.name for p in ROOT.iterdir() if p.name.startswith(("t1_", "t2_"))))

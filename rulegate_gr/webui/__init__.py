"""RuleGate GR desktop UI: a local web app (stdlib HTTP server + one HTML page) shown in an app window.

The page (index.html, offline, no CDN) talks to a JSON API on 127.0.0.1 guarded by a random token, so other
web pages in the user's browser cannot start scans. The window is Edge/Chrome in --app mode (or the Playwright
Chromium, or the default browser as a last resort). The server exits when the window is closed.

Same engine as the CLI: scan() from rulegate_gr.scanner. Reports go to ~/Documents/RuleGateGR/.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).parent
DEMO = HERE.parent / "data" / "demo"
GUIDE = HERE.parent / "data" / "guide"   # user guide (static, no secrets): served without the token
GUIDE_TYPES = {".html": "text/html; charset=utf-8", ".png": "image/png"}
HEARTBEAT_TIMEOUT = 180   # s without a ping (background windows throttle timers to 1/min)
BYE_GRACE = 5             # s after the window says goodbye (a reload pings again within this)
MAX_SECONDS = 300
NET_ERRORS = {
    "ERR_NAME_NOT_RESOLVED": "Ο ιστότοπος δεν βρέθηκε: το domain δεν υπάρχει ή δεν υπάρχει σύνδεση στο internet.",
    "ERR_INTERNET_DISCONNECTED": "Δεν υπάρχει σύνδεση στο internet.",
    "ERR_CONNECTION_REFUSED": "Ο server αρνήθηκε τη σύνδεση (ο ιστότοπος είναι εκτός λειτουργίας;).",
    "ERR_CONNECTION_TIMED_OUT": "Ο server δεν απάντησε εγκαίρως.",
    "ERR_TIMED_OUT": "Ο server δεν απάντησε εγκαίρως.",
    "ERR_CONNECTION_RESET": "Η σύνδεση διακόπηκε από τον server.",
    "ERR_CERT": "Πρόβλημα με το πιστοποιητικό HTTPS του ιστοτόπου.",
    "ERR_SSL": "Πρόβλημα με τη σύνδεση HTTPS του ιστοτόπου.",
    "ERR_TOO_MANY_REDIRECTS": "Ο ιστότοπος κάνει ατέρμονες ανακατευθύνσεις.",
    "ERR_ADDRESS_UNREACHABLE": "Η διεύθυνση δεν είναι προσβάσιμη από αυτό το δίκτυο.",
}


def _now() -> float:
    return time.monotonic()


class Engine:
    """One scan at a time; the state is polled by the page."""

    def __init__(self):
        self.lock = threading.Lock()
        self.running = False
        self.started = 0.0
        self.target = ""
        self.result: dict | None = None
        self.error: dict | None = None
        self.seq = 0               # increments on every finished scan, so the page knows when to redraw
        self.installing = False
        self.install_log = ""
        self.install_rc: int | None = None

    # -- scan
    def start(self, req: dict) -> tuple[bool, str]:
        from . import _targets
        try:
            target, serve_dir, cfg_path, label = _targets.resolve(req)
        except ValueError as e:
            return False, str(e)
        from ..gui import chromium_installed
        if not chromium_installed():
            return False, "Το Chromium δεν είναι εγκατεστημένο. Πάτα «Εγκατάσταση Chromium»."
        with self.lock:
            if self.running:
                return False, "Τρέχει ήδη ένας έλεγχος."
            if self.installing:
                return False, "Περίμενε να τελειώσει η εγκατάσταση του Chromium."
            self.running, self.started, self.target, self.error = True, _now(), label, None
        opts = dict(pages=_int(req.get("pages"), 1, 1, 50), settle=_int(req.get("settle"), 3000, 0, 20000),
                    mobile=bool(req.get("mobile")), subs=bool(req.get("subs")),
                    scope=req.get("scope") if req.get("scope") in ("public", "eaa", "none") else None,
                    anon=bool(req.get("anon")) and req.get("kind") == "url", anon_type=str(req.get("anon_type") or ""))
        if req.get("kind") == "demo":   # the test site is an e-shop: declared here, no rulegate.yml
            opts["scope"] = _targets.DEMO_SCENARIOS.get(req.get("demo"), _targets.DEMO_SCENARIOS["before"])[1]
        threading.Thread(target=self._run, args=(target, serve_dir, cfg_path, opts), daemon=True).start()
        return True, ""

    def _run(self, target, serve_dir, cfg_path, opts):
        from .. import config as cfgmod
        from ..gui import reports_dir, slug
        from ..report_html import render
        from ..scanner import scan
        from ..serve import LocalSite
        t0 = _now()
        try:
            cfg = cfgmod.load(cfg_path) if cfg_path else cfgmod.Config()
            if opts.get("scope"):  # the owner's choice in the form
                cfg.a11y_scope = opts["scope"]
            kw = dict(settle_ms=opts["settle"], max_pages=opts["pages"], mobile=opts["mobile"],
                      include_subdomains=opts["subs"], config=cfg, max_seconds=MAX_SECONDS,
                      observe_ms=0 if serve_dir else 15000)
            if serve_dir:
                with LocalSite(serve_dir) as base:
                    rep = scan(base + "/", **kw)
            else:
                rep = scan(target, **kw)
            label = self.target
            if opts.get("anon"):   # the report, its file name and the history never name the site
                from ..anonymize import Anonymizer, anonymize, label_for, site_type
                kind = opts.get("anon_type", "").strip() or site_type(rep.meta.get("scope"))
                a = Anonymizer(rep.final_url or rep.url, label_for(kind))
                label = a.text(label or "")
                anonymize(rep, a.label)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            name = f"{slug(rep.final_url) if not serve_dir else 'local_' + slug('http://' + Path(serve_dir).name)}_{stamp}"
            out = reports_dir()
            d = rep.to_dict()
            d["ui"] = {"label": label, "seconds": round(_now() - t0, 1), "name": name,
                       "local": bool(serve_dir)}
            (out / f"{name}.html").write_text(render(rep), encoding="utf-8")
            from ..report_simple import render_simple   # plain Greek: served as /report/<name>.apli.html
            (out / f"{name}.apli.html").write_text(render_simple(rep), encoding="utf-8")
            (out / f"{name}.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            from ..laws import annotate
            with self.lock:
                self.result, self.error = annotate(d), None   # verbatim law text for the UI only, not in the saved JSON
        except Exception as e:  # noqa: BLE001 - shown to the user
            msg = str(e).splitlines()[0] if str(e) else repr(e)
            if "Executable doesn't exist" in str(e) or "playwright install" in str(e):
                msg = "Το Chromium δεν είναι εγκατεστημένο. Πάτα «Εγκατάσταση Chromium»."
            elif type(e).__name__ == "ScanTimeout":
                msg = f"{msg}. Δοκίμασε λιγότερες σελίδες."
            else:
                msg = next((v for k, v in NET_ERRORS.items() if k in str(e)), msg)
            with self.lock:
                self.error = {"message": msg, "trace": traceback.format_exc()}
        finally:
            with self.lock:
                self.running = False
                self.seq += 1

    # -- browser install
    def install(self) -> tuple[bool, str]:
        from ..gui import install_browser_command
        with self.lock:
            if self.installing or self.running:
                return False, "Περίμενε να τελειώσει η τρέχουσα εργασία."
            self.installing, self.install_rc, self.install_log = True, None, ""

        def go():
            try:
                p = subprocess.run(install_browser_command(), capture_output=True, text=True, timeout=1800,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                rc, log = p.returncode, (p.stdout or "") + (p.stderr or "")
            except Exception as e:  # noqa: BLE001
                rc, log = 1, str(e)
            with self.lock:
                self.installing, self.install_rc, self.install_log = False, rc, log[-4000:]
        threading.Thread(target=go, daemon=True).start()
        return True, ""

    def state(self) -> dict:
        from ..gui import chromium_installed
        from ..scanner import __version__
        with self.lock:
            return {
                "version": __version__, "chromium": chromium_installed(), "running": self.running,
                "elapsed": round(_now() - self.started, 1) if self.running else None, "target": self.target,
                "max_seconds": MAX_SECONDS, "seq": self.seq, "result": self.result, "error": self.error,
                "installing": self.installing, "install_rc": self.install_rc, "install_log": self.install_log,
                "reports_dir": str(_reports_dir()),
            }


def _reports_dir() -> Path:
    from ..gui import reports_dir
    return reports_dir()


def _int(v, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def history(limit: int = 30) -> list[dict]:
    out = []
    files = sorted(_reports_dir().glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in files[:limit]:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        res = d.get("results") or []
        out.append({
            "name": p.stem, "url": (d.get("ui") or {}).get("label") or d.get("final_url"),
            "scanned_at": d.get("scanned_at"), "blocked": d.get("blocked"),
            "challenge": bool((d.get("meta") or {}).get("challenge")),
            "has_html": p.with_suffix(".html").exists(),
            "statuses": {r.get("rule_id"): r.get("status") for r in res},
        })
    return out


def _safe_name(name: str) -> str | None:
    name = (name or "").strip()
    if not name or "/" in name or "\\" in name or ".." in name or len(name) > 200:
        return None
    return name


def _guide_file(rel: str) -> Path | None:
    """A file of the user guide, or None: no traversal out of GUIDE, only .html/.png."""
    rel = rel.strip("/") or "index.html"
    root = GUIDE.resolve()
    p = (root / rel).resolve()
    if root not in p.parents or p.suffix not in GUIDE_TYPES or not p.is_file():
        return None
    return p


def _pick(what: str) -> str:
    """Native file/folder dialog (Tk) on top of the app window."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:   # e.g. Linux Python without the python3-tk package
        raise RuntimeError("Ο διάλογος επιλογής δεν είναι διαθέσιμος σε αυτή την εγκατάσταση Python (λείπει το tkinter): "
                           "γράψε τη διαδρομή του φακέλου στο πεδίο.") from None
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        if what == "dir":
            return filedialog.askdirectory(parent=root, title="Φάκελος με το index.html του site") or ""
        return filedialog.askopenfilename(parent=root, title="rulegate.yml",
                                          filetypes=[("YAML", "*.yml *.yaml"), ("Όλα", "*.*")]) or ""
    finally:
        root.destroy()


def _open_path(p: Path) -> None:
    if sys.platform == "win32":
        os.startfile(p)  # noqa: S606 - local file chosen by the app
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p)])


class App:
    def __init__(self, port: int = 0):
        self.token = secrets.token_urlsafe(24)
        self.engine = Engine()
        self.last_ping = _now()
        self.bye_at: float | None = None
        self.pick_lock = threading.Lock()
        self.index = (HERE / "index.html").read_text(encoding="utf-8")
        app = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")   # the token in the URL never leaves in a Referer
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def _json(self, obj, code: int = 200):
                self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

            def _local_host(self) -> bool:
                """DNS rebinding guard: a page on evil.example rebound to 127.0.0.1 still sends Host: evil.example."""
                host = (self.headers.get("Host") or "").lower()
                return host in (f"127.0.0.1:{app.port}", f"localhost:{app.port}")

            def _authed(self, q: dict) -> bool:
                tok = self.headers.get("X-Token") or (q.get("t") or [""])[0]
                return secrets.compare_digest(tok, app.token)

            def do_GET(self):  # noqa: N802
                if not self._local_host():
                    return self._send(421, b"misdirected request", "text/plain")
                u = urlparse(self.path)
                q = parse_qs(u.query)
                if u.path in ("/", "/index.html"):
                    if not self._authed(q):
                        return self._send(403, "Άνοιξε την εφαρμογή RuleGate GR.".encode(), "text/plain; charset=utf-8")
                    from ..scanner import __version__
                    html = app.index.replace("__TOKEN__", app.token).replace("__VERSION__", __version__)
                    return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8",
                                      {"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                       "script-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"})
                if u.path == "/favicon.ico":
                    return self._send(204, b"", "image/x-icon")
                if u.path == "/guide":   # relative image paths need the trailing slash
                    return self._send(301, b"", "text/plain", {"Location": "/guide/"})
                if u.path.startswith("/guide/"):
                    p = _guide_file(u.path[len("/guide"):])
                    if not p:
                        return self._send(404, b"not found", "text/plain")
                    return self._send(200, p.read_bytes(), GUIDE_TYPES[p.suffix])
                if not self._authed(q):
                    return self._json({"error": "forbidden"}, 403)
                if u.path == "/api/state":
                    return self._json(app.engine.state())
                if u.path == "/api/history":
                    return self._json(history())
                if u.path == "/api/report":
                    name = _safe_name((q.get("name") or [""])[0])
                    p = name and _reports_dir() / f"{name}.json"
                    if not p or not p.exists():
                        return self._json({"error": "δεν βρέθηκε"}, 404)
                    d = json.loads(p.read_text(encoding="utf-8"))
                    d.setdefault("ui", {})["name"] = name
                    from ..laws import annotate
                    return self._json(annotate(d))
                if u.path.startswith("/report/"):
                    name = _safe_name(u.path[len("/report/"):].removesuffix(".html"))
                    p = name and _reports_dir() / f"{name}.html"
                    src = name and name.endswith(".apli") and _reports_dir() / f"{name[:-5]}.json"
                    if p and not p.exists() and src and src.exists():   # a report from before the simple one existed
                        from ..models import Report
                        from ..report_simple import render_simple
                        rep = Report.from_dict(json.loads(src.read_text(encoding="utf-8")))
                        return self._send(200, render_simple(rep).encode("utf-8"), "text/html; charset=utf-8")
                    if not p or not p.exists():
                        return self._send(404, b"not found", "text/plain")
                    return self._send(200, p.read_bytes(), "text/html; charset=utf-8")
                if u.path.startswith("/download/"):
                    name = _safe_name(u.path[len("/download/"):].removesuffix(".json"))
                    p = name and _reports_dir() / f"{name}.json"
                    if not p or not p.exists():
                        return self._send(404, b"not found", "text/plain")
                    return self._send(200, p.read_bytes(), "application/json; charset=utf-8",
                                      {"Content-Disposition": f'attachment; filename="{name}.json"'})
                return self._json({"error": "not found"}, 404)

            def do_POST(self):  # noqa: N802
                if not self._local_host():
                    return self._send(421, b"misdirected request", "text/plain")
                u = urlparse(self.path)
                if not self._authed(parse_qs(u.query)):
                    return self._json({"error": "forbidden"}, 403)
                n = min(int(self.headers.get("Content-Length") or 0), 64_000)
                try:
                    body = json.loads(self.rfile.read(n) or b"{}") if n else {}
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    return self._json({"ok": False, "error": "άκυρο αίτημα"}, 400)
                if u.path == "/api/ping":
                    app.last_ping, app.bye_at = _now(), None
                    return self._json({"ok": True})
                if u.path == "/api/bye":
                    app.bye_at = _now()
                    return self._json({"ok": True})
                if u.path == "/api/scan":
                    ok, err = app.engine.start(body)
                    return self._json({"ok": ok, "error": err}, 200 if ok else 409)
                if u.path == "/api/install-browser":
                    ok, err = app.engine.install()
                    return self._json({"ok": ok, "error": err}, 200 if ok else 409)
                if u.path == "/api/pick":
                    if not app.pick_lock.acquire(blocking=False):
                        return self._json({"ok": False, "error": "ένας διάλογος είναι ήδη ανοιχτός"}, 409)
                    try:
                        return self._json({"ok": True, "path": _pick("dir" if body.get("what") == "dir" else "config")})
                    except Exception as e:  # noqa: BLE001
                        return self._json({"ok": False, "error": str(e)}, 500)
                    finally:
                        app.pick_lock.release()
                if u.path == "/api/open":
                    what = body.get("what")
                    if what == "folder":
                        _open_path(_reports_dir())
                    elif what == "html":
                        name = _safe_name(body.get("name", ""))
                        p = name and _reports_dir() / f"{name}.html"
                        if not p or not p.exists():
                            return self._json({"ok": False, "error": "δεν βρέθηκε"}, 404)
                        _open_path(p)
                    else:
                        return self._json({"ok": False, "error": "άγνωστο"}, 400)
                    return self._json({"ok": True})
                return self._json({"error": "not found"}, 404)

            do_HEAD = do_GET

        class Server(ThreadingHTTPServer):
            request_queue_size = 128   # default 5: a burst of requests got "connection refused" (stress_ui.py)

        self.httpd = Server(("127.0.0.1", port), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/?t={self.token}"

    def serve_in_background(self) -> None:
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def should_exit(self) -> bool:
        if self.engine.running or self.engine.installing:
            return False
        if self.bye_at is not None and _now() - self.bye_at > BYE_GRACE:
            return True
        return _now() - self.last_ping > HEARTBEAT_TIMEOUT

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


# ----------------------------------------------------------------------------- window

def _app_browsers() -> list[str]:
    cands: list[str] = []
    if sys.platform == "win32":
        for env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base:
                cands += [str(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
                          str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")]
    elif sys.platform == "darwin":
        cands += ["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    else:
        cands += [shutil.which(n) or "" for n in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser")]
    from ..gui import browsers_dir
    d = browsers_dir()
    if d.is_dir():   # the Chromium the scanner uses
        for sub in sorted(d.glob("chromium-*"), reverse=True):
            cands += [str(sub / "chrome-win" / "chrome.exe"), str(sub / "chrome-win64" / "chrome.exe"),
                      str(sub / "chrome-linux" / "chrome"), str(sub / "chrome-mac" / "Chromium.app" / "Contents" / "MacOS" / "Chromium")]
    return [c for c in cands if c and Path(c).exists()]


def open_window(url: str) -> str:
    """Open the UI in an app window; returns what was used."""
    profile = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache") / "RuleGateGR" / "ui-profile"
    profile.mkdir(parents=True, exist_ok=True)
    for exe in _app_browsers():
        try:
            subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1280,880",
                              "--no-first-run", "--no-default-browser-check", "--disable-features=Translate"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return exe
        except OSError:
            continue
    import webbrowser
    webbrowser.open(url)
    return "default browser"


def run(open_ui: bool = True, port: int = 0) -> int:
    app = App(port)
    app.serve_in_background()
    if open_ui:
        open_window(app.url)
    else:
        print(app.url, flush=True)
    try:
        while not app.should_exit():
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    app.close()
    return 0


def selftest() -> int:
    """Start the server, load the page and the API with the token, check that it refuses without it."""
    import urllib.error
    import urllib.request
    app = App()
    app.serve_in_background()
    try:
        base = f"http://127.0.0.1:{app.port}"
        page = urllib.request.urlopen(app.url, timeout=10).read().decode("utf-8")
        assert "RuleGate GR" in page and app.token in page and "__TOKEN__" not in page
        st = json.loads(urllib.request.urlopen(f"{base}/api/state?t={app.token}", timeout=10).read())
        assert "version" in st and st["running"] is False
        try:
            urllib.request.urlopen(f"{base}/api/state", timeout=10)
            raise AssertionError("API answered without the token")
        except urllib.error.HTTPError as e:
            assert e.code == 403
        assert DEMO.joinpath("before", "index.html").exists() and DEMO.joinpath("after", "index.html").exists()
    finally:
        app.close()
    return 0

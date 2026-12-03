"""What the user asked the UI to scan -> (url, folder to serve, optional rulegate.yml, label)."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

DEMO = Path(__file__).parent.parent / "data" / "demo"
# scenario -> (label in history, who runs the site: a11y_scope)
DEMO_SCENARIOS = {
    "before": ("Ιστότοπος δοκιμής «My Domain Site» (πριν τη διόρθωση)", "eaa"),
    "after": ("Ιστότοπος δοκιμής «My Domain Site» (μετά τη διόρθωση)", "eaa"),
}
DEMO_LABEL = {k: v[0] for k, v in DEMO_SCENARIOS.items()}
_HOST = re.compile(r"^(?=.{1,253}$)([a-z0-9-]{1,63}\.)*[a-z0-9-]{1,63}$", re.I)


def normalize_url(raw: str) -> str:
    s = (raw or "").strip()
    if not s or s in ("https://", "http://"):
        raise ValueError("Γράψε μια διεύθυνση, π.χ. www.example.gr")
    if not re.match(r"^[a-z][a-z0-9+.-]*://", s, re.I):
        s = "https://" + s
    u = urlparse(s)
    if u.scheme not in ("http", "https"):
        raise ValueError("Μόνο διευθύνσεις http:// ή https://")
    try:
        host = (u.hostname or "").encode("idna").decode("ascii")   # ελληνικά IDN -> xn--
    except UnicodeError:
        host = ""
    if not host or any(c.isspace() for c in s) or not (_HOST.match(host) and ("." in host or host == "localhost")):
        raise ValueError(f"Μη έγκυρη διεύθυνση: {raw.strip()}")
    if not u.path:
        s += "/"
    return s


def _config(path: str | None) -> str | None:
    p = (path or "").strip()
    if not p:
        return None
    if not Path(p).is_file():
        raise ValueError(f"Δεν βρέθηκε το αρχείο ρυθμίσεων: {p}")
    return p


def resolve(req: dict) -> tuple[str, str | None, str | None, str]:
    kind = req.get("kind") or "url"
    if kind == "demo":
        which = req.get("demo") if req.get("demo") in DEMO_SCENARIOS else "before"
        return "", str(DEMO / which), None, DEMO_SCENARIOS[which][0]
    if kind == "dir":
        d = (req.get("dir") or "").strip()
        if not d or not Path(d).is_dir():
            raise ValueError("Διάλεξε έναν υπαρκτό φάκελο.")
        if not (Path(d) / "index.html").exists():
            raise ValueError("Ο φάκελος δεν έχει index.html.")
        return "", d, _config(req.get("config")), f"Φάκελος {Path(d).name}"
    url = normalize_url(req.get("url", ""))
    return url, None, _config(req.get("config")), url

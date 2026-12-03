"""RuleGate GR desktop app (local web UI in an app window, no extra dependencies).

    rulegate-gr-gui                     open the window
    rulegate-gr-gui --no-window         start the UI server only and print its URL (testing)
    rulegate-gr-gui --selftest          start the UI server, load the page and the API, exit 0 (CI / packaging check)
    rulegate-gr-gui --install-browser   run `playwright install chromium` (used by the button, works frozen)

The UI itself lives in rulegate_gr/webui/. Same engine as the CLI: scan() from rulegate_gr.scanner.
Reports are written to ~/Documents/RuleGateGR/<host>_<timestamp>.{html,json}.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

APP = "RuleGate GR"


# ----------------------------------------------------------------------------- helpers

def browsers_dir() -> Path:
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env:
        return Path(env)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "ms-playwright"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "ms-playwright"
    return Path.home() / ".cache" / "ms-playwright"


def chromium_installed() -> bool:
    d = browsers_dir()
    return d.is_dir() and any(p.name.startswith("chromium") for p in d.iterdir())


def install_browser_command() -> list[str]:
    """Command that installs Chromium, both from source and from a frozen exe."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--install-browser"]
    return [sys.executable, "-m", "playwright", "install", "chromium"]


def run_install_browser() -> int:
    """Entry used by the frozen exe: delegate to playwright's own CLI."""
    from playwright.__main__ import main as pw_main
    sys.argv = ["playwright", "install", "chromium"]
    try:
        pw_main()
    except SystemExit as e:
        return int(e.code or 0)
    return 0


def reports_dir() -> Path:
    env = os.environ.get("RULEGATE_REPORTS_DIR")   # tests / stress runs keep the user's history clean
    d = Path(env) if env else Path.home() / "Documents" / "RuleGateGR"
    d.mkdir(parents=True, exist_ok=True)
    return d


def slug(url: str) -> str:
    h = urlparse(url).hostname or "site"
    return re.sub(r"[^a-zA-Z0-9.-]", "_", h)


# ----------------------------------------------------------------------------- app

def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--install-browser" in argv:
        return run_install_browser()
    from . import webui
    if "--selftest" in argv:
        webui.selftest()
        print("gui selftest ok")
        return 0
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv[:-1] else 0
    return webui.run(open_ui="--no-window" not in argv, port=port)


if __name__ == "__main__":
    sys.exit(main())

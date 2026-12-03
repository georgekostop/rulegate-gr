"""Shared by both PyInstaller entry points.

Playwright, when it detects a frozen app, defaults PLAYWRIGHT_BROWSERS_PATH to
"0" (browsers bundled next to the driver). We do not bundle Chromium (~150 MB),
so point it at the per-user cache instead; the in-app "Install Chromium" button
installs there too.
"""
import os
import sys


def prepare() -> None:
    if getattr(sys, "frozen", False) and "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
        if sys.platform == "win32":
            base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        elif sys.platform == "darwin":
            base = os.path.join(os.path.expanduser("~"), "Library", "Caches")
        else:
            base = os.path.join(os.path.expanduser("~"), ".cache")
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.join(base, "ms-playwright")

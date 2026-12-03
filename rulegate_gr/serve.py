"""Serve a local directory on 127.0.0.1 (CI gate for static sites, demo, tests)."""

from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class LocalSite:
    """with LocalSite("public") as base: scan(base + "/")"""

    def __init__(self, directory: str | Path, port: int = 0):
        self.directory = Path(directory)
        self.port = port
        self._httpd = None

    def __enter__(self) -> str:
        if not self.directory.is_dir():
            raise FileNotFoundError(f"δεν υπάρχει φάκελος: {self.directory}")
        handler = functools.partial(_Quiet, directory=str(self.directory))
        self._httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), handler)
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self._httpd.server_address[1]}"

    def __exit__(self, *exc) -> None:
        if self._httpd:
            self._httpd.shutdown()

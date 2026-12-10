"""Evaluate JavaScript in a frame without hanging on a frame that never answers.

Frame.evaluate has no timeout: an ad iframe whose execution context never becomes ready (seen on
a large news site with dozens of ad frames) blocks the whole scan until the deadline. Going through
a locator gives the call a timeout; on timeout the frame is skipped like a detached one."""
from __future__ import annotations

from playwright.sync_api import Error as PWError

FRAME_TIMEOUT_MS = 5000


def frame_eval(frame, js: str, timeout_ms: int = FRAME_TIMEOUT_MS):
    """frame.evaluate(js) with a timeout. The main frame is evaluated directly (it is never stuck
    while the page answers). Raises PWError (TimeoutError is one) like evaluate does."""
    if frame.is_detached():
        raise PWError("frame detached")
    if frame.parent_frame is None:
        return frame.evaluate(js)
    return frame.locator(":root").evaluate(js, timeout=timeout_ms)

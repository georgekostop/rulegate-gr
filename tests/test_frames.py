"""frame_eval must not let one silent iframe hang the whole scan."""
from playwright.sync_api import Error as PWError
import pytest

from rulegate_gr.frames import frame_eval


class _Loc:
    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.timeout = result, exc, None

    def evaluate(self, js, timeout=None):
        self.timeout = timeout
        if self.exc:
            raise self.exc
        return self.result


class _Frame:
    def __init__(self, parent=object(), detached=False, loc=None):
        self.parent_frame, self._detached, self.loc = parent, detached, loc or _Loc(42)

    def is_detached(self):
        return self._detached

    def locator(self, sel):
        assert sel == ":root"
        return self.loc

    def evaluate(self, js):
        return "main"


def test_main_frame_is_evaluated_directly():
    assert frame_eval(_Frame(parent=None), "() => 1") == "main"


def test_child_frame_goes_through_a_locator_with_a_timeout():
    f = _Frame()
    assert frame_eval(f, "() => 1", timeout_ms=1234) == 42
    assert f.loc.timeout == 1234


def test_a_frame_that_never_answers_raises_like_a_detached_one():
    f = _Frame(loc=_Loc(exc=PWError("Timeout 5000ms exceeded")))
    with pytest.raises(PWError):
        frame_eval(f, "() => 1")
    with pytest.raises(PWError):
        frame_eval(_Frame(detached=True), "() => 1")

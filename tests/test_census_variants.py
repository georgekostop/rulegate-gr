"""census.py fallbacks: bare Tranco domains that only work as www. / over HTTP, slow servers."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("census", Path(__file__).resolve().parents[1] / "scripts" / "census.py")
census = importlib.util.module_from_spec(spec)
spec.loader.exec_module(census)


def test_name_not_resolved_tries_www_then_http():
    v = census.variants("https://eett.gr/", "Page.goto: net::ERR_NAME_NOT_RESOLVED at https://eett.gr/")
    assert [u for u, _ in v] == ["https://www.eett.gr/", "http://www.eett.gr/", "http://eett.gr/"]
    assert all(t == 30000 for _, t in v)


def test_cert_error_on_www_falls_back_to_http_only():
    v = census.variants("https://www.site.gr/", "net::ERR_CERT_COMMON_NAME_INVALID at https://www.site.gr/")
    assert v == [("http://www.site.gr/", 30000), ("http://www.site.gr/", 30000)][:1] or v == [("http://www.site.gr/", 30000)] * 2


def test_navigation_timeout_retries_same_url_longer():
    assert census.variants("https://glami.gr/", "Page.goto: Timeout 30000ms exceeded.") == [("https://glami.gr/", 60000)]


def test_hard_timeout_and_unknown_errors_have_no_fallback():
    assert census.variants("https://slow.gr/", "timeout after 240s") == []
    assert census.variants("https://x.gr/", "ERROR: something else") == []


def test_slug_is_the_original_host():
    assert census.slug("https://www.eett.gr/") == "www_eett_gr" and census.slug("https://eett.gr/") == "eett_gr"

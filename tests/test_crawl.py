"""Day 10: multi-page crawl (a11y per page, consent rules on the landing page)."""

from rulegate_gr import scan
from rulegate_gr.cli import main


def _scan(server, pages, settle=300):
    return scan(f"{server}/crawl_site/", settle_ms=settle, stub_external=True,
                interact=False, max_pages=pages)


def test_default_is_landing_page_only(local_server):
    rep = _scan(local_server, 1)
    assert len(rep.meta["pages"]) == 1
    assert rep.result("A11Y") == "pass"  # the violation is on page3, not reached


def test_crawl_reaches_the_whole_site(local_server):
    rep = _scan(local_server, 5)
    names = [p.rsplit("/", 1)[-1] for p in rep.meta["pages"]]
    # breadth-first: index, its links, then page1's link, then page3's link
    assert names == ["", "page1.html", "page2.html", "page3.html", "page4.html"]
    assert rep.result("A11Y") == "fail"
    (f,) = rep.get("A11Y").findings
    assert f.detail["rule"] == "image-alt"
    assert [p.rsplit("/", 1)[-1] for p in f.detail["pages"]] == ["page3.html"]
    assert "1 σελίδες" in f.message  # per-page count is reported


def test_crawl_skips_fragments_documents_mailto_and_other_hosts(local_server):
    rep = _scan(local_server, 10)
    pages = rep.meta["pages"]
    assert len(pages) == 5  # nothing else is crawlable
    assert not any("#" in p or p.endswith(".pdf") or "localhost" in p for p in pages)


def test_crawl_respects_the_page_cap(local_server):
    rep = _scan(local_server, 3)
    assert len(rep.meta["pages"]) == 3
    assert rep.result("A11Y") == "pass"  # page3 is the 4th page


def test_crawl_does_not_change_consent_results(local_server):
    one, five = _scan(local_server, 1), _scan(local_server, 5)
    for rule in ("P1", "P2", "P4"):
        assert one.result(rule) == five.result(rule)
    assert one.meta["requests_preconsent"] == five.meta["requests_preconsent"]


def test_cli_pages_flag(local_server, monkeypatch, tmp_path):
    import rulegate_gr.cli as cli
    monkeypatch.setattr(cli, "scan", lambda url, **kw: scan(
        url, kw["settle_ms"], stub_external=True, interact=False, max_pages=kw["max_pages"], config=kw.get("config")))
    cfg = tmp_path / "rulegate.yml"
    cfg.write_text("a11y_scope: always\n", encoding="utf-8")  # WCAG is a legal obligation for this (declared) site
    assert main(["gate", f"{local_server}/crawl_site/", "--settle", "300", "--config", str(cfg)]) == 0
    assert main(["gate", f"{local_server}/crawl_site/", "--settle", "300", "--pages", "5", "--config", str(cfg)]) == 1

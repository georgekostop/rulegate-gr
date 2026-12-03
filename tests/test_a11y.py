import pytest

from rulegate_gr import scan
from rulegate_gr.cli import main
from rulegate_gr.data import wcag

# (fixture site, expected A11Y status) — ground truth
CASES = [
    ("a11y_clean", "pass"),
    ("a11y_missing_alt", "fail"),
    ("a11y_low_contrast", "fail"),
    ("a11y_unlabeled_form", "fail"),
    ("a11y_lang_mismatch", "warn"),
    ("a11y_best_practice_only", "pass"),
    ("a11y_iframe_violation", "fail"),
]


def _scan(server, site, settle=300):
    return scan(f"{server}/{site}/", settle_ms=settle, stub_external=True, interact=False)


def test_a11y_runs_at_the_top_after_the_banner_search(local_server, monkeypatch):
    # interact=True: no banner -> the scan scrolls looking for a late one. axe results depend on the
    # scroll position (scrollable-region-focusable on a scrollable <body>: a film-archive site was a FAIL at
    # load and a PASS with the body left 70px down), so axe must see the page as it loaded: at the top.
    import rulegate_gr.scanner as scanner
    seen = []
    real = scanner.a11y.run

    def spy(page):
        seen.append(page.evaluate("() => scrollY + (document.body ? document.body.scrollTop : 0)"))
        return real(page)

    monkeypatch.setattr(scanner.a11y, "run", spy)
    scan(f"{local_server}/a11y_scrollable_body/", settle_ms=400, stub_external=True)
    assert seen and seen[0] == 0


@pytest.mark.parametrize("site,expected", CASES)
def test_a11y_fixtures(local_server, site, expected):
    assert _scan(local_server, site).result("A11Y") == expected


def test_a11y_finding_carries_legal_chain(local_server):
    r = _scan(local_server, "a11y_missing_alt").get("A11Y")
    (f,) = r.findings
    assert f.detail["rule"] == "image-alt" and f.detail["impact"] == "critical"
    assert f.detail["nodes"] == 2
    assert [c["sc"] for c in f.detail["criteria"]] == ["1.1.1"]
    assert f.detail["criteria"][0]["en301549"] == "9.1.1.1"
    assert "EN 301 549" in f.message and "9.1.1.1" in f.message
    # the fixture is neither a public body nor an EAA service: the statute does not apply (scope.py),
    # so the rule cites EN 301 549 as good practice and the finding keeps the full legal chain for reference
    assert r.severity == "warning" and any("EN 301 549" in b for b in r.legal_basis)
    assert "9.1.1.1" in str(f.detail["legal_chain"])


def test_a11y_contrast_maps_to_1_4_3(local_server):
    (f,) = _scan(local_server, "a11y_low_contrast").get("A11Y").findings
    assert f.detail["rule"] == "color-contrast"
    assert {c["sc"] for c in f.detail["criteria"]} == {"1.4.3"}
    assert f.detail["criteria"][0]["level"] == "AA"


def test_a11y_one_finding_per_axe_rule(local_server):
    r = _scan(local_server, "a11y_unlabeled_form").get("A11Y")
    rules = sorted(f.detail["rule"] for f in r.findings)
    assert rules == ["button-name", "label"]


def test_a11y_iframe_is_scanned(local_server):
    rep = _scan(local_server, "a11y_iframe_violation")
    (f,) = rep.get("A11Y").findings
    assert f.detail["rule"] == "image-alt"
    assert "frame" in f.detail["targets"][0]  # axe reports the iframe in the selector path


def test_a11y_fixtures_have_no_privacy_issues(local_server):
    rep = _scan(local_server, "a11y_clean")
    assert [rep.result(x) for x in ("P1", "P2", "A11Y")] == ["pass"] * 3
    assert rep.result("P4") == "skipped" and not rep.blockers


def test_gate_blocks_on_a11y(local_server, monkeypatch, tmp_path):
    import rulegate_gr.cli as cli
    monkeypatch.setattr(cli, "scan", lambda url, **kw: scan(
        url, kw["settle_ms"], stub_external=True, interact=False, max_pages=kw["max_pages"], config=kw.get("config")))
    # the fixture is not a public body / EAA service, so WCAG blocks only when the site declares it is in scope
    assert main(["gate", f"{local_server}/a11y_missing_alt/", "--settle", "300"]) == 0
    cfg = tmp_path / "rulegate.yml"
    cfg.write_text("a11y_scope: always\n", encoding="utf-8")
    assert main(["gate", f"{local_server}/a11y_missing_alt/", "--settle", "300", "--config", str(cfg)]) == 1
    assert main(["gate", f"{local_server}/a11y_lang_mismatch/", "--settle", "300", "--config", str(cfg)]) == 0  # WARN


# ---- Day 9: WCAG -> EN 301 549 mapping (pure unit tests, no browser)

@pytest.mark.parametrize("tag,sc", [
    ("wcag111", "1.1.1"), ("wcag143", "1.4.3"), ("wcag1412", "1.4.12"),
    ("wcag412", "4.1.2"), ("wcag2a", None), ("best-practice", None), ("cat.color", None),
])
def test_tag_to_sc(tag, sc):
    assert wcag.tag_to_sc(tag) == sc


def test_en301549_clause_is_9_plus_sc():
    assert wcag.en301549_clause("1.1.1") == "9.1.1.1"
    assert wcag.en301549_clause("1.4.12") == "9.1.4.12"


@pytest.mark.parametrize("tags,level", [
    (["cat.text-alternatives", "wcag2a", "wcag111"], "A"),
    (["cat.color", "wcag2aa", "wcag143"], "AA"),
    (["wcag21aa", "wcag1412"], "AA"),
    (["wcag2a", "wcag2aa"], "A"),           # a rule testing both: the stricter level
    (["cat.structure", "best-practice"], None),
    (["wcag2aaa", "wcag146"], None),
    (["wcag22aa", "wcag258"], None),         # WCAG 2.2 is not in EN 301 549 v3.2.1
])
def test_level_of(tags, level):
    assert wcag.level_of(tags) == level


@pytest.mark.parametrize("tags,expected", [
    (["cat.text-alternatives", "wcag2a", "wcag111", "ACT"], True),
    (["cat.color", "wcag2aa", "wcag143", "ACT", "TTv5"], True),
    (["cat.keyboard", "best-practice"], False),                  # region / landmarks
    (["cat.semantics", "best-practice", "wcag2a", "wcag131"], False),  # best-practice wins
    (["cat.color", "wcag2aaa", "wcag146"], False),
    (["cat.sensory-and-visual-cues", "wcag22aa", "wcag258"], False),
    (["cat.aria", "wcag2a", "wcag412", "experimental"], False),
])
def test_in_scope(tags, expected):
    assert wcag.in_scope(tags) is expected


def test_criteria_of_and_legal_chain():
    crit = wcag.criteria_of(["cat.language", "wcag2a", "wcag311", "ACT"])
    assert crit == [{"sc": "3.1.1", "level": "A", "title": "Γλώσσα σελίδας", "en301549": "9.3.1.1"}]
    chain = wcag.legal_chain(crit)
    assert chain == "WCAG 2.1 SC 3.1.1 (A) Γλώσσα σελίδας → EN 301 549 v3.2.1 §9.3.1.1"


def test_catalog_covers_all_50_wcag21_a_aa_criteria():
    assert len(wcag.SUCCESS_CRITERIA) == 50
    levels = [lvl for lvl, _ in wcag.SUCCESS_CRITERIA.values()]
    assert levels.count("A") == 30 and levels.count("AA") == 20
    # WCAG 2.1 additions are present
    for sc in ("1.3.4", "1.3.5", "1.4.10", "1.4.11", "1.4.12", "1.4.13",
               "2.1.4", "2.5.1", "2.5.2", "2.5.3", "2.5.4", "4.1.3"):
        assert sc in wcag.SUCCESS_CRITERIA

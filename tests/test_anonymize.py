"""--anonymize: the report does not name the scanned site, third parties keep their names."""

import json

from rulegate_gr.anonymize import anonymize
from rulegate_gr.models import Finding, Report, RuleResult
from rulegate_gr.report_html import render


def _report():
    r = Report(url="https://www.shop-example.gr/", final_url="https://www.shop-example.gr/el/",
               meta={"banner": {"text": "Η Shop-Example χρησιμοποιεί cookies", "host": "www.shop-example.gr"},
                     "hosts": {"cdn.shop-example.gr": 3, "www.google-analytics.com": 1}})
    r.results.append(RuleResult("P1", "Cookies πριν από συναίνεση", ["ePrivacy 5(3)"], "blocker", "fail", [
        Finding("_ga στο .shop-example.gr πριν από κάθε επιλογή",
                {"name": "_ga", "domain": ".shop-example.gr", "setter": "https://www.googletagmanager.com/gtag/js"}),
        Finding("_shop-example_sid", {"name": "_shop-example_sid", "html": '<img alt="Λογότυπο ΣΟΠ" src="/logo.png">'}),
    ]))
    return r


def test_site_is_replaced_everywhere_third_parties_stay():
    r = anonymize(_report(), redact=["ΣΟΠ"])
    blob = json.dumps(r.to_dict(), ensure_ascii=False) + render(r)
    assert "shop-example" not in blob.lower() and "ΣΟΠ" not in blob
    assert r.final_url == "https://www.site.example/el/"
    assert r.get("P1").findings[0].detail["domain"] == ".site.example"
    assert "cdn.site.example" in r.meta["hosts"]
    assert "www.google-analytics.com" in r.meta["hosts"]  # third parties keep their names
    assert "googletagmanager.com" in r.get("P1").findings[0].detail["setter"]
    assert r.meta["anonymized"] and "Ανωνυμοποιημένη αναφορά" in render(r)


def test_custom_label():
    r = anonymize(_report(), label="eshop-a.example")
    assert r.url == "https://www.eshop-a.example/"
    assert r.get("P1").findings[1].message == "_eshop-a_sid"


def test_cli_flags_do_not_swallow_the_url():
    from rulegate_gr import cli
    seen = {}
    orig = cli._run
    cli._run = lambda a: seen.setdefault("a", a) and 0
    try:
        cli.main(["scan", "--anonymize", "https://www.shop-example.gr/", "--redact", "ΣΟΠ"])
    finally:
        cli._run = orig
    a = seen["a"]
    assert a.anonymize and a.url == "https://www.shop-example.gr/" and a.label is None and a.redact == ["ΣΟΠ"]


def test_redact_domain_is_another_own_domain():
    r = _report()
    r.meta["hosts"]["a.shopcdn.gr"] = 4
    anonymize(r, redact=["shopcdn.gr"])
    assert "a.site-2.example" in r.meta["hosts"] and "shopcdn" not in json.dumps(r.to_dict())


def test_label_for_site_type():
    from rulegate_gr.anonymize import label_for
    assert label_for("e-shop") == "e-shop.example"
    assert label_for("  Ειδησεογραφικό site ") == "ειδησεογραφικό-site.example"
    assert label_for("") == label_for(None) == "site.example"


def test_app_anonymous_report_names_only_the_type(tmp_path, monkeypatch):
    """The app's «Ανώνυμη αναφορά»: report, file name and history keep only the site type."""
    import rulegate_gr.scanner as scanner
    from rulegate_gr import webui
    monkeypatch.setenv("RULEGATE_REPORTS_DIR", str(tmp_path))
    monkeypatch.setattr(scanner, "scan", lambda url, **kw: _report())
    eng = webui.Engine()
    eng.target = "www.shop-example.gr"
    eng._run("https://www.shop-example.gr/", None, None,
             dict(pages=1, settle=0, mobile=False, subs=False, scope=None, anon=True, anon_type="e-shop"))
    assert eng.error is None
    files = list(tmp_path.iterdir())
    assert files and all("shop" not in p.name.replace("e-shop", "") for p in files)
    blob = "".join(p.read_text(encoding="utf-8") for p in files)
    assert "shop-example" not in blob.lower() and "www.e-shop.example" in blob
    assert webui.history()[0]["url"] == "www.e-shop.example"


def test_site_type_from_the_scan():
    from rulegate_gr.anonymize import site_type
    assert site_type({"public": False, "eaa": ["ecommerce"]}) == "e-shop"
    assert site_type({"public": False, "eaa": ["ecommerce", "banking"]}) == "τράπεζα"
    assert site_type({"public": True, "eaa": []}) == "δημόσιος-φορέας"
    assert site_type({"public": False, "eaa": []}) == site_type(None) == "site"


def test_no_label_means_the_type_the_scan_saw(tmp_path, monkeypatch):
    r = _report()
    r.meta["scope"] = {"public": False, "eaa": ["ecommerce"], "why": []}
    anonymize(r, label=None)
    assert r.final_url == "https://www.e-shop.example/el/"
    # and the app, with the type field left empty
    import rulegate_gr.scanner as scanner
    from rulegate_gr import webui
    monkeypatch.setenv("RULEGATE_REPORTS_DIR", str(tmp_path))
    r2 = _report()
    r2.meta["scope"] = {"public": False, "eaa": ["banking"], "why": []}
    monkeypatch.setattr(scanner, "scan", lambda url, **kw: r2)
    eng = webui.Engine()
    eng.target = "www.shop-example.gr"
    eng._run("https://www.shop-example.gr/", None, None,
             dict(pages=1, settle=0, mobile=False, subs=False, scope=None, anon=True, anon_type=""))
    assert webui.history()[0]["url"] == "www.τράπεζα.example"


def test_cli_accepts_a_url_without_scheme(monkeypatch):
    from rulegate_gr import cli
    seen = {}
    monkeypatch.setattr(cli, "_run_url", lambda args, url, cfg, o: seen.setdefault("url", url) and 0)
    cli.main(["scan", "www.example.gr"])
    assert seen["url"] == "https://www.example.gr/"
    assert cli.main(["scan", "not a url"]) == 2

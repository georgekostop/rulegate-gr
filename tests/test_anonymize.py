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
    assert a.anonymize and a.url == "https://www.shop-example.gr/" and a.label == "site.example" and a.redact == ["ΣΟΠ"]


def test_redact_domain_is_another_own_domain():
    r = _report()
    r.meta["hosts"]["a.shopcdn.gr"] = 4
    anonymize(r, redact=["shopcdn.gr"])
    assert "a.site-2.example" in r.meta["hosts"] and "shopcdn" not in json.dumps(r.to_dict())

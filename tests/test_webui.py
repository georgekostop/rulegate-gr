"""Desktop UI server (rulegate_gr/webui): input validation, token, and one real scan of the bundled test site."""

import json
import time
import urllib.error
import urllib.request

import pytest

from rulegate_gr.webui import App, _safe_name, selftest
from rulegate_gr.webui._targets import normalize_url, resolve


@pytest.mark.parametrize("raw,url", [
    ("www.example.gr", "https://www.example.gr/"),
    ("  https://example.gr/el/  ", "https://example.gr/el/"),
    ("http://127.0.0.1:8000", "http://127.0.0.1:8000/"),
    ("παράδειγμα.gr", "https://παράδειγμα.gr/"),
])
def test_normalize_url_ok(raw, url):
    assert normalize_url(raw) == url


@pytest.mark.parametrize("raw", ["", "https://", "javascript:alert(1)", "file:///C:/x", "www.exa mple.gr", "intranet",
                                 "ftp://example.gr"])
def test_normalize_url_rejects(raw):
    with pytest.raises(ValueError):
        normalize_url(raw)


def test_resolve_demo_and_dirs(tmp_path):
    url, d, cfg, label = resolve({"kind": "demo", "demo": "after"})
    assert url == "" and d.endswith("after") and cfg is None and "μετά" in label
    with pytest.raises(ValueError):
        resolve({"kind": "dir", "dir": str(tmp_path)})          # no index.html
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    assert resolve({"kind": "dir", "dir": str(tmp_path)})[1] == str(tmp_path)
    with pytest.raises(ValueError):
        resolve({"kind": "url", "url": "example.gr", "config": str(tmp_path / "missing.yml")})


def test_safe_name():
    assert _safe_name("www.example.gr_20261118-101010") == "www.example.gr_20261118-101010"
    for bad in ("", "../x", "..\\x", "a/b", "x" * 300):
        assert _safe_name(bad) is None


def test_selftest():
    assert selftest() == 0


def _req(app, path, body=None, token=True):
    r = urllib.request.Request(f"http://127.0.0.1:{app.port}{path}", data=None if body is None else json.dumps(body).encode(),
                               method="GET" if body is None else "POST")
    if token:
        r.add_header("X-Token", app.token)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_api_scan_of_the_test_site(tmp_path, monkeypatch):
    monkeypatch.setenv("RULEGATE_REPORTS_DIR", str(tmp_path))
    app = App()
    app.serve_in_background()
    try:
        assert _req(app, "/api/scan", {"kind": "demo"}, token=False)[0] == 403
        assert _req(app, "/api/scan", {"kind": "url", "url": "not a url"})[0] == 409
        code, j = _req(app, "/api/scan", {"kind": "demo", "demo": "before", "settle": 800})
        assert code == 200, j
        assert _req(app, "/api/scan", {"kind": "demo"})[0] == 409          # one at a time
        t0 = time.time()
        while _req(app, "/api/state")[1]["running"]:
            assert time.time() - t0 < 300
            time.sleep(1)
        st = _req(app, "/api/state")[1]
        assert st["error"] is None, st["error"]
        res = {r["rule_id"]: r["status"] for r in st["result"]["results"]}
        assert st["result"]["blocked"] and res["P1"] == "fail" and res["T1"] == "fail"
        name = st["result"]["ui"]["name"]
        assert (tmp_path / f"{name}.html").exists() and (tmp_path / f"{name}.json").exists()
        hist = _req(app, "/api/history")[1]
        assert hist and hist[0]["name"] == name and hist[0]["blocked"] is True
        assert _req(app, "/api/report?name=" + name)[1]["final_url"].startswith("http://127.0.0.1")
    finally:
        app.close()


def test_bundled_test_site_matches_demo_repo():
    """The UI's one-click test site (rulegate_gr/data/demo) must stay identical to demo_repo/ (CLI, CI, tests)."""
    from pathlib import Path
    repo = Path(__file__).parent.parent
    for bundled, source in (("before", "site"), ("after", "site-fixed")):
        a, b = repo / "rulegate_gr" / "data" / "demo" / bundled, repo / "demo_repo" / source
        files_a = sorted(p.relative_to(a).as_posix() for p in a.rglob("*") if p.is_file())
        files_b = sorted(p.relative_to(b).as_posix() for p in b.rglob("*") if p.is_file())
        assert files_a == files_b, (bundled, files_a, files_b)
        for f in files_a:
            assert (a / f).read_bytes() == (b / f).read_bytes(), f"{bundled}/{f} differs from demo_repo/{source}/{f}"


def test_guide_served_without_token_and_contained():
    """The user guide opens from the app's 'Πώς δουλεύει' link; static files only, no way out of its folder."""
    app = App()
    app.serve_in_background()
    base = f"http://127.0.0.1:{app.port}"
    try:
        page = urllib.request.urlopen(f"{base}/guide/", timeout=10).read().decode("utf-8")
        assert 'id="run"' in page and "Πώς δουλεύει ο έλεγχος" in page
        img = urllib.request.urlopen(f"{base}/guide/img/01_welcome.png", timeout=10)
        assert img.headers["Content-Type"] == "image/png" and img.read(4) == b"\x89PNG"
        assert urllib.request.urlopen(f"{base}/guide", timeout=10).geturl().endswith("/guide/")   # redirect
        ui = urllib.request.urlopen(app.url, timeout=10).read().decode("utf-8")
        assert 'href="/guide/#run"' in ui
        for bad in ("/guide/../webui/__init__.py", "/guide/%2e%2e/rules.yaml", "/guide/img/../../rules.yaml",
                    "/guide/missing.html", "/guide/index.js"):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + bad, timeout=10)
            assert e.value.code in (403, 404)
    finally:
        app.close()


def test_rejects_foreign_host_header_and_sets_no_referrer():
    """DNS rebinding: a request that reaches 127.0.0.1 under another name is refused, even for the public guide."""
    import http.client
    app = App()
    app.serve_in_background()
    try:
        for path in ("/guide/", f"/api/state?t={app.token}", f"/?t={app.token}"):
            c = http.client.HTTPConnection("127.0.0.1", app.port, timeout=10)
            c.request("GET", path, headers={"Host": f"evil.example:{app.port}"})
            assert c.getresponse().status == 421, path
            c.close()
        c = http.client.HTTPConnection("127.0.0.1", app.port, timeout=10)
        c.request("POST", f"/api/ping?t={app.token}", body=b"{}", headers={"Host": "attacker.test"})
        assert c.getresponse().status == 421
        c.close()
        r = urllib.request.urlopen(f"http://localhost:{app.port}/guide/", timeout=10)
        assert r.status == 200 and r.headers["Referrer-Policy"] == "no-referrer"
    finally:
        app.close()


def test_cli_demo_names_match_the_ui(tmp_path, capsys):
    """`rulegate-gr gate --demo NAME`: same scenarios as the app, declared an e-shop without any file, gate exit codes."""
    from rulegate_gr import cli
    from rulegate_gr.webui._targets import DEMO_SCENARIOS
    assert cli.DEMO_NAMES == list(DEMO_SCENARIOS)
    assert cli.main(["gate", "--demo", "after", "--settle", "1500", "--json", str(tmp_path / "a.json")]) == 0
    assert cli.main(["gate", "--demo", "before", "--settle", "1500"]) == 1
    out = capsys.readouterr().out
    assert "πριν τη διόρθωση" in out and "GATE: BLOCKED" in out


def test_scope_flag_replaces_rulegate_yml(tmp_path, monkeypatch):
    """--scope declares who runs the site on the command line: A11Y blocks for an e-shop, only warns when undeclared."""
    import json
    from pathlib import Path
    from rulegate_gr import cli
    monkeypatch.chdir(tmp_path)                      # no rulegate.yml anywhere
    site = Path(__file__).resolve().parent.parent / "rulegate_gr" / "data" / "demo" / "before"
    for scope, want in (("eaa", "blocker"), (None, "warning")):
        out = tmp_path / f"{scope}.json"
        argv = ["scan", "--serve", str(site), "--settle", "1500", "--json", str(out)] + (["--scope", scope] if scope else [])
        cli.main(argv)
        a11y = next(r for r in json.loads(out.read_text(encoding="utf-8"))["results"] if r["rule_id"] == "A11Y")
        assert a11y["status"] == "fail" and a11y["severity"] == want, (scope, a11y["severity"])


def test_python_m_rulegate_gr_starts_the_app():
    """`python -m rulegate_gr` is the one start command of RUN_FROM_SOURCE.md."""
    import subprocess
    import sys
    p = subprocess.run([sys.executable, "-m", "rulegate_gr", "--selftest"], capture_output=True, text=True, timeout=120)
    assert p.returncode == 0 and "gui selftest ok" in p.stdout, p.stderr


def test_requirements_txt_matches_pyproject():
    """requirements.txt pins exactly the runtime dependencies declared in pyproject.toml."""
    import re
    from pathlib import Path
    repo = Path(__file__).resolve().parent.parent
    pins = {line.split("==")[0].strip().lower() for line in (repo / "requirements.txt").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")}
    deps = re.search(r"^dependencies = \[(.*?)\]", (repo / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    declared = {re.match(r'\s*"([A-Za-z0-9_.-]+)', d).group(1).lower() for d in deps.split(",") if d.strip()}
    assert pins == declared, (pins, declared)


def test_one_version_everywhere():
    """The package, the scanner and pyproject.toml report the same version."""
    import re
    from pathlib import Path
    import rulegate_gr
    from rulegate_gr.scanner import __version__
    pyproject = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert rulegate_gr.__version__ == __version__ == re.search(r'^version = "(.+)"', pyproject, re.M).group(1)

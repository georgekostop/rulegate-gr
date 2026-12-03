"""Census: scan many sites (landing page only), resumable, N workers, one JSON per site.

  poetry run python scripts/census.py evaluation/census/sites_gr_1000.txt --out evaluation/census/reports --workers 2

Sites file: one domain or URL per line ("rank<TAB>domain" also accepted, '#' comments ignored).
Each site runs in its own process (rulegate-gr scan --pages 1 --settle 8000 --retries 0) with a hard
timeout; on timeout the whole process tree is killed (Windows: taskkill /T). A site whose JSON or
.error.txt already exists is skipped, so the run can be stopped and resumed at any time.
Navigation errors get up to three fallbacks (variants()): the bare Tranco domain often resolves or
holds a certificate only as "www." (bankofgreece.gr, eett.gr, hellenicparliament.gr), or is HTTP-only;
a 30 s navigation timeout is retried once at 60 s. The JSON keeps the URL that finally loaded.
This is a census (what the tool finds), not ground truth: no human label is attached.
Then: poetry run python scripts/census_summary.py evaluation/census/reports
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

PY = sys.executable


def read_sites(path: Path) -> list[str]:
    out = []
    for ln in path.read_text(encoding="utf-8-sig").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        dom = ln.split("\t")[-1].split(",")[-1].strip()
        if not re.match(r"^https?://", dom, re.I):
            dom = "https://" + dom + "/"
        out.append(dom)
    return out


def slug(url: str) -> str:
    host = re.sub(r"^https?://", "", url, flags=re.I).split("/")[0].lower()
    return re.sub(r"[^a-z0-9.-]+", "_", host).replace(".", "_")


def variants(url: str, err: str) -> list[tuple[str, int]]:
    """Alternative (url, navigation_timeout_ms) attempts after a navigation error, in order."""
    m = re.match(r"^(https?)://([^/]+)(/.*)?$", url, re.I)
    if not m:
        return []
    scheme, host, path = m.group(1).lower(), m.group(2).lower(), m.group(3) or "/"
    if "net::" not in err:
        if re.search(r"Timeout \d+ms exceeded", err):          # slow server, not a dead one
            return [(url, 60000)]
        return []
    out: list[tuple[str, int]] = []
    if not host.startswith("www."):
        out.append((f"https://www.{host}{path}", 30000))
    if re.search(r"ERR_(CERT|SSL)", err) or "NAME_NOT_RESOLVED" in err or "CONNECTION" in err:
        www = host if host.startswith("www.") else f"www.{host}"
        if scheme == "https":
            out.append((f"http://{www}{path}", 30000))
            out.append((f"http://{host}{path}", 30000))
    return out


def _scan_once(url: str, tmp: Path, timeout: int, settle: int, pages: int, nav_timeout: int) -> str:
    """Run one scan subprocess; '' on success (tmp exists), else the last stderr line."""
    args = [PY, "-m", "rulegate_gr.cli", "scan", url, "--pages", str(pages), "--settle", str(settle),
            "--retries", "0", "--timeout", str(nav_timeout), "--max-seconds", str(timeout - 30), "--json", str(tmp)]
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    p = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=flags)
    try:
        _, err = p.communicate(timeout=timeout)
        err = err.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else:
            p.kill()
        try:
            p.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        err = f"timeout after {timeout}s"
    if tmp.exists():
        return ""
    return (err.strip().splitlines() or ["unknown error"])[-1][:200]


def run_one(url: str, out_dir: Path, timeout: int, settle: int, pages: int) -> tuple[str, str, int]:
    js, err_file = out_dir / f"{slug(url)}.json", out_dir / f"{slug(url)}.error.txt"
    tmp = out_dir / f"{slug(url)}.json.part"
    t0 = time.time()
    attempts: list[tuple[str, int]] = [(url, 30000)]
    tried: list[tuple[str, int]] = []
    errors: list[str] = []
    while attempts and len(tried) < 4:
        u, nav = attempts.pop(0)
        tried.append((u, nav))
        err = _scan_once(u, tmp, timeout, settle, pages, nav)
        if not err:
            tmp.replace(js)
            rep = json.loads(js.read_text(encoding="utf-8"))
            st = " ".join(f"{r['rule_id']}={r['status']}" for r in rep["results"])
            via = "" if u == url else f" via {u}"
            return url, f"ok{via} blocked={rep['blocked']} {st}", int(time.time() - t0)
        errors.append(f"{u}: {err}")
        for v in variants(u, err):
            if v not in tried and v not in attempts:
                attempts.append(v)
    err_file.write_text("\n".join(errors), encoding="utf-8")
    return url, f"ERROR {errors[-1]}", int(time.time() - t0)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("sites")
    ap.add_argument("--out", default="evaluation/census/reports")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=240, help="hard limit per site, seconds")
    ap.add_argument("--settle", type=int, default=8000)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0, help="only the first N sites (0 = all)")
    ap.add_argument("--retry-errors", action="store_true", help="re-run sites that have .error.txt")
    a = ap.parse_args(argv)

    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    sites = read_sites(Path(a.sites))
    if a.limit:
        sites = sites[: a.limit]
    todo = []
    for u in sites:
        if (out_dir / f"{slug(u)}.json").exists():
            continue
        if (out_dir / f"{slug(u)}.error.txt").exists() and not a.retry_errors:
            continue
        if a.retry_errors:
            (out_dir / f"{slug(u)}.error.txt").unlink(missing_ok=True)
        todo.append(u)
    print(f"{len(sites)} sites, {len(sites) - len(todo)} already done, {len(todo)} to scan, {a.workers} workers", flush=True)
    t0, done, ok = time.time(), 0, 0
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(run_one, u, out_dir, a.timeout, a.settle, a.pages): u for u in todo}
        for f in as_completed(futs):
            url, msg, secs = f.result()
            done += 1
            ok += msg.startswith("ok")
            el = int(time.time() - t0)
            print(f"[{done}/{len(todo)} {el // 60:>3}m] {url:<40} {secs:>4}s {msg}", flush=True)
    n_json = len(list(out_dir.glob("*.json")))
    n_err = len(list(out_dir.glob("*.error.txt")))
    print(f"\nDONE: {ok}/{done} ok in this run; {n_json} reports and {n_err} errors in {out_dir}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

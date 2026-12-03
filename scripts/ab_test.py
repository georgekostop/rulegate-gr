"""A/B test: two versions of RuleGate GR on the same labelled sites, against human ground truth.

    python scripts/ab_test.py --a PATH_TO_OLD_CODE --b . --out evaluation/ab [--workers 3] [--retest]
    python scripts/ab_test.py --out evaluation/ab --analyse-only
    python scripts/ab_test.py --a . --b . --settle-a 3000 --settle-b 8000 --out evaluation/ab_settle   # same version, two settings

Design
- Each site is scanned by A and by B back to back, in random order per site (seeded), so a site that changes during
  the run changes for both and neither version is favoured by always going first. With --retest, B scans the site a
  second time (B2) for test-retest agreement.
- Each scan is a separate process (`python -m rulegate_gr.cli scan URL --json`) with PYTHONPATH set to that version's
  code and a neutral working directory, so the versions cannot mix.
- Reference labels: evaluation/manual_round3.csv and evaluation/labels.csv. Neither is human judgement (see PROVENANCE):
  they come from an independent automated labeler plus adjudication from recorded evidence. A rule is "positive" when truth is fail; the tool
  is positive when its status is fail (warn / skipped count as not blocking).
- Metrics per rule and overall: accuracy, precision, recall, F1, Cohen's kappa, Wilson 95% CI for accuracy; McNemar's
  exact test on the pairs where exactly one of A and B is right.
Ethics as in the census: each home page is loaded like a new visitor, «Απόρριψη» is clicked, one reload; only
aggregate figures are published (the per-site JSON stays local, outside git).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ["P1", "P2", "P4", "A11Y", "T1", "T2"]
TRUTHS = {"round3": ROOT / "evaluation" / "manual_round3.csv", "labels": ROOT / "evaluation" / "labels.csv"}
# Provenance (checked 19.11.2026): neither set is human-judged. round3: 173/186 rows filled where the tool and the
# independent labeler (evaluation/validation) agreed, 13 adjudicated from recorded evidence; labels: 180 «auto (high)»,
# 12 «auto (medium)», 11 adjudicated, 2 from screenshots. So the figures are agreement with an independent automated
# labeler, and B was tuned on these very sites (in-sample). A human-checked, held-out sample is still owed.
PROVENANCE = {"round3": "173 αυτόματη συμφωνία εργαλείου και ανεξάρτητου labeler + 13 κρίση από τεκμήρια· καμία ανθρώπινη",
              "labels": "αυτόματος ανεξάρτητος labeler (192) + adjudication από τεκμήρια (11) + screenshots (2)· όχι ανθρώπινη"}


def slug(url: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in url.split("://", 1)[-1]).strip("_")[:80]


def scan(code: Path, url: str, out: Path, settle: int, neutral: Path) -> dict:
    env = {**os.environ, "PYTHONPATH": str(code), "PYTHONIOENCODING": "utf-8"}
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, "-m", "rulegate_gr.cli", "scan", url, "--json", str(out),
                            "--settle", str(settle), "--max-seconds", "240"],
                           cwd=neutral, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=330)
        rc, err = p.returncode, (p.stderr or "")[-300:]
    except subprocess.TimeoutExpired:
        rc, err = -1, "timeout"
    return {"url": url, "rc": rc, "ok": out.exists(), "seconds": round(time.time() - t0, 1), "err": "" if out.exists() else err}


def load_truth() -> dict[str, dict[tuple[str, str], str]]:
    out = {}
    for name, path in TRUTHS.items():
        rows = csv.DictReader(open(path, encoding="utf-8-sig"))
        out[name] = {(r["url"], r["rule"]): r["truth"].strip().lower() for r in rows
                     if r.get("truth", "").strip().lower() in ("pass", "fail") and r["rule"] in RULES}
    return out


def run(args) -> None:
    truth = load_truth()
    sites = sorted({u for t in truth.values() for u, _ in t})
    out = Path(args.out).resolve()   # scans run from a neutral cwd: the --json path must be absolute
    arms ={"A": Path(args.a).resolve(), "B": Path(args.b).resolve()}
    for arm in list(arms) + (["B2"] if args.retest else []):
        (out / arm).mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    neutral = Path(tempfile.mkdtemp(prefix="rg_ab_"))
    log = []

    def one_site(url):
        order = ["A", "B"]
        rng_local = random.Random(f"{args.seed}:{url}")
        rng_local.shuffle(order)
        if args.retest:
            order.append("B2")
        res = []
        for arm in order:
            f = out / arm / f"{slug(url)}.json"
            if f.exists():
                res.append({"url": url, "arm": arm, "ok": True, "cached": True, "order": order.index(arm)})
                continue
            settle = args.settle_b if arm in ("B", "B2") else args.settle_a
            r = scan(arms["B" if arm == "B2" else arm], url, f, settle, neutral)
            res.append({**r, "arm": arm, "order": order.index(arm)})
        return res

    rng.shuffle(sites)
    started = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(one_site, u): u for u in sites}
        for k, fu in enumerate(as_completed(futs), 1):
            res = fu.result()
            log += res
            bad = [r["arm"] for r in res if not r.get("ok")]
            print(f"[{k}/{len(sites)}] {datetime.now():%H:%M:%S} {'ok' if not bad else 'missing ' + ','.join(bad)}"
                  f"  ({(time.time() - started) / 60:.1f} min)", flush=True)
    (out / "run_log.json").write_text(json.dumps({"seed": args.seed, "settle_a": args.settle_a, "settle_b": args.settle_b, "a": str(arms["A"]),
                                                   "b": str(arms["B"]), "finished": datetime.now().isoformat(timespec="seconds"),
                                                   "scans": log}, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- analysis
def tool_status(out: Path, arm: str, url: str) -> dict[str, str] | None:
    f = out / arm / f"{slug(url)}.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    if (d.get("meta") or {}).get("challenge"):
        return None
    return {r["rule_id"]: r["status"] for r in d.get("results", [])}, d.get("tool_version") or (d.get("meta") or {}).get("tool_version")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(c - h, 3), round(c + h, 3))


def metrics(pairs: list[tuple[bool, bool]]) -> dict:
    tp = sum(t and p for t, p in pairs); tn = sum((not t) and (not p) for t, p in pairs)
    fp = sum((not t) and p for t, p in pairs); fn = sum(t and (not p) for t, p in pairs)
    n = len(pairs)
    acc = (tp + tn) / n if n else float("nan")
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if tp and (prec + rec) else (0.0 if (tp + fp) and (tp + fn) else float("nan"))
    pe = ((tp + fp) * (tp + fn) + (tn + fn) * (tn + fp)) / (n * n) if n else float("nan")
    kappa = (acc - pe) / (1 - pe) if n and pe != 1 else float("nan")
    r = lambda x: None if x != x else round(x, 3)  # noqa: E731
    return {"n": n, "tp": tp, "fp": fp, "fn": fn, "tn": tn, "accuracy": r(acc), "accuracy_ci95": wilson(tp + tn, n),
            "precision": r(prec), "recall": r(rec), "f1": r(f1), "kappa": r(kappa)}


def mcnemar(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value: b = only A right, c = only B right."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return round(min(1.0, 2 * p), 4)


def analyse(out: Path) -> dict:
    truth = load_truth()
    report = {"generated": datetime.now().isoformat(timespec="seconds"), "truth_sets": {}, "retest": None}
    for tname, t in truth.items():
        rows = []
        for (url, rule), tv in t.items():
            a, b = tool_status(out, "A", url), tool_status(out, "B", url)
            if not a or not b or rule not in a[0] or rule not in b[0]:
                continue
            rows.append((rule, tv == "fail", a[0][rule] == "fail", b[0][rule] == "fail"))
        per = {}
        for rule in RULES + ["ALL"]:
            sub = [x for x in rows if rule == "ALL" or x[0] == rule]
            if not sub:
                continue
            ma = metrics([(t_, a_) for _, t_, a_, _ in sub])
            mb = metrics([(t_, b_) for _, t_, _, b_ in sub])
            only_a = sum((a_ == t_) and (b_ != t_) for _, t_, a_, b_ in sub)
            only_b = sum((b_ == t_) and (a_ != t_) for _, t_, a_, b_ in sub)
            per[rule] = {"A": ma, "B": mb, "only_A_right": only_a, "only_B_right": only_b, "mcnemar_p": mcnemar(only_a, only_b)}
        report["truth_sets"][tname] = {"pairs": len(rows), "sites": len({u for (u, _r) in t}), "provenance": PROVENANCE.get(tname, ""),
                                       "rules": per}
    # test-retest: B vs B2 on every rule of every site that both scanned
    if (out / "B2").exists():
        agree = tot = 0
        by_rule = {r: [0, 0] for r in RULES}
        for f in (out / "B2").glob("*.json"):
            b, b2 = out / "B" / f.name, f
            if not b.exists():
                continue
            s1 = {r["rule_id"]: r["status"] for r in json.loads(b.read_text(encoding="utf-8"))["results"]}
            s2 = {r["rule_id"]: r["status"] for r in json.loads(b2.read_text(encoding="utf-8"))["results"]}
            for r in RULES:
                if r in s1 and r in s2:
                    tot += 1; agree += s1[r] == s2[r]
                    by_rule[r][0] += s1[r] == s2[r]; by_rule[r][1] += 1
        report["retest"] = {"pairs": tot, "agreement": round(agree / tot, 3) if tot else None,
                            "by_rule": {r: round(a / n, 3) if n else None for r, (a, n) in by_rule.items()}}
    log = out / "run_log.json"
    if log.exists():
        lg = json.loads(log.read_text(encoding="utf-8"))
        report["run"] = {k: lg.get(k) for k in ("seed", "settle", "settle_a", "settle_b", "a", "b", "finished")}
        for k in ("a", "b"):   # folder name only: no local paths (user name) in a committed file
            report["run"][k] = Path(report["run"][k]).name if report["run"].get(k) else None
        report["run"]["scans"] = len(lg["scans"])
        report["run"]["failed_scans"] = sum(not s.get("ok") for s in lg["scans"])
    (out / "ab_results.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a"); ap.add_argument("--b", default=str(ROOT))
    ap.add_argument("--out", default=str(ROOT / "evaluation" / "ab"))
    ap.add_argument("--workers", type=int, default=3); ap.add_argument("--settle", type=int, default=3000)
    ap.add_argument("--settle-a", type=int, help="settle ms for arm A (default --settle)")
    ap.add_argument("--settle-b", type=int, help="settle ms for arm B and B2 (default --settle)")
    ap.add_argument("--seed", type=int, default=20261119); ap.add_argument("--retest", action="store_true")
    ap.add_argument("--analyse-only", action="store_true")
    args = ap.parse_args()
    args.settle_a = args.settle_a or args.settle
    args.settle_b = args.settle_b or args.settle
    if not args.analyse_only:
        run(args)
    rep = analyse(Path(args.out))
    for tname, ts in rep["truth_sets"].items():
        print(f"\n== truth: {tname} ({ts['pairs']} pairs, {ts['sites']} sites)")
        for rule, v in ts["rules"].items():
            print(f"{rule:5} A acc {v['A']['accuracy']} F1 {v['A']['f1']} κ {v['A']['kappa']} | "
                  f"B acc {v['B']['accuracy']} F1 {v['B']['f1']} κ {v['B']['kappa']} | McNemar p={v['mcnemar_p']}")
    if rep.get("retest"):
        print("\nretest agreement:", rep["retest"])


if __name__ == "__main__":
    main()

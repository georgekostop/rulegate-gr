"""Evaluation (Day 19): precision / recall per rule against hand labels.

labels.csv columns: url, rule, truth, note
  truth = fail  -> the site really violates the rule (positive)
  truth = pass  -> it does not (negative)
Predictions come from JSON reports (rulegate-gr scan --json). A "warn" is
counted as negative by default (the gate does not block on it); pass
warn_as="fail" to count it as positive.
"""

from __future__ import annotations

import csv
import sys
import json
from pathlib import Path
from urllib.parse import urlparse


def slug(url: str) -> str:
    u = urlparse(url)
    return (u.hostname or url).replace(".", "_") + (u.path.strip("/").replace("/", "_") and "_" + u.path.strip("/").replace("/", "_"))


def load_labels(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("url") and r.get("rule")]
    blank = [r for r in rows if not (r.get("truth") or "").strip()]
    if blank:
        print(f"labels: {len(blank)} γραμμές χωρίς truth παραλείπονται "
              f"({', '.join(sorted({r['rule'] for r in blank}))})", file=sys.stderr)
        rows = [r for r in rows if (r.get("truth") or "").strip()]
    for r in rows:
        r["truth"] = r["truth"].strip().lower()
        if r["truth"] not in ("fail", "pass"):
            raise ValueError(f"truth must be fail|pass: {r}")
    return rows


def predictions_from_reports(report_dir: str | Path) -> dict[str, dict[str, str]]:
    """{url: {rule: status}} from every *.json in the directory."""
    out: dict[str, dict[str, str]] = {}
    for p in Path(report_dir).glob("*.json"):
        with open(p, encoding="utf-8") as f:
            rep = json.load(f)
        if rep.get("meta", {}).get("challenge"):
            continue  # the site blocked the headless browser: no prediction, counted as "missing"
        statuses = {r["rule_id"]: r["status"] for r in rep["results"]}
        out[rep["url"]] = statuses
        out[rep.get("final_url", rep["url"])] = statuses
    return out


def metrics(labels: list[dict], predictions: dict[str, dict[str, str]], warn_as: str = "pass") -> dict:
    """-> {rule: {tp, fp, fn, tn, precision, recall, f1, n, missing}, "_all": {...}}"""
    per: dict[str, dict] = {}
    for lab in labels:
        rule = lab["rule"]
        m = per.setdefault(rule, {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "missing": 0, "n": 0})
        status = predictions.get(lab["url"], {}).get(rule)
        if status is None:
            m["missing"] += 1
            continue
        pred_pos = status == "fail" or (status == "warn" and warn_as == "fail")
        truth_pos = lab["truth"] == "fail"
        m["n"] += 1
        key = "tp" if pred_pos and truth_pos else "fp" if pred_pos else "fn" if truth_pos else "tn"
        m[key] += 1
    tot = {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "missing": 0, "n": 0}
    for m in per.values():
        for k in tot:
            tot[k] += m[k]
    per["_all"] = tot
    for m in per.values():
        p = m["tp"] / (m["tp"] + m["fp"]) if m["tp"] + m["fp"] else None
        r = m["tp"] / (m["tp"] + m["fn"]) if m["tp"] + m["fn"] else None
        m["precision"], m["recall"] = p, r
        m["f1"] = (2 * p * r / (p + r)) if p and r else (0.0 if p is not None and r is not None else None)
    return per


def table(per: dict) -> str:
    def fmt(x):
        return "—" if x is None else f"{x:.2f}"
    lines = [f"{'κανόνας':<7}{'n':>4}{'TP':>4}{'FP':>4}{'FN':>4}{'TN':>4}{'prec':>7}{'rec':>7}{'F1':>7}{'χωρίς':>7}"]
    for rule, m in per.items():
        name = "ΟΛΑ" if rule == "_all" else rule
        lines.append(f"{name:<7}{m['n']:>4}{m['tp']:>4}{m['fp']:>4}{m['fn']:>4}{m['tn']:>4}"
                     f"{fmt(m['precision']):>7}{fmt(m['recall']):>7}{fmt(m['f1']):>7}{m['missing']:>7}")
    return "\n".join(lines)

"""Repeat a scan N times and check the verdicts do not move (Day 13).

Success criterion: identical per-rule status across 5 runs.
Instability usually means a timing race (tracker fires at 3.2 s with a 3 s
settle) or a site that A/B-tests its banner; both are worth knowing before
putting the gate in CI.
"""

from __future__ import annotations

from .scanner import scan


def run_many(url: str, runs: int = 5, **scan_kw) -> dict:
    """-> {"url", "runs", "statuses": {rule: [status per run]}, "stable": bool,
           "unstable": {rule: [statuses]}, "blocked": [bool per run]}"""
    statuses: dict[str, list[str]] = {}
    blocked: list[bool] = []
    for _ in range(runs):
        rep = scan(url, **scan_kw)
        blocked.append(bool(rep.blockers))
        for r in rep.results:
            statuses.setdefault(r.rule_id, []).append(r.status)
    unstable = {rule: s for rule, s in statuses.items() if len(set(s)) > 1}
    return {"url": url, "runs": runs, "statuses": statuses, "blocked": blocked,
            "stable": not unstable and len(set(blocked)) <= 1, "unstable": unstable}


def summarize(result: dict) -> str:
    runs = result["runs"]
    head = f"{'κανόνας':<6} " + " ".join(f"run{i + 1:<4}" for i in range(runs)) + "  σταθερό"
    lines = [head]
    for rule, s in result["statuses"].items():
        ok = "ναι" if len(set(s)) == 1 else "ΟΧΙ"
        lines.append(f"{rule:<6} " + " ".join(f"{x:<7}" for x in s) + f"  {ok}")
    gate = " ".join("BLOCK" if b else "pass " for b in result["blocked"])
    lines.append(f"{'gate':<6} {gate}")
    lines.append("")
    lines.append("ΣΤΑΘΕΡΟ: ίδιο αποτέλεσμα σε όλες τις επαναλήψεις" if result["stable"]
                 else f"ΑΣΤΑΘΕΣ: {', '.join(result['unstable'])} αλλάζουν μεταξύ επαναλήψεων")
    return "\n".join(lines)

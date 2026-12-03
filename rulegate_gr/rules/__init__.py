"""Rule registry. Each rule: check(ctx) -> (status, findings)."""

from . import a11y, p1, p2, p4, t1, t2

REGISTRY = {
    "P1": p1.check,
    "P2": p2.check,
    "P4": p4.check,
    "A11Y": a11y.check,
    "T1": t1.check,
    "T2": t2.check,
}

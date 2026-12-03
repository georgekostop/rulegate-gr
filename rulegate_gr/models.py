from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

PASS, FAIL, WARN, INFO, SKIPPED = "pass", "fail", "warn", "info", "skipped"

_CATALOG_PATH = Path(__file__).with_name("rules.yaml")


def load_catalog() -> dict:
    with _CATALOG_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["rules"]


@dataclass
class Finding:
    message: str
    detail: dict = field(default_factory=dict)


@dataclass
class RuleResult:
    rule_id: str
    title: str
    legal_basis: list[str]
    severity: str
    status: str
    findings: list[Finding] = field(default_factory=list)

    @property
    def is_blocking(self) -> bool:
        return self.severity == "blocker" and self.status == FAIL


@dataclass
class Report:
    url: str
    final_url: str
    scanned_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    results: list[RuleResult] = field(default_factory=list)
    meta: dict = field(default_factory=dict)  # scan evidence: banner, reject click

    def result(self, rule_id: str) -> str:
        for r in self.results:
            if r.rule_id == rule_id:
                return r.status
        raise KeyError(rule_id)

    def get(self, rule_id: str) -> RuleResult:
        return next(r for r in self.results if r.rule_id == rule_id)

    @property
    def blockers(self) -> list[RuleResult]:
        return [r for r in self.results if r.is_blocking]

    @classmethod
    def from_dict(cls, d: dict) -> "Report":
        """A saved JSON report back into a Report (to render it again, e.g. as the simple report)."""
        results = [RuleResult(r["rule_id"], r.get("title", ""), list(r.get("legal_basis") or []), r.get("severity", ""),
                              r["status"], [Finding(f.get("message", ""), dict(f.get("detail") or {}))
                                            for f in r.get("findings") or []])
                   for r in d.get("results") or []]
        return cls(d.get("url", ""), d.get("final_url", ""), d.get("scanned_at", ""), results, dict(d.get("meta") or {}))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["blocked"] = bool(self.blockers)
        return d

"""Per-site configuration: rulegate.yml (Day 11).

A site owner may tune the gate without touching the rule catalog:

    severity:            # override the catalog severity of a rule
      A11Y: warning      # blocker | warning | info
    disable: [T2]        # rules reported as "skipped"
    essential_cookies:   # cookie names (fnmatch patterns) that are strictly
      - my_session       # necessary on THIS site -> never counted by P1/P4
    tracking_cookies:    # names the site KNOWS are tracking (e.g. in-house analytics)
      - acme_track_*     # -> always counted as tracking by P1/P4
      - shop_cart_*
    pages: 5             # default for --pages
    settle_ms: 3000      # default for --settle
    a11y_scope: public   # public | eaa | none | auto: who runs this site, so the A11Y severity follows the law
                         # (public body: ν. 4727/2020 άρθρα 36-47; EAA service: ν. 4994/2022). Undeclared = warning.

Lookup order: --config FILE, else ./rulegate.yml, else ./rulegate.yaml, else defaults.
The catalog itself (rules.yaml) is never overridden in the other direction:
a site cannot make a "warning" rule a "blocker" by accident, but it may; all
three levels are allowed both ways and the report records which file applied.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .models import load_catalog

SEVERITIES = ("blocker", "warning", "info")
DEFAULT_NAMES = ("rulegate.yml", "rulegate.yaml")


class ConfigError(ValueError):
    pass


@dataclass
class Config:
    severity: dict[str, str] = field(default_factory=dict)
    disable: list[str] = field(default_factory=list)
    essential_cookies: list[str] = field(default_factory=list)
    tracking_cookies: list[str] = field(default_factory=list)
    pages: int | None = None
    settle_ms: int | None = None
    mobile: bool = False
    include_subdomains: bool = False
    # A11Y legal scope as declared by the owner: public | eaa | none (| always | never | auto); None = undeclared -> warning
    a11y_scope: str | None = None
    source: str | None = None  # path the config came from, None = defaults

    def is_essential(self, cookie_name: str) -> bool:
        return any(fnmatch.fnmatchcase(cookie_name, pat) for pat in self.essential_cookies)

    def is_tracking(self, cookie_name: str) -> bool:
        return any(fnmatch.fnmatchcase(cookie_name, pat) for pat in self.tracking_cookies)

    def severity_of(self, rule_id: str, catalog_severity: str) -> str:
        return self.severity.get(rule_id, catalog_severity)

    def to_dict(self) -> dict:
        return {"source": self.source, "severity": dict(self.severity), "disable": list(self.disable),
                "essential_cookies": list(self.essential_cookies), "tracking_cookies": list(self.tracking_cookies),
                "pages": self.pages, "settle_ms": self.settle_ms,
                "mobile": self.mobile, "include_subdomains": self.include_subdomains,
                "a11y_scope": self.a11y_scope}


def _as_list(v, key: str) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        return v
    raise ConfigError(f"rulegate.yml: '{key}' πρέπει να είναι λίστα από strings")


def parse(data: dict | None, source: str | None = None) -> Config:
    data = data or {}
    if not isinstance(data, dict):
        raise ConfigError("rulegate.yml: το περιεχόμενο πρέπει να είναι mapping")
    known = set(load_catalog())
    unknown_keys = set(data) - {"severity", "disable", "essential_cookies", "tracking_cookies", "pages", "settle_ms",
                                "mobile", "include_subdomains", "a11y_scope"}
    if unknown_keys:
        raise ConfigError(f"rulegate.yml: άγνωστα κλειδιά {sorted(unknown_keys)}")

    severity = data.get("severity") or {}
    if not isinstance(severity, dict):
        raise ConfigError("rulegate.yml: 'severity' πρέπει να είναι mapping κανόνας -> επίπεδο")
    for rule, level in severity.items():
        if rule not in known:
            raise ConfigError(f"rulegate.yml: άγνωστος κανόνας '{rule}' στο severity (γνωστοί: {sorted(known)})")
        if level not in SEVERITIES:
            raise ConfigError(f"rulegate.yml: severity '{level}' για {rule}; επιτρεπτά: {SEVERITIES}")

    disable = _as_list(data.get("disable"), "disable")
    for rule in disable:
        if rule not in known:
            raise ConfigError(f"rulegate.yml: άγνωστος κανόνας '{rule}' στο disable")

    pages = data.get("pages")
    settle = data.get("settle_ms")
    if pages is not None and (not isinstance(pages, int) or pages < 1):
        raise ConfigError("rulegate.yml: 'pages' πρέπει να είναι ακέραιος >= 1")
    if settle is not None and (not isinstance(settle, int) or settle < 0):
        raise ConfigError("rulegate.yml: 'settle_ms' πρέπει να είναι ακέραιος >= 0")
    for flag in ("mobile", "include_subdomains"):
        if flag in data and not isinstance(data[flag], bool):
            raise ConfigError(f"rulegate.yml: '{flag}' πρέπει να είναι true/false")
    a11y_scope = data.get("a11y_scope")
    if a11y_scope is not None and a11y_scope not in ("public", "eaa", "none", "always", "never", "auto"):
        raise ConfigError("rulegate.yml: 'a11y_scope' πρέπει να είναι public | eaa | none (ή auto για ευρετική ένδειξη)")

    return Config(severity=dict(severity), disable=disable,
                  essential_cookies=_as_list(data.get("essential_cookies"), "essential_cookies"),
                  tracking_cookies=_as_list(data.get("tracking_cookies"), "tracking_cookies"),
                  pages=pages, settle_ms=settle, mobile=bool(data.get("mobile", False)),
                  include_subdomains=bool(data.get("include_subdomains", False)),
                  a11y_scope=None if a11y_scope in (None, "auto") else a11y_scope, source=source)


def load(path: str | Path | None = None, cwd: str | Path | None = None) -> Config:
    """Explicit path, else the first rulegate.yml / rulegate.yaml in cwd, else defaults."""
    if path is not None:
        p = Path(path)
        if not p.is_file():
            raise ConfigError(f"δεν βρέθηκε το αρχείο ρυθμίσεων: {p}")
    else:
        base = Path(cwd) if cwd else Path.cwd()
        p = next((base / n for n in DEFAULT_NAMES if (base / n).is_file()), None)
        if p is None:
            return Config()
    with p.open(encoding="utf-8") as f:
        try:
            data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise ConfigError(f"{p}: μη έγκυρο YAML: {e}") from e
    return parse(data, source=str(p))

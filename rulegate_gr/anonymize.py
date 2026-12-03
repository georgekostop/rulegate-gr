"""Reports that do not name the site: --anonymize.

A finding is an indication about one page at one moment, not a ruling, and a report that names a business next to
«ένδειξη παραβίασης» reads as an accusation once it leaves your desk. With --anonymize the scanned site becomes a
pseudonym in everything the report writes (URL, hosts, cookie domains, HTML snippets, banner text):

    www.shop.gr       -> www.site.example
    .shop.gr (cookie) -> .site.example
    «Shop», _shop_sid -> «site», _site_sid

Third parties (Google, Meta…) keep their names: they are what the report is about. A brand the domain does not spell
(a Greek name) is added with --redact WORD; a domain of its own (a CDN, scdn.gr) with --redact DOMAIN, which
becomes site-2.example, site-3.example… `.example` is reserved (RFC 2606) and never resolves.
"""

from __future__ import annotations

import re
from dataclasses import fields, is_dataclass
from urllib.parse import urlparse

DEFAULT_LABEL = "site.example"
_SECOND_LEVEL = {"com", "gov", "org", "edu", "net", "co", "ac"}
_HOST = re.compile(r"(?<![\w-])((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w-])", re.I)


def registrable(host: str) -> str:
    host = host.lower().strip(".").split(":")[0]
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in _SECOND_LEVEL:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


class Anonymizer:
    def __init__(self, url: str, label: str = DEFAULT_LABEL, redact: list[str] | tuple = ()):
        self.domain = registrable(urlparse(url if "//" in url else "//" + url).hostname or url)
        self.label = label or DEFAULT_LABEL
        word, _, tld = self.label.partition(".")
        self.domains = {self.domain: self.label}
        for extra in (r for r in redact if "." in r):
            self.domains.setdefault(registrable(extra), f"{word}-{len(self.domains) + 1}.{tld or 'example'}")
        stem = self.domain.split(".")[0]
        words = [w for w in [stem, *(r for r in redact if "." not in r)] if w and len(w) >= 3]
        self._words = re.compile("|".join(re.escape(w) for w in sorted(set(words), key=len, reverse=True)), re.I) \
            if words else None
        self._word = word

    def _host(self, m: re.Match) -> str:
        host = m.group(1)
        dom = registrable(host)
        if dom not in self.domains:
            return host
        return host[: len(host) - len(dom)] + self.domains[dom]  # keeps "www." / "cdn." 

    def text(self, s: str) -> str:
        s = _HOST.sub(self._host, s)
        return self._words.sub(self._word, s) if self._words else s

    def value(self, v):
        if isinstance(v, str):
            return self.text(v)
        if isinstance(v, dict):
            return {self.value(k): self.value(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return type(v)(self.value(x) for x in v)
        if is_dataclass(v) and not isinstance(v, type):
            for f in fields(v):
                setattr(v, f.name, self.value(getattr(v, f.name)))
            return v
        return v


def label_for(kind: str | None) -> str:
    """«e-shop», «Ειδησεογραφικό site» -> e-shop.example, ειδησεογραφικό-site.example; empty -> site.example."""
    word = re.sub(r"[^\w-]+", "-", (kind or "").strip().lower()).strip("-_")[:30]
    return f"{word}.example" if word else DEFAULT_LABEL


def anonymize(report, label: str = DEFAULT_LABEL, redact: list[str] | tuple = ()):
    """Rewrite the report in place so that it does not name the scanned site; returns it."""
    a = Anonymizer(report.final_url or report.url, label, redact)
    a.value(report)
    report.meta["anonymized"] = True
    return report

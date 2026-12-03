"""T2 — AI-generated images should be labelled for the visitor (AI Act 50(2), 50(4)).

Art. 50(2) obliges the *provider* of the generative system to mark outputs
in a machine-readable way (C2PA / IPTC digitalSourceType). Art. 50(4)
obliges the *deployer* to disclose deep fakes. A website that publishes an
image carrying an AI provenance mark but no human-visible label is the gap
this rule surfaces. Severity is "warning": the human label is not an
explicit obligation for every image, so the gate never blocks on it.

  image marked AI (C2PA or IPTC) and no visible AI label   -> WARN
  image marked AI and labelled (alt/figcaption/nearby)      -> PASS (reported)
  C2PA present, source type not AI (e.g. camera)            -> PASS (reported as provenance)
  no provenance anywhere                                    -> PASS
"""

from __future__ import annotations

import re
import unicodedata

from ..ai import AI_LABEL
from ..models import PASS, WARN, Finding

_LABEL = re.compile(AI_LABEL)


def _norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def _tail(src: str) -> str:
    return src.rsplit("/", 1)[-1][:60] or src[:60]


def check(ctx) -> tuple[str, list[Finding]]:
    findings: list[Finding] = []
    unlabeled = 0
    for im in ctx.images:
        if not (im.get("c2pa") or im.get("digital_source_type")):
            continue
        labelled = bool(_LABEL.search(_norm(im["labels"])))
        detail = {
            "src": im["src"][:200], "format": im["format"], "c2pa": im["c2pa"],
            "digital_source_type": im["digital_source_type"], "ai": im["ai"],
            "alt": im["alt"][:120], "labelled": labelled, "third_party": ctx.is_third_party(im["host"]),
        }
        if im["ai"] and not labelled:
            unlabeled += 1
            findings.append(Finding(
                f"Εικόνα «{_tail(im['src'])}» φέρει σήμανση AI ({im['digital_source_type']}, "
                f"{'C2PA' if im['c2pa'] else 'IPTC/XMP'}) αλλά καμία ορατή επισήμανση για τον επισκέπτη", detail))
        elif im["ai"]:
            findings.append(Finding(
                f"Εικόνα «{_tail(im['src'])}» με σήμανση AI και ορατή επισήμανση", detail))
        else:
            findings.append(Finding(
                f"Εικόνα «{_tail(im['src'])}» με C2PA προέλευση ({im['digital_source_type'] or 'χωρίς source type'}), όχι AI",
                detail))

    if unlabeled:
        return WARN, findings
    if not findings:
        n = len(ctx.images)
        return PASS, [Finding(f"Καμία σήμανση AI (C2PA/IPTC) σε {n} εικόν{'α' if n == 1 else 'ες'}",
                              {"images_checked": n})]
    return PASS, findings

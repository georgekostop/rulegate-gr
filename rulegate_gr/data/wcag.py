"""WCAG 2.1 → EN 301 549 → EAA mapping (Day 9).

axe-core tags each rule with the WCAG success criteria it tests, e.g.
``wcag111`` = SC 1.1.1, ``wcag1412`` = SC 1.4.12, plus a level tag
(``wcag2a``, ``wcag2aa``, ``wcag21a``, ``wcag21aa``, ...).

EN 301 549 (v3.2.1, the harmonised standard under the EAA and under
Directive 2016/2102) restates every WCAG 2.1 A/AA criterion in clause 9
with the same numbering: SC x.y.z -> clause 9.x.y.z. That is the whole
legal bridge: an axe finding -> a WCAG SC -> an EN 301 549 clause -> an
EAA accessibility requirement.

Scope: WCAG 2.1 levels A and AA only. AAA, WCAG 2.2 and axe
"best-practice" rules are not legal requirements and are ignored.
"""

from __future__ import annotations

import re

WCAG_TAG = re.compile(r"^wcag(\d)(\d)(\d+)$")

IN_SCOPE_LEVEL_TAGS = {"wcag2a": "A", "wcag2aa": "AA", "wcag21a": "A", "wcag21aa": "AA"}
OUT_OF_SCOPE_TAGS = {"best-practice", "experimental", "wcag2aaa", "wcag21aaa"}

# SC -> (level, Greek title). All 50 WCAG 2.1 A/AA criteria.
SUCCESS_CRITERIA: dict[str, tuple[str, str]] = {
    "1.1.1": ("A", "Μη κειμενικό περιεχόμενο"),
    "1.2.1": ("A", "Μόνο ήχος και μόνο βίντεο (προηχογραφημένα)"),
    "1.2.2": ("A", "Υπότιτλοι (προηχογραφημένοι)"),
    "1.2.3": ("A", "Ακουστική περιγραφή ή εναλλακτικό μέσο"),
    "1.2.4": ("AA", "Υπότιτλοι (ζωντανά)"),
    "1.2.5": ("AA", "Ακουστική περιγραφή (προηχογραφημένη)"),
    "1.3.1": ("A", "Πληροφορίες και σχέσεις"),
    "1.3.2": ("A", "Ακολουθία με νόημα"),
    "1.3.3": ("A", "Αισθητηριακά χαρακτηριστικά"),
    "1.3.4": ("AA", "Προσανατολισμός"),
    "1.3.5": ("AA", "Προσδιορισμός σκοπού εισόδου"),
    "1.4.1": ("A", "Χρήση χρώματος"),
    "1.4.2": ("A", "Έλεγχος ήχου"),
    "1.4.3": ("AA", "Αντίθεση (ελάχιστη)"),
    "1.4.4": ("AA", "Αλλαγή μεγέθους κειμένου"),
    "1.4.5": ("AA", "Εικόνες κειμένου"),
    "1.4.10": ("AA", "Αναδιάταξη"),
    "1.4.11": ("AA", "Αντίθεση μη κειμενικού περιεχομένου"),
    "1.4.12": ("AA", "Απόσταση κειμένου"),
    "1.4.13": ("AA", "Περιεχόμενο κατά την αιώρηση ή την εστίαση"),
    "2.1.1": ("A", "Πληκτρολόγιο"),
    "2.1.2": ("A", "Χωρίς παγίδα πληκτρολογίου"),
    "2.1.4": ("A", "Συντομεύσεις με χαρακτήρες"),
    "2.2.1": ("A", "Ρυθμιζόμενος χρόνος"),
    "2.2.2": ("A", "Παύση, διακοπή, απόκρυψη"),
    "2.3.1": ("A", "Τρεις αναλαμπές ή κάτω από το όριο"),
    "2.4.1": ("A", "Παράκαμψη τμημάτων"),
    "2.4.2": ("A", "Τίτλος σελίδας"),
    "2.4.3": ("A", "Σειρά εστίασης"),
    "2.4.4": ("A", "Σκοπός συνδέσμου (στο πλαίσιο)"),
    "2.4.5": ("AA", "Πολλαπλοί τρόποι"),
    "2.4.6": ("AA", "Επικεφαλίδες και ετικέτες"),
    "2.4.7": ("AA", "Ορατή εστίαση"),
    "2.5.1": ("A", "Χειρονομίες δείκτη"),
    "2.5.2": ("A", "Ακύρωση δείκτη"),
    "2.5.3": ("A", "Ετικέτα στο όνομα"),
    "2.5.4": ("A", "Ενεργοποίηση με κίνηση"),
    "3.1.1": ("A", "Γλώσσα σελίδας"),
    "3.1.2": ("AA", "Γλώσσα τμημάτων"),
    "3.2.1": ("A", "Κατά την εστίαση"),
    "3.2.2": ("A", "Κατά την εισαγωγή"),
    "3.2.3": ("AA", "Συνεπής πλοήγηση"),
    "3.2.4": ("AA", "Συνεπής αναγνώριση"),
    "3.3.1": ("A", "Αναγνώριση σφάλματος"),
    "3.3.2": ("A", "Ετικέτες ή οδηγίες"),
    "3.3.3": ("AA", "Υπόδειξη σφάλματος"),
    "3.3.4": ("AA", "Πρόληψη σφαλμάτων (νομικά, οικονομικά, δεδομένα)"),
    "4.1.1": ("A", "Συντακτική ανάλυση"),
    "4.1.2": ("A", "Όνομα, ρόλος, τιμή"),
    "4.1.3": ("AA", "Μηνύματα κατάστασης"),
}

EN_301_549_VERSION = "EN 301 549 v3.2.1"


def tag_to_sc(tag: str) -> str | None:
    """'wcag111' -> '1.1.1', 'wcag1412' -> '1.4.12', anything else -> None."""
    m = WCAG_TAG.match(tag)
    return f"{m[1]}.{m[2]}.{m[3]}" if m else None


def en301549_clause(sc: str) -> str:
    """WCAG 2.1 SC x.y.z -> EN 301 549 clause 9.x.y.z (web content)."""
    return f"9.{sc}"


def level_of(tags: list[str]) -> str | None:
    """'A' / 'AA' from axe tags, None when the rule is not a WCAG 2.1 A/AA requirement."""
    levels = {IN_SCOPE_LEVEL_TAGS[t] for t in tags if t in IN_SCOPE_LEVEL_TAGS}
    if not levels:
        return None
    return "A" if "A" in levels else "AA"


def in_scope(tags: list[str]) -> bool:
    """True when an axe rule is a WCAG 2.1 A/AA requirement (= EN 301 549 clause 9)."""
    if any(t in OUT_OF_SCOPE_TAGS for t in tags):
        return False
    return level_of(tags) is not None and any(tag_to_sc(t) in SUCCESS_CRITERIA for t in tags)


def criteria_of(tags: list[str]) -> list[dict]:
    """All in-scope success criteria an axe rule tests, with their legal chain."""
    out = []
    for t in tags:
        sc = tag_to_sc(t)
        if sc is None or sc not in SUCCESS_CRITERIA:
            continue
        level, title = SUCCESS_CRITERIA[sc]
        out.append({"sc": sc, "level": level, "title": title,
                    "en301549": en301549_clause(sc)})
    return out


def legal_chain(criteria: list[dict]) -> str:
    """Human-readable chain for one finding, e.g.
    'WCAG 2.1 SC 1.1.1 (A) Μη κειμενικό περιεχόμενο → EN 301 549 §9.1.1.1'."""
    return "; ".join(
        f"WCAG 2.1 SC {c['sc']} ({c['level']}) {c['title']} → {EN_301_549_VERSION} §{c['en301549']}"
        for c in criteria)

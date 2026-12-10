"""Simple report: the same scan in plain Greek, for a reader who is not a lawyer or a developer.

Three groups, as in the full report: «Ενδείξεις παραβίασης» (the code found something specific),
«Θέλουν ανθρώπινη κρίση» (the tool saw the fact, the law needs interpreting) and «Εντάξει».
Every item says what the tool saw, why it matters, what to check and which law it rests on.
The verdict of each finding is the full report's own (laws.judge_finding): this file only words it.
A tracker seen both before the choice and after the refusal is one item, not two.
"""

from __future__ import annotations

import re
from html import escape as e

from .laws import judge_finding

# --- law lines, short and readable -------------------------------------------------------------------
L_COOKIE = "Οδηγία 2002/58/ΕΚ, άρθρο 5(3) · ν. 3471/2006, άρθρο 4 παρ. 5 · ΑΠΔΠΧ, Συστάσεις 1/2020"
L_REFUSE = "GDPR, άρθρο 7(3) (η άρνηση πρέπει να γίνεται σεβαστή)"
L_CHAT = "AI Act (Κανονισμός 2024/1689), άρθρο 50 παρ. 1 και 5"
L_IMG = "AI Act, άρθρο 50 παρ. 2 και 4"

# --- accessibility: axe rule -> (title, gender of the counted noun, what the tool saw for one, for several, why) ------
# Several: the count in words goes in front («Τρία στοιχεία…»). Gender m/f/n picks the number word; None: not counted.
AXE = {
    "color-contrast": ("Κείμενο με χαμηλή αντίθεση", "n",
                       "Ένα στοιχείο της σελίδας έχει χρώμα κειμένου πολύ κοντά στο χρώμα του φόντου.",
                       "στοιχεία της σελίδας έχουν χρώμα κειμένου πολύ κοντά στο χρώμα του φόντου.",
                       "Όσοι έχουν χαμηλή όραση, ή διαβάζουν από κινητό στον ήλιο, δυσκολεύονται να τα διαβάσουν."),
    "label-content-name-mismatch": ("Κουμπιά που «ακούγονται» αλλιώς από ό,τι γράφουν", "n",
                                    "Ένα στοιχείο γράφει ένα κείμενο στην οθόνη, αλλά στον κώδικα έχει άλλο όνομα.",
                                    "στοιχεία γράφουν ένα κείμενο στην οθόνη, αλλά στον κώδικα έχουν άλλο όνομα.",
                                    "Ο αναγνώστης οθόνης που χρησιμοποιούν οι τυφλοί εκφωνεί το όνομα του κώδικα. Ο χρήστης "
                                    "ακούει κάτι διαφορετικό από αυτό που του λένε ότι γράφει το κουμπί, και όποιος δίνει "
                                    "φωνητικές εντολές δεν μπορεί να το πατήσει."),
    "link-name": ("Σύνδεσμος χωρίς κείμενο", "m",
                  "Ένας σύνδεσμος (συνήθως εικονίδιο) δεν έχει καθόλου κείμενο ή περιγραφή.",
                  "σύνδεσμοι (συνήθως εικονίδια) δεν έχουν καθόλου κείμενο ή περιγραφή.",
                  "Ο αναγνώστης οθόνης δεν έχει τι να εκφωνήσει, άρα ο τυφλός χρήστης δεν ξέρει πού οδηγεί."),
    "button-name": ("Κουμπί χωρίς όνομα", "n",
                    "Ένα κουμπί δεν έχει κείμενο ή περιγραφή.",
                    "κουμπιά δεν έχουν κείμενο ή περιγραφή.",
                    "Ο αναγνώστης οθόνης λέει μόνο «κουμπί»· ο τυφλός χρήστης δεν ξέρει τι κάνει."),
    "image-alt": ("Εικόνες χωρίς περιγραφή", "f",
                  "Μία εικόνα δεν έχει εναλλακτικό κείμενο (alt).",
                  "εικόνες δεν έχουν εναλλακτικό κείμενο (alt).",
                  "Ο τυφλός χρήστης δεν μαθαίνει τι δείχνει η εικόνα."),
    "input-image-alt": ("Κουμπί-εικόνα χωρίς περιγραφή", "n",
                        "Ένα κουμπί που είναι εικόνα δεν έχει εναλλακτικό κείμενο.",
                        "κουμπιά που είναι εικόνες δεν έχουν εναλλακτικό κείμενο.",
                        "Ο τυφλός χρήστης δεν ξέρει τι κάνει το κουμπί."),
    "role-img-alt": ("Γραφικά χωρίς περιγραφή", "n",
                     "Ένα στοιχείο που λειτουργεί ως εικόνα δεν έχει περιγραφή.",
                     "στοιχεία που λειτουργούν ως εικόνες δεν έχουν περιγραφή.",
                     "Ο αναγνώστης οθόνης τα προσπερνά ή τα εκφωνεί χωρίς νόημα."),
    "svg-img-alt": ("Γραφικά SVG χωρίς περιγραφή", "n",
                    "Ένα εικονίδιο SVG δεν έχει περιγραφή.",
                    "εικονίδια SVG δεν έχουν περιγραφή.",
                    "Ο αναγνώστης οθόνης τα προσπερνά ή τα εκφωνεί χωρίς νόημα."),
    "label": ("Πεδία φόρμας χωρίς ετικέτα", "n",
              "Ένα πεδίο (π.χ. αναζήτηση, email) δεν έχει ετικέτα που να λέει τι ζητά.",
              "πεδία (π.χ. αναζήτηση, email) δεν έχουν ετικέτα που να λέει τι ζητούν.",
              "Ο τυφλός χρήστης δεν ξέρει τι να γράψει στο πεδίο."),
    "select-name": ("Λίστες επιλογής χωρίς ετικέτα", "f",
                    "Μία λίστα επιλογής δεν έχει ετικέτα.",
                    "λίστες επιλογής δεν έχουν ετικέτα.",
                    "Ο τυφλός χρήστης δεν ξέρει τι επιλέγει."),
    "html-has-lang": ("Η σελίδα δεν δηλώνει γλώσσα", None,
                      "Η σελίδα δεν λέει σε ποια γλώσσα είναι γραμμένη.", "",
                      "Ο αναγνώστης οθόνης μπορεί να διαβάσει τα ελληνικά με προφορά άλλης γλώσσας."),
    "html-lang-valid": ("Λάθος δήλωση γλώσσας", None,
                        "Η γλώσσα που δηλώνει η σελίδα δεν είναι έγκυρη.", "",
                        "Ο αναγνώστης οθόνης μπορεί να διαβάσει το κείμενο με λάθος προφορά."),
    "document-title": ("Η σελίδα δεν έχει τίτλο", None,
                       "Η σελίδα δεν έχει τίτλο.", "",
                       "Όποιος χρησιμοποιεί αναγνώστη οθόνης δεν ξέρει σε ποια σελίδα βρίσκεται."),
    "frame-title": ("Πλαίσια χωρίς τίτλο", "n",
                    "Ένα ενσωματωμένο πλαίσιο (iframe, π.χ. βίντεο ή χάρτης) δεν έχει τίτλο.",
                    "ενσωματωμένα πλαίσια (iframe, π.χ. βίντεο ή χάρτης) δεν έχουν τίτλο.",
                    "Ο τυφλός χρήστης δεν ξέρει τι περιέχει το πλαίσιο."),
    "aria-hidden-focus": ("Κρυμμένα στοιχεία που παίρνουν εστίαση", "n",
                          "Ένα στοιχείο είναι κρυμμένο από τον αναγνώστη οθόνης αλλά το φτάνει κανείς με το πληκτρολόγιο.",
                          "στοιχεία είναι κρυμμένα από τον αναγνώστη οθόνης αλλά τα φτάνει κανείς με το πληκτρολόγιο.",
                          "Όποιος πλοηγείται με πληκτρολόγιο «πέφτει» σε κάτι που δεν του εκφωνείται."),
    "meta-viewport": ("Απαγορεύεται η μεγέθυνση", None,
                      "Η σελίδα δεν αφήνει τον χρήστη να μεγεθύνει στο κινητό.", "",
                      "Όσοι έχουν χαμηλή όραση δεν μπορούν να μεγαλώσουν το κείμενο."),
    "list": ("Λίστες με λάθος δομή", "f",
             "Μία λίστα δεν είναι γραμμένη σωστά στον κώδικα.",
             "λίστες δεν είναι γραμμένες σωστά στον κώδικα.",
             "Ο αναγνώστης οθόνης δεν λέει πόσα στοιχεία έχει η λίστα."),
    "listitem": ("Στοιχεία λίστας εκτός λίστας", "n",
                 "Ένα στοιχείο λίστας δεν βρίσκεται μέσα σε λίστα.",
                 "στοιχεία λίστας δεν βρίσκονται μέσα σε λίστα.",
                 "Ο αναγνώστης οθόνης δεν τα παρουσιάζει σωστά."),
    "nested-interactive": ("Κουμπιά μέσα σε κουμπιά", "n",
                           "Ένα στοιχείο που πατιέται βρίσκεται μέσα σε άλλο που πατιέται.",
                           "στοιχεία που πατιούνται βρίσκονται μέσα σε άλλα που πατιούνται.",
                           "Ο αναγνώστης οθόνης και το πληκτρολόγιο δεν φτάνουν το εσωτερικό στοιχείο."),
}

# number words 1-10 by gender (m, f, n); larger counts are written in digits
_NUM = {1: ("ένας", "μία", "ένα"), 2: ("δύο",) * 3, 3: ("τρεις", "τρεις", "τρία"), 4: ("τέσσερις", "τέσσερις", "τέσσερα"),
        5: ("πέντε",) * 3, 6: ("έξι",) * 3, 7: ("επτά",) * 3, 8: ("οκτώ",) * 3, 9: ("εννέα",) * 3, 10: ("δέκα",) * 3}


def _w(n: int, gender: str = "n", cap: bool = False) -> str:
    """3 -> «τρία» (neuter), «τρεις» (m/f); above ten, digits."""
    s = _NUM[n]["mfn".index(gender)] if n in _NUM else str(n)
    return s[0].upper() + s[1:] if cap else s


# --- trackers: category -> (added to what the tool saw, why it matters, what to check, words after the name) ---------
# {ACCEPT} becomes the banner's own accept button, e.g. «το «Συμφωνώ»».
CAT = {
    "tag-manager": ("",
                    "Ο Tag Manager από μόνος του δεν παρακολουθεί, αλλά είναι ένα «δοχείο» από όπου φορτώνουν άλλα scripts "
                    "(analytics, διαφημίσεις). Αν μέσα του τρέχουν ιχνηλάτες χωρίς συγκατάθεση, υπάρχει πρόβλημα.",
                    "Ποια tags είναι ρυθμισμένα μέσα του, και περιμένουν τη συγκατάθεση πριν τρέξουν;", ""),
    "analytics-cookieless": ("Δεν γράφει cookies.",
                             "Ακόμη και χωρίς cookies, η διεύθυνση IP του επισκέπτη φτάνει σε τρίτο, και η IP μπορεί να "
                             "είναι προσωπικό δεδομένο (ΔΕΕ, Breyer, C-582/14). Η ΑΠΔΠΧ λέει ότι τα analytics δεν "
                             "εξαιρούνται από τη συγκατάθεση.",
                             "Χρειάζονται τα στατιστικά πριν ο επισκέπτης συμφωνήσει; Αν όχι, να φορτώνουν μόνο μετά "
                             "{ACCEPT}.", ""),
    "monitoring": ("",
                   "Η καταγραφή σφαλμάτων βοηθά να λειτουργεί σωστά το site, αλλά στέλνει πληροφορίες του επισκέπτη σε τρίτο.",
                   "Τι δεδομένα στέλνει (IP, διαδρομή στο site, στοιχεία φόρμας); Είναι αυστηρά αναγκαίο, ή μπορεί να "
                   "περιοριστεί;", " (καταγραφή σφαλμάτων)"),
    "cmp-telemetry": ("",
                      "Είναι στατιστικά του ίδιου του banner για τα cookies. Η διεύθυνση IP του επισκέπτη φτάνει σε τρίτο "
                      "πριν εκείνος επιλέξει.",
                      "Χρειάζεται για να λειτουργήσει το banner, ή μόνο για στατιστικά;", ""),
    "unlisted-heuristic": ("",
                           "Η διεύθυνση δεν είναι σε καμία λίστα, αλλά μοιάζει με ιχνηλάτη. Μπορεί να είναι ιχνηλάτης που "
                           "οι λίστες δεν ξέρουν ακόμα, μπορεί και όχι.",
                           "Τι είναι αυτή η υπηρεσία και τι δεδομένα της στέλνει η σελίδα;", ""),
    "analytics": ("",
                  "Τα στατιστικά επισκεψιμότητας από τρίτο χρειάζονται συγκατάθεση· η ΑΠΔΠΧ το λέει ρητά.",
                  "Να φορτώνουν μόνο μετά {ACCEPT}.", " (στατιστικά)"),
}
_ADS = ("",
        "Είναι υπηρεσία διαφήμισης ή παρακολούθησης: στέλνει στοιχεία του επισκέπτη σε τρίτο, κάτι που ο νόμος επιτρέπει "
        "μόνο με συγκατάθεση.",
        "Να φορτώνει μόνο μετά {ACCEPT}.", "")

# banner labels are stored without accents and in lower case; the usual Greek ones get them back
_LABELS = {"δε συμφωνω": "Δε συμφωνώ", "δεν συμφωνω": "Δεν συμφωνώ", "συμφωνω": "Συμφωνώ", "αποδοχη": "Αποδοχή",
           "απορριψη": "Απόρριψη", "αποδοχη ολων": "Αποδοχή όλων", "απορριψη ολων": "Απόρριψη όλων",
           "αποδεχομαι": "Αποδέχομαι", "απορριπτω": "Απορρίπτω", "αρνουμαι": "Αρνούμαι", "οχι": "Όχι",
           "ναι": "Ναι", "εντάξει": "Εντάξει", "ενταξει": "Εντάξει", "μονο τα απαραιτητα": "Μόνο τα απαραίτητα",
           "μονο απαραιτητα": "Μόνο απαραίτητα", "accept": "Accept", "reject": "Reject", "accept all": "Accept all",
           "reject all": "Reject all", "decline": "Decline", "allow all": "Allow all"}


def _button(meta, role: str, default: str) -> str:
    """The banner's own button text for a role, if the tool knows how to write it; else the default."""
    for b in (meta.get("banner") or {}).get("buttons") or []:
        lab = (b.get("label") if isinstance(b, dict) else (b[1] if len(b) > 1 else "")) or ""
        r = b.get("role") if isinstance(b, dict) else b[0]
        if r == role:
            return _LABELS.get(lab.strip().lower(), default)
    return default


def _the(label: str) -> str:
    """«το «Συμφωνώ»», «την «Απόρριψη»»: feminine when the first word is a noun in -η/-ή, else neuter."""
    first = label.split()[0].lower() if label else ""
    fem = first.endswith(("η", "ή"))
    return f"{'την' if fem else 'το'} «{label}»"


MONTHS = ["Ιανουαρίου", "Φεβρουαρίου", "Μαρτίου", "Απριλίου", "Μαΐου", "Ιουνίου", "Ιουλίου", "Αυγούστου",
          "Σεπτεμβρίου", "Οκτωβρίου", "Νοεμβρίου", "Δεκεμβρίου"]


def _when(iso: str) -> str:
    """2026-12-03T21:04:00+00:00 -> «3 Δεκεμβρίου 2026, 23:04» in the reader's local time."""
    from datetime import datetime
    try:
        t = datetime.fromisoformat(iso).astimezone()
    except (TypeError, ValueError):
        return iso or ""
    return f"{t.day} {MONTHS[t.month - 1]} {t.year}, {t:%H:%M}"


def _plain(name: str) -> str:
    """'Sentry (error monitoring)' -> 'Sentry': the category is said in words below."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", name or "").strip() or name


def _chat_name(vendor: str) -> str:
    """'Zendesk Chat' -> 'Zendesk': the item already says it is a chat."""
    return re.sub(r"\s+(Chat|Live ?Chat|Messenger|Widget)$", "", _plain(vendor or ""), flags=re.I).strip()


def _sec(ms) -> str:
    return f"{(ms or 0) / 1000:.1f}".replace(".", ",") + " δευτ."


def _verdict(r, f, meta) -> str:
    j = judge_finding(r.rule_id, r.status, {"message": f.message, "detail": {
        **f.detail, "_banner_found": bool((meta.get("banner") or {}).get("found"))}}, set())
    return (j or {}).get("verdict") or ("violation" if r.status == "fail" else "review" if r.status == "warn" else "ok")


def _a11y_law(meta) -> str:
    law = meta.get("a11y_law") or {}
    declared = law.get("declared") or (meta.get("config") or {}).get("a11y_scope")
    base = " · πρότυπο WCAG 2.1 AA · "
    if declared == "public":
        return "ν. 4727/2020, άρθρο 39 (δημόσιοι φορείς)" + base
    if declared == "eaa":
        return "ν. 4994/2022, άρθρο 5 παρ. 2" + base
    return "ν. 4994/2022, άρθρο 5 παρ. 2 (για e-shop) ή ν. 4727/2020, άρθρο 39 (για δημόσιους φορείς)" + base


def _items(report) -> dict[str, list[dict]]:
    meta = report.meta
    groups: dict[str, list[dict]] = {"violation": [], "review": [], "ok": []}
    trackers: dict[str, dict] = {}   # vendor -> merged item over P2 and P4
    later: list[tuple[str, dict]] = []   # chat and images: after cookies and trackers, as a reader expects
    rej, acc = _button(meta, "reject", "Απόρριψη"), _button(meta, "accept", "Αποδοχή")
    chats = {_chat_name(x.get("vendor", "")).lower() for r in report.results if r.rule_id == "T1"
             for f in r.findings for x in f.detail.get("vendors") or []} - {""}
    for r in report.results:
        for f in r.findings:
            d, v = f.detail, _verdict(r, f, meta)
            if r.rule_id == "A11Y" and d.get("rule"):
                title, gender, one, many, why = AXE.get(d["rule"], (None, "n", "", "", ""))
                crit = d.get("criteria") or []
                if not title:
                    title = (crit[0].get("title") if crit else None) or d.get("help") or d["rule"]
                    one = f"Ένα στοιχείο δεν τηρεί το κριτήριο «{title}»."
                    many = f"στοιχεία δεν τηρούν το κριτήριο «{title}»."
                    why = "Δυσκολεύει άτομα με αναπηρία να χρησιμοποιήσουν τη σελίδα."
                n = d.get("nodes") or len(d.get("targets") or []) or 1
                scs = [c.get("sc") for c in crit if c.get("sc")]
                kr = ("κριτήριο " if len(scs) == 1 else "κριτήρια ") + " και ".join(scs)
                unit = ("σημείο", "σημεία") if d["rule"] == "color-contrast" else ("στοιχείο", "στοιχεία")
                saw = one if n == 1 or not gender else f"{_w(n, gender, cap=True)} {many}"
                groups[v].append({"title": f"{title} ({n} {unit[0] if n == 1 else unit[1]})" if gender else title,
                                  "saw": saw, "why": why, "law": _a11y_law(meta) + kr, "kind": "a11y"})
            elif r.rule_id == "A11Y":
                groups["ok"].append({"title": "Προσβασιμότητα", "saw": f.message,
                                     "why": "Ο αυτόματος έλεγχος καλύπτει περίπου το 30–40% των κριτηρίων· τα υπόλοιπα "
                                            "θέλουν άνθρωπο.", "law": _a11y_law(meta).rstrip(" ·")})
            elif r.rule_id in ("P2", "P4") and d.get("host"):
                vendor = d.get("vendor") or d["host"]
                it = trackers.get(vendor)
                if it is None:
                    it = trackers[vendor] = {"vendor": vendor, "cat": d.get("category", ""), "before": None,
                                             "after": None, "verdict": v}
                it["after" if r.rule_id == "P4" else "before"] = d.get("t_ms")
                if v == "violation":
                    it["verdict"] = "violation"
            elif r.rule_id == "P1" and d.get("name"):
                name, cls, label = d["name"], d.get("class", ""), d.get("label", "")
                owner = _plain(label.split(" (")[0]) if label else ""
                chat_cookie = bool(owner) and owner.lower() in chats
                known = label and label not in ("unclassified",)
                who = f" του {label.split(' (')[0]}" if known and cls != "tracking" else ""
                if cls == "tracking":
                    groups[v].append({"title": f"Cookie παρακολούθησης «{name}» πριν από κάθε επιλογή",
                                      "saw": f"Γράφτηκε μόλις άνοιξε η σελίδα, πριν ο επισκέπτης πατήσει οτιδήποτε. "
                                             f"Είναι cookie παρακολούθησης ({label}).",
                                      "why": "Ο νόμος το επιτρέπει μόνο αφού ο επισκέπτης συμφωνήσει. Εδώ δεν είχε συμφωνήσει.",
                                      "check": "Να γράφεται μόνο μετά τη συγκατάθεση.", "law": L_COOKIE, "kind": "cookie"})
                elif cls == "functional" and chat_cookie:
                    groups[v].append({"title": f"Cookie «{name}»{who} πριν από κάθε επιλογή",
                                      "saw": f"Γράφτηκε μόλις άνοιξε η σελίδα. Ανήκει στο chat του {owner} και "
                                             "χαρακτηρίζεται «λειτουργικό».",
                                      "why": "Το chat το χρειάζεται μόνο όποιος το ανοίξει. Ένα cookie που γράφεται σε όλους "
                                             "από την αρχή μπορεί να μην είναι απολύτως αναγκαίο.",
                                      "check": "Μπορεί να γράφεται μόνο όταν ο επισκέπτης ανοίξει το chat;",
                                      "law": L_COOKIE, "kind": "cookie"})
                elif cls == "functional":
                    groups[v].append({"title": f"Cookie «{name}»{who} πριν από κάθε επιλογή",
                                      "saw": f"Γράφτηκε μόλις άνοιξε η σελίδα. Χαρακτηρίζεται «λειτουργικό»{f' ({_plain(label)})' if label else ''}.",
                                      "why": "Επιτρέπεται χωρίς συγκατάθεση μόνο αν είναι απολύτως αναγκαίο. Αν το χρειάζεται "
                                             "μόνο μια λειτουργία που ο επισκέπτης δεν άνοιξε (π.χ. το chat), μπορεί να μην είναι.",
                                      "check": "Μπορεί να γράφεται μόνο όταν ο επισκέπτης χρησιμοποιήσει αυτή τη λειτουργία;",
                                      "law": L_COOKIE, "kind": "cookie"})
                else:
                    groups[v].append({"title": f"Cookie «{name}» πριν από κάθε επιλογή",
                                      "saw": "Γράφτηκε μόλις άνοιξε η σελίδα. " + (
                                          f"Μια λίστα το χαρακτηρίζει cookie παρακολούθησης ({label}), αλλά χωρίς σκληρό "
                                          "αποδεικτικό." if cls == "tracking_soft" else
                                          "Δεν υπάρχει σε καμία γνωστή λίστα cookies."),
                                      "why": "Επιτρέπεται χωρίς συγκατάθεση μόνο αν είναι απολύτως αναγκαίο.",
                                      "check": "Τι κάνει αυτό το cookie; Είναι απαραίτητο για να λειτουργήσει η σελίδα (π.χ. "
                                               "ασφάλεια), ή μετρά τους επισκέπτες;", "law": L_COOKIE, "kind": "cookie"})
            elif r.rule_id == "P4" and d.get("name"):
                groups[v].append({"title": f"Cookie παρακολούθησης «{d['name']}» μετά {_the(rej)}",
                                  "saw": f.message, "why": "Ο επισκέπτης αρνήθηκε, κι όμως το cookie γράφτηκε ή ανανεώθηκε.",
                                  "check": "Να μη γράφεται όταν ο επισκέπτης αρνηθεί.", "law": L_COOKIE + " · " + L_REFUSE,
                                  "kind": "after"})
            elif r.rule_id == "T1" and r.status != "pass":
                vendors = ", ".join(sorted({_chat_name(x.get("vendor", "")) for x in d.get("vendors") or []} - {""}))
                later.append((v, {"title": f"Chat{f' ({vendors})' if vendors else ''} χωρίς ένδειξη ότι απαντά AI", "kind": "chat",
                                  "saw": ("Το παράθυρο συνομιλίας ήταν ανοιχτό και δεν γράφει πουθενά ότι απαντά τεχνητή "
                                          "νοημοσύνη." if d.get("open") else
                                          "Υπάρχει κουμπί chat. Δεν γράφει πουθενά αν απαντά άνθρωπος ή τεχνητή νοημοσύνη. "
                                          "Το εργαλείο δεν ανοίγει το chat."),
                                  "why": "Από τις 2 Αυγούστου 2026, όποιος μιλά με chatbot πρέπει να ενημερώνεται ότι μιλά "
                                         "με AI, το αργότερο στο πρώτο μήνυμα, εκτός αν είναι προφανές.",
                                  "check": "Απαντά bot ή άνθρωπος; Αν bot, το λέει καθαρά μόλις ανοίξει η συνομιλία;",
                                  "law": L_CHAT}))
            elif r.rule_id == "T1" and d.get("vendors") or (r.rule_id == "T1" and d.get("widgets")):
                groups["ok"].append({"title": "Chat", "saw": "Το chat δείχνει ότι απαντά τεχνητή νοημοσύνη.",
                                     "why": "Ο επισκέπτης ξέρει από την αρχή ότι μιλά με μηχανή.", "law": L_CHAT})
            elif r.rule_id == "T2" and "images_checked" in d:
                n = d["images_checked"]
                groups["ok"].append({"title": "Εικόνες από AI",
                                     "saw": f"Ελέγχθηκ{'ε' if n == 1 else 'αν'} {n} εικόν{'α' if n == 1 else 'ες'}. "
                                            "Καμία δεν έχει την ψηφιακή σήμανση (C2PA/IPTC) που βάζουν τα εργαλεία AI.",
                                     "why": "Αν υπήρχε deep fake, θα έπρεπε να δηλώνεται. Εικόνες AI χωρίς σήμανση το "
                                            "εργαλείο δεν μπορεί να τις εντοπίσει.", "law": L_IMG})
            elif r.rule_id == "T2" and v == "review":
                groups[v].append({"title": "Εικόνα από AI χωρίς ένδειξη για τον επισκέπτη", "saw": f.message,
                                  "why": "Αν η εικόνα μοιάζει αληθινή (deep fake), πρέπει να λέει ότι είναι τεχνητή, εκτός "
                                         "αν είναι προφανώς καλλιτεχνική ή σατιρική.",
                                  "check": "Μοιάζει αληθινή; Αν ναι, πρόσθεσε λεζάντα «δημιουργήθηκε με AI».", "law": L_IMG,
                                  "kind": "image"})

    # seen after the refusal first (in the order they came back), then the rest by when they loaded
    order = sorted(trackers.values(), key=lambda it: (it["after"] is None, it["after"] or 0, it["before"] or 0))
    for it in order:
        extra, why, check, suffix = CAT.get(it["cat"], _ADS)
        if it["verdict"] == "violation" and it["cat"] not in CAT:
            extra, why, check, suffix = _ADS
        b, a = it["before"], it["after"]
        when = (f"πριν την επιλογή και μετά {_the(rej)}" if b is not None and a is not None
                else f"μετά {_the(rej)}" if a is not None else "πριν από κάθε επιλογή")
        saw = (f"Φόρτωσε στα {_sec(b)}" + (" και ξανά μετά την άρνηση." if a is not None else ", πριν ο επισκέπτης επιλέξει.")
               if b is not None else f"Φόρτωσε αφού ο επισκέπτης πάτησε «{rej}».")
        law = L_COOKIE + (" · " + L_REFUSE if a is not None else "")
        groups[it["verdict"] if it["verdict"] in groups else "review"].append(
            {"title": f"{_plain(it['vendor'])}{suffix}: {when}", "saw": f"{saw} {extra}".strip(), "why": why,
             "check": check.replace("{ACCEPT}", _the(acc)), "law": law, "kind": "tracker",
             "before": b is not None, "after": a is not None})
    for v, it in later:
        groups[v].append(it)
    return groups


CSS = """
body{font-family:system-ui,Segoe UI,Roboto,Arial,sans-serif;margin:0;background:#fff;color:#1b1f23;line-height:1.5}
main{max-width:820px;margin:0 auto;padding:28px 20px}
.kick{font-size:.78rem;letter-spacing:.08em;color:#666;font-weight:600}
h1{font-size:1.6rem;margin:4px 0 2px;word-break:break-all}.sub{color:#555;font-size:.88rem}
.nums{display:flex;gap:10px;margin:18px 0;flex-wrap:wrap}
.num{flex:1;min-width:130px;border-radius:10px;padding:10px 14px;background:#f3f4f6}
.num b{display:block;font-size:1.7rem;line-height:1.1}.num span{font-size:.82rem;color:#444}
.num.v{background:#fde8e7}.num.v b{color:#b42318}.num.r{background:#fff4d6}.num.r b{color:#935f00}
.num.o{background:#e3f6eb}.num.o b{color:#0f7a43}.num.g b{font-size:1.1rem;padding:6px 0 4px}
p.lead{margin:10px 0}
h2{font-size:1.12rem;margin:28px 0 4px;padding-bottom:4px;border-bottom:2px solid #e5e7eb}
h2 small{font-weight:400;color:#666;font-size:.85rem;margin-left:6px}
.item{display:flex;gap:12px;margin:14px 0;break-inside:avoid}
.n{flex:none;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:.85rem;color:#fff}
.violation .n{background:#b42318}.review .n{background:#935f00}.ok .n{background:#0f7a43}
.item h3{font-size:1rem;margin:2px 0 4px}.item p{margin:2px 0;font-size:.92rem}
.law{font-size:.8rem;color:#555;background:#f6f7f9;border-radius:6px;padding:4px 8px;margin-top:6px}
ul.nc{font-size:.9rem}footer{color:#666;font-size:.8rem;margin-top:28px;border-top:1px solid #e5e7eb;padding-top:10px}
@media print{main{padding:0}.num{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""


def _summary(report, g) -> str:
    m = report.meta
    rej = _button(m, "reject", "Απόρριψη")
    obs = m.get("observe_ms") or (m.get("observation") or {}).get("observe_ms")
    s = ["Το εργαλείο άνοιξε την αρχική σελίδα σαν νέος επισκέπτης"]
    if obs:
        s[0] += f", περίμενε τουλάχιστον {round(obs / 1000)} δευτερόλεπτα"
    if m.get("reject_clicked"):
        s[0] += f", πάτησε «{rej}» στο banner για τα cookies και ξαναφόρτωσε τη σελίδα"
    elif (m.get("banner") or {}).get("found"):
        s[0] += ". Βρήκε banner για τα cookies αλλά όχι κουμπί για άρνηση"
    else:
        s[0] += ". Δεν βρήκε banner για τα cookies"
    s[0] += "."
    a11y = sum(1 for x in g["violation"] + g["review"] if x.get("kind") == "a11y")
    other_v = len(g["violation"]) - sum(1 for x in g["violation"] if x.get("kind") == "a11y")
    if a11y:
        s.append(f"Βρήκε {_w(a11y)} {'πρόβλημα' if a11y == 1 else 'προβλήματα'} προσβασιμότητας, δηλαδή σημεία που "
                 "δυσκολεύουν άτομα με αναπηρία.")
    if other_v:
        s.append(f"Βρήκε {_w(other_v, 'f')} {'περίπτωση' if other_v == 1 else 'περιπτώσεις'} όπου στοιχεία του επισκέπτη "
                 "φεύγουν σε τρίτους χωρίς τη συγκατάθεσή του ή παρά την άρνησή του.")
    rev = [x for x in g["review"] if x.get("kind") != "a11y"]
    if rev:
        before = [x for x in rev if x.get("kind") == "cookie" or (x.get("kind") == "tracker" and x.get("before"))]
        both = sum(1 for x in before if x.get("after"))
        after = sum(1 for x in rev if x.get("kind") == "after" or (x.get("kind") == "tracker" and not x.get("before")))
        chats = sum(1 for x in rev if x.get("kind") == "chat")
        images = sum(1 for x in rev if x.get("kind") == "image")
        parts = []
        if before:
            n = len(before)
            p = (f"{_w(n)} cookies και υπηρεσίες τρίτων που φορτώνουν πριν ο επισκέπτης επιλέξει" if n > 1
                 else "ένα cookie ή μία υπηρεσία τρίτου που φορτώνει πριν ο επισκέπτης επιλέξει")
            if both:
                p += (f", {_w(both, 'f')} από αυτές και μετά την άρνησή του" if both > 1 else
                      ", και μία από αυτές και μετά την άρνησή του" if n > 1 else ", και ξανά μετά την άρνησή του")
            parts.append(p)
        if after:
            parts.append(f"{_w(after, 'f')} {'υπηρεσία' if after == 1 else 'υπηρεσίες'} που "
                         f"{'φορτώνει' if after == 1 else 'φορτώνουν'} μόνο μετά την άρνηση")
        if chats:
            parts.append("ένα chat για το οποίο δεν φαίνεται αν απαντά άνθρωπος ή AI" if chats == 1 else
                         f"{_w(chats, 'n')} chat για τα οποία δεν φαίνεται αν απαντά άνθρωπος ή AI")
        if images:
            parts.append(f"{_w(images, 'f')} {'εικόνα' if images == 1 else 'εικόνες'} από AI χωρίς ένδειξη για τον επισκέπτη")
        listed = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + ", καθώς και " + parts[-1]
        s.append(f"Βρήκε επίσης {listed}. Αυτά δεν είναι από μόνα τους παράνομα. Το αν επιτρέπονται εξαρτάται από τι "
                 "ακριβώς κάνουν, και αυτό πρέπει να το ελέγξει άνθρωπος.")
    if not g["violation"] and not rev:
        s.append("Δεν βρήκε κάτι που να θέλει διόρθωση ή έλεγχο.")
    return " ".join(s)


def _gate(report) -> tuple[str, str]:
    m = report.meta
    if m.get("challenge"):
        return "Δεν αξιολογήθηκε", ("Το site έδειξε σελίδα ελέγχου για bots αντί για το περιεχόμενό του, οπότε ο έλεγχος δεν "
                                    "έγινε. Δοκίμασε με κανονικό browser.")
    if report.blockers:
        names = {"P1": "cookies πριν από την επιλογή", "P2": "υπηρεσίες παρακολούθησης πριν από την επιλογή",
                 "P4": f"παρακολούθηση μετά {_the(_button(m, 'reject', 'Απόρριψη'))}", "A11Y": "προσβασιμότητα", "T1": "chat χωρίς ένδειξη AI"}
        return "Μπλόκαρε", ("Η αλλαγή δεν ανεβαίνει μέχρι να διορθωθούν: "
                            + ", ".join(names.get(r.rule_id, r.title) for r in report.blockers) + ".")
    law = m.get("a11y_law") or {}
    try:
        a11y = report.get("A11Y")
    except StopIteration:
        a11y = None
    if a11y and a11y.status == "fail" and not law.get("declared"):
        hint = ""
        scope = m.get("scope") or {}
        if scope.get("public"):
            hint = " Το site μοιάζει με δημόσιο φορέα. Αν δηλωθεί έτσι, τα ίδια ευρήματα μπλοκάρουν."
        elif scope.get("eaa"):
            hint = " Το site μοιάζει με e-shop (έχει τιμές και παραγγελίες). Αν δηλωθεί ως e-shop, τα ίδια ευρήματα μπλοκάρουν."
        return "Δεν μπλόκαρε", ("Η υποχρέωση προσβασιμότητας δεν ισχύει για όλα τα sites, αλλά για τους δημόσιους φορείς "
                                "(ν. 4727/2020) και για ορισμένες επιχειρήσεις, όπως τα e-shop (ν. 4994/2022). Σε ποια "
                                "κατηγορία ανήκει ένα site είναι νομική κρίση, γι' αυτό το δηλώνει ο χρήστης στο «Ποιος έχει "
                                "το site;». Εδώ δεν δηλώθηκε, οπότε τα ευρήματα μένουν ενδείξεις." + hint)
    return "Δεν μπλόκαρε", "Δεν βρέθηκε κάτι που να σταματά την αλλαγή. Τα σημεία για ανθρώπινη κρίση δεν μπλοκάρουν ποτέ."


GROUP = [("violation", "Ενδείξεις παραβίασης", "ο κώδικας βρήκε κάτι συγκεκριμένο"),
         ("review", "Θέλουν ανθρώπινη κρίση", "το εργαλείο είδε το γεγονός, ο νόμος θέλει ερμηνεία"),
         ("ok", "Εντάξει", "το εργαλείο έλεγξε και δεν βρήκε πρόβλημα")]

NOT_CHECKED = [
    "Σελίδες πίσω από login, και ό,τι ανοίγει μόνο με κλικ (μενού, παράθυρα, η ίδια η συνομιλία στο chat).",
    "Ό,τι φορτώνει αργότερα από τον χρόνο παρατήρησης, και παρακολούθηση που γίνεται από τον server του site.",
    "Περίπου το 60–70% των κριτηρίων προσβασιμότητας, που θέλουν άνθρωπο να τα κρίνει.",
    "Αν το κουμπί «{REJ}» είναι εξίσου εμφανές με {ACC}, και αν υπάρχει σωστή πολιτική απορρήτου.",
    "Κείμενα που έγραψε AI, και εικόνες AI χωρίς σήμανση.",
]


def render_simple(report) -> str:
    m = report.meta
    g = _items(report)
    when = _when(report.scanned_at)
    pages = m.get("pages") or []
    where = "Αρχική σελίδα" if len(pages) <= 1 else f"{len(pages)} σελίδες"
    sub = [where, "κινητό" if m.get("viewport") == "mobile" else "desktop", e(when), f"έκδοση {e(str(m.get('tool_version', '')))}"]
    if m.get("anonymized"):
        sub.append("ανώνυμη αναφορά (το site εμφανίζεται με ψευδώνυμο· οι τρίτοι, π.χ. Google, με το όνομά τους)")
    gate, gate_why = _gate(report)
    host = (report.final_url or report.url).split("//", 1)[-1].split("/", 1)[0]

    body, k = [], 0
    for key, title, hint in GROUP:
        if not g[key]:
            continue
        intro = ""
        if key == "review" and any(x.get("law", "").startswith("Οδηγία 2002/58") for x in g[key]):
            intro = ("<p class=\"lead\">Ο κανόνας είναι απλός: ό,τι δεν είναι απολύτως αναγκαίο για να λειτουργήσει το site "
                     "χρειάζεται τη συγκατάθεση του επισκέπτη πριν φορτώσει, και δεν πρέπει να φορτώνει αφού εκείνος αρνηθεί. "
                     "Το αν κάτι είναι «απολύτως αναγκαίο» εξαρτάται από τον σκοπό του, και τον σκοπό δεν τον βλέπει το "
                     "εργαλείο.</p>")
        items = []
        for it in g[key]:
            k += 1
            check = f"<p><b>Τι να ελέγξεις:</b> {e(it['check'])}</p>" if it.get("check") else ""
            items.append(f'<div class="item {key}"><div class="n">{k}</div><div><h3>{e(it["title"])}</h3>'
                         f'<p><b>Τι είδε το εργαλείο:</b> {e(it["saw"])}</p><p><b>Γιατί μετράει:</b> {e(it["why"])}</p>'
                         f'{check}<div class="law">Νόμος: {e(it["law"])}</div></div></div>')
        body.append(f"<h2>{title}<small>{hint}</small></h2>{intro}{''.join(items)}")

    nums = (f'<div class="num v"><b>{len(g["violation"])}</b><span>ενδείξεις παραβίασης</span></div>'
            f'<div class="num r"><b>{len(g["review"])}</b><span>θέλουν ανθρώπινη κρίση</span></div>'
            f'<div class="num o"><b>{len(g["ok"])}</b><span>εντάξει</span></div>'
            f'<div class="num g"><b>{gate}</b><span>{"η αλλαγή μπορεί να ανέβει" if gate == "Δεν μπλόκαρε" else "αποτέλεσμα του gate"}</span></div>')
    rej, acc = _button(m, "reject", "Απόρριψη"), _button(m, "accept", "Αποδοχή")
    nc = "".join(f"<li>{e(x.replace('{REJ}', rej).replace('{ACC}', _the(acc)))}</li>" for x in NOT_CHECKED)
    return f"""<!doctype html>
<html lang="el"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RuleGate GR · απλή αναφορά · {e(host)}</title><style>{CSS}</style></head>
<body><main>
<div class="kick">RULEGATE GR · ΑΝΑΦΟΡΑ ΕΛΕΓΧΟΥ</div>
<h1>{e(host)}</h1>
<div class="sub">{" · ".join(sub)}</div>
<div class="nums">{nums}</div>
<p class="lead"><b>Με λίγα λόγια.</b> {e(_summary(report, g))}</p>
<p class="lead"><b>{"Γιατί δεν μπλόκαρε" if gate == "Δεν μπλόκαρε" else "Γιατί"}.</b> {e(gate_why)}</p>
{"".join(body)}
<h2>Τι δεν ελέγχθηκε</h2><ul class="nc">{nc}</ul>
<footer>Τα ευρήματα είναι ενδείξεις με παραπομπή σε νόμο, όχι νομική γνώμη. Το αν υπάρχει παραβίαση το κρίνει η αρμόδια
αρχή ή ένας νομικός. Η αναφορά αφορά έναν έλεγχο {"της αρχικής σελίδας" if len(pages) <= 1 else f"{len(pages)} σελίδων"} στις {e(when)}· σε άλλη στιγμή το site μπορεί να συμπεριφερθεί
διαφορετικά. Το «Εντάξει» σημαίνει ότι δεν βρέθηκε ένδειξη, όχι ότι το site πιστοποιείται. Η πλήρης αναφορά έχει
αυτολεξεί τις διατάξεις και τα τεχνικά στοιχεία.</footer>
</main></body></html>
"""

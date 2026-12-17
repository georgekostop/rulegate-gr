"""Verbatim law text behind each rule's legal basis, and what the scanned site lacked of it.

data/laws.json holds the provisions word for word (built by scripts/build_laws.py from EUR-Lex, taxheaven.gr and the
Hellenic DPA PDF). Here every legal-basis line of a result is linked to its provisions, the phrase the rule tests is
marked, and one sentence built from the findings says what was missing. The sentence states facts the scan recorded;
where the provision itself leaves room for judgement («απολύτως αναγκαία», «προφανές», «βαθυπαραποίηση») it says so.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data" / "laws.json"

# legal-basis line fragment -> provisions it cites (first match per fragment; a line can hit several)
BASIS = [
    ("2002/58", ["eprivacy_5_3"]),
    ("3471/2006", ["n3471_4_5"]),
    ("4(11)", ["gdpr_4_11"]),
    ("6(1)(α)", ["gdpr_6_1_a"]),
    ("7(3)", ["gdpr_7_3"]),
    ("άρθρο 25", ["gdpr_25_2"]),
    ("ΑΠΔΠΧ", ["dpa_A1", "dpa_A4", "dpa_C3"]),
    ("2019/882", ["eaa_4_3", "eaa_annex1_3_c"]),
    ("4994/2022", ["n4994_5_2"]),
    ("2016/2102", ["wad_4"]),
    ("4727/2020", ["n4727_39_1"]),
    ("50(1)", ["ai_50_1"]),
    ("50(5)", ["ai_50_5"]),
    ("50(2)", ["ai_50_2"]),
    ("50(4)", ["ai_50_4"]),
    ("άρθρο 3 σημ. 3 και 4", ["ai_3_4"]),
    ("σκέψη 132", ["ai_rec_132"]),
    ("EN 301 549", ["en301549"]),
]

# the phrase each provision is cited for (must occur verbatim in the text)
MARK = {
    "eprivacy_5_3": ["επιτρέπεται μόνον εάν ο συγκεκριμένος συνδρομητής ή χρήστης έχει δώσει τη συγκατάθεσή του"],
    "n3471_4_5": ["επιτρέπεται μόνο αν ο συγκεκριμένος συνδρομητής ή χρήστης έχει δώσει τη συγκατάθεσή του"],
    "gdpr_4_11": ["με δήλωση ή με σαφή θετική ενέργεια"],
    "gdpr_6_1_a": ["έχει συναινέσει στην επεξεργασία"],
    "gdpr_7_3": ["Η ανάκληση της συγκατάθεσης είναι εξίσου εύκολη με την παροχή της"],
    "gdpr_25_2": ["εξ ορισμού, υφίστανται επεξεργασία μόνο τα δεδομένα προσωπικού χαρακτήρα που είναι απαραίτητα"],
    "dpa_A1": ["απαιτείται κατ’ αρχήν η συγκατάθεση του χρήστη"],
    "dpa_A4": ["μπορεί να γίνει μόνο κατόπιν συγκατάθεσης του χρήστη"],
    "dpa_C3": ["δεν πρέπει να γίνεται χρήση κανενός μη απαραίτητου ιχνηλάτη"],
    "dpa_C4": ["με τον ίδιο αριθμό ενεργειών («κλικ») και από το ίδιο επίπεδο"],
    "eaa_4_3": ["τηρούν τις απαιτήσεις προσβασιμότητας που αναφέρονται στο τμήμα III του παραρτήματος I"],
    "eaa_annex1_3_c": ["συνεπούς και κατάλληλης προσβασιμότητας των διαδικτυακών τόπων"],
    "eaa_annex1_3_b_vi": ["συμπληρώνοντας κάθε περιεχόμενο που δεν είναι κείμενο με εναλλακτική παρουσίαση"],
    "n4994_5_2": ["όλες οι υπηρεσίες τηρούν τις απαιτήσεις προσβασιμότητας"],
    "wad_4": ["αντιληπτικότητα, χρηστικότητα, κατανοησιμότητα και στιβαρότητα"],
    "n4727_39_1": ["τηρώντας τις αρχές της προσβασιμότητας"],
    "ai_50_1": ["να ενημερώνονται ότι αλληλεπιδρούν με σύστημα ΤΝ"],
    "ai_50_5": ["με σαφή και διακριτό τρόπο, το αργότερο κατά τη στιγμή της πρώτης αλληλεπίδρασης"],
    "ai_50_2": ["επισημαίνονται σε μηχαναγνώσιμο μορφότυπο"],
    "ai_50_4": ["γνωστοποιούν ότι το περιεχόμενο έχει παραχθεί ή υποστεί χειρισμό τεχνητά"],
    "ai_3_4": ["χρησιμοποιεί σύστημα ΤΝ υπό την ευθύνη του"],
    "ai_rec_132": ["τα φυσικά πρόσωπα θα πρέπει να ενημερώνονται ότι αλληλεπιδρούν με σύστημα ΤΝ"],
}

# the part of the provision that leaves room for judgement (marked differently)
JUDGEMENT = {
    "eprivacy_5_3": ["απολύτως αναγκαία"],
    "n3471_4_5": ["αναγκαία για την παροχή υπηρεσίας της κοινωνίας της πληροφορίας"],
    "ai_50_1": ["εκτός εάν αυτό είναι προφανές"],
    "ai_rec_132": ["εκτός εάν αυτό είναι προφανές"],
    "ai_50_4": ["προϊόν βαθυπαραποίησης"],
}

# short chip labels (the full citation stays in the bubble)
SHORT = {
    "eprivacy_5_3": "ePrivacy 2002/58, άρθρο 5(3)", "n3471_4_5": "ν. 3471/2006, άρθρο 4 παρ. 5",
    "gdpr_4_11": "GDPR, άρθρο 4(11)", "gdpr_6_1_a": "GDPR, άρθρο 6(1)(α)", "gdpr_7_3": "GDPR, άρθρο 7(3)", "gdpr_25_2": "GDPR, άρθρο 25(2)",
    "dpa_A1": "ΑΠΔΠΧ 1/2020, σημείο Α.1", "dpa_A4": "ΑΠΔΠΧ 1/2020, σημείο Α.4", "dpa_C3": "ΑΠΔΠΧ 1/2020, σημείο Γ.3",
    "dpa_C4": "ΑΠΔΠΧ 1/2020, σημείο Γ.4", "dpa_C5": "ΑΠΔΠΧ 1/2020, σημείο Γ.5",
    "dpa_A2": "ΑΠΔΠΧ 1/2020, σημείο Α.2", "dpa_A3": "ΑΠΔΠΧ 1/2020, σημείο Α.3",
    "eaa_4_3": "EAA 2019/882, άρθρο 4(3)", "eaa_annex1_3_b_vi": "EAA, Παρ. I, ΙΙΙ β) vi)", "eaa_annex1_3_c": "EAA, Παρ. I, ΙΙΙ γ)",
    "n4994_5_2": "ν. 4994/2022, άρθρο 5 παρ. 2", "wad_4": "Οδηγία 2016/2102, άρθρο 4", "n4727_39_1": "ν. 4727/2020, άρθρο 39 παρ. 1",
    "ai_50_1": "AI Act, άρθρο 50(1)", "ai_50_2": "AI Act, άρθρο 50(2)", "ai_50_4": "AI Act, άρθρο 50(4)", "ai_50_5": "AI Act, άρθρο 50(5)",
    "ai_3_4": "AI Act, άρθρο 3(4)", "ai_rec_132": "AI Act, αιτ. σκέψη 132", "en301549": "EN 301 549 §9",
}

EXTERNAL = {
    "en301549": {"cite": "EN 301 549 v3.2.1, ενότητα 9 (WCAG 2.1 A/AA)", "title": "Εναρμονισμένο ευρωπαϊκό πρότυπο προσβασιμότητας",
                 "text": [], "url": "https://www.etsi.org/deliver/etsi_en/301500_301599/301549/03.02.01_60/en_301549v030201p.pdf",
                 "source": "ETSI (αγγλικά)", "note": "Τεχνικό πρότυπο, όχι νόμος· δεν παρατίθεται αυτολεξεί. Οι νόμοι παραπέμπουν σε αυτό για το πώς μετράται η προσβασιμότητα."},
}


@lru_cache(maxsize=1)
def provisions() -> dict:
    laws = json.loads(DATA.read_text(encoding="utf-8"))
    laws.update(EXTERNAL)
    return laws


def _names(findings, key) -> list[str]:
    out = []
    for f in findings:
        v = (f.get("detail") or {}).get(key)
        if v and v not in out:
            out.append(v)
    return out


def _list(xs, n=4) -> str:
    xs = list(xs)
    return ", ".join(xs[:n]) + (f" και άλλα {len(xs) - n}" if len(xs) > n else "")


def gap(rule_id: str, status: str, findings: list[dict], meta: dict) -> tuple[str, str]:
    """-> (kind, sentence). kind: missing | review | met | not_checked."""
    if status == "pass":
        return "met", "Ο έλεγχος δεν βρήκε ένδειξη ότι λείπει αυτό που ζητά η επισημασμένη φράση."
    if status in ("skipped", "info"):
        if rule_id == "P4":
            return "not_checked", ("Δεν ελέγχθηκε: το banner δεν είχε κουμπί «Απόρριψη», άρα δεν υπήρξε άρνηση για να "
                                   "φανεί αν τηρείται. Την ύπαρξη του κουμπιού το εργαλείο δεν την κρίνει μόνο του "
                                   "(βλ. «Τι δεν ελέγχθηκε»· η ΑΠΔΠΧ, σημείο Γ.4, ζητά αποδοχή και απόρριψη από το ίδιο επίπεδο).")
        return "not_checked", "Ο κανόνας δεν μπόρεσε να εφαρμοστεί σε αυτή τη σελίδα, άρα δεν κρίνεται τίποτα."
    review = status == "warn"
    if rule_id == "P1":
        names = _names(findings, "name")
        if review:
            return "review", (f"Γράφτηκαν πριν τη συναίνεση cookies ({_list(names)}) χωρίς σκληρό αποδεικτικό ιχνηλάτησης. "
                              "Αν είναι «απολύτως αναγκαία» (εξαίρεση της ίδιας διάταξης) το κρίνει άνθρωπος.")
        return "missing", (f"Πριν από οποιοδήποτε κλικ του επισκέπτη γράφτηκαν τα cookies {_list(names)}. "
                           "Συγκατάθεση δεν είχε δοθεί, όπως ζητά η επισημασμένη φράση.")
    if rule_id == "P2":
        hard = [f for f in findings if (f.get("detail") or {}).get("category") != "tag-manager"]
        hosts = _names(hard or findings, "host")
        if review:
            return "review", (f"Πριν τη συναίνεση φόρτωσε {_list(hosts)} (tag manager ή άγνωστος τρίτος). "
                              "Αν στέλνει δεδομένα θέλει έλεγχο από άνθρωπο.")
        return "missing", (f"Ο browser έστειλε requests σε {_list(hosts)} πριν από οποιαδήποτε επιλογή του επισκέπτη. "
                           "Συγκατάθεση δεν είχε δοθεί.")
    if rule_id == "P4":
        what = _names(findings, "host") + _names(findings, "name")
        return ("review" if review else "missing"), (
            f"Μετά το κλικ στο «Απόρριψη» και την επαναφόρτωση: {_list(what) or 'συνέχισε η ιχνηλάτηση'}. "
            "Η άρνηση του επισκέπτη δεν τηρήθηκε.")
    if rule_id == "A11Y":
        rules = [f"{(f.get('detail') or {}).get('rule')} (WCAG {', '.join(c.get('sc', '') for c in (f.get('detail') or {}).get('criteria') or [])})"
                 for f in findings if (f.get("detail") or {}).get("rule")]
        s = f"Το axe-core βρήκε: {_list(rules)}."
        return ("review" if review else "missing"), s + (" Είναι ήσσονος σοβαρότητας ή το site δεν δήλωσε ποιος είναι." if review else "")
    if rule_id == "T1":
        if review:
            return "review", ("Υπάρχει κουμπί chat χωρίς ένδειξη ΤΝ. Η ενημέρωση οφείλεται «το αργότερο κατά τη στιγμή της "
                              "πρώτης αλληλεπίδρασης», που το εργαλείο δεν ανοίγει· ίσως απαντά και άνθρωπος.")
        return "missing", ("Ανοιχτό παράθυρο συνομιλίας χωρίς ορατή ένδειξη ότι απαντά σύστημα ΤΝ, πριν από την πρώτη "
                           "αλληλεπίδραση. Αν είναι «προφανές» (εξαίρεση της 50(1)) το κρίνει άνθρωπος.")
    if rule_id == "T2":
        return "review", ("Εικόνα με μηχαναγνώσιμη σήμανση ΤΝ χωρίς ορατή επισήμανση. Γνωστοποίηση οφείλεται μόνο αν είναι "
                          "«προϊόν βαθυπαραποίησης», και αυτό το κρίνει άνθρωπος.")
    return ("review" if review else "missing"), "Δες τα ευρήματα του κανόνα."


def refs_for(result: dict, meta: dict | None = None) -> list[dict]:
    """[{basis, laws: [{id, cite, title, url, source, note, text, mark, judge, kind, gap}]}] for one rule result."""
    meta = meta or {}
    laws = provisions()
    findings = result.get("findings") or []
    kind, sentence = gap(result.get("rule_id", ""), result.get("status", ""), findings, meta)
    alt = any((f.get("detail") or {}).get("rule") in ("image-alt", "input-image-alt", "area-alt", "svg-img-alt", "role-img-alt",
                                                       "object-alt") for f in findings)
    out = []
    for line in result.get("legal_basis") or []:
        ids: list[str] = []
        for frag, lids in BASIS:
            if frag in line:
                ids += [i for i in lids if i not in ids]
        if "eaa_annex1_3_c" in ids and alt:
            ids.insert(ids.index("eaa_annex1_3_c"), "eaa_annex1_3_b_vi")
        items = []
        for i in ids:
            law = laws.get(i)
            if not law:
                continue
            items.append({"id": i, "short": SHORT.get(i, ""), **{k: law.get(k, "") for k in ("cite", "title", "url", "source", "note", "retrieved")},
                          "text": law.get("text", []), "mark": MARK.get(i, []), "judge": JUDGEMENT.get(i, []),
                          "kind": kind, "gap": sentence})
        out.append({"basis": line, "laws": items})
    return out


# ----------------------------------------------------------------------------- per finding
# The exact sentence of each provision a finding is judged by (each must occur verbatim in laws.json).
SENT = {
    "ep_consent": ("eprivacy_5_3", "η αποθήκευση πληροφοριών ή η απόκτηση πρόσβασης σε ήδη αποθηκευμένες πληροφορίες στον "
                   "τερματικό εξοπλισμό συνδρομητή ή χρήστη επιτρέπεται μόνον εάν ο συγκεκριμένος συνδρομητής ή χρήστης έχει "
                   "δώσει τη συγκατάθεσή του"),
    "ep_exception": ("eprivacy_5_3", "Τούτο δεν εμποδίζει οιαδήποτε τεχνικής φύσεως αποθήκευση ή πρόσβαση, αποκλειστικός σκοπός "
                     "της οποίας είναι η διενέργεια της διαβίβασης μιας επικοινωνίας μέσω δικτύου ηλεκτρονικών επικοινωνιών ή "
                     "που είναι απολύτως αναγκαία για να μπορεί ο πάροχος υπηρεσίας της κοινωνίας της πληροφορίας την οποία "
                     "έχει ζητήσει ρητά ο συνδρομητής ή ο χρήστης να παρέχει τη συγκεκριμένη υπηρεσία"),
    "gr_consent": ("n3471_4_5", "Η αποθήκευση πληροφοριών ή η απόκτηση πρόσβασης σε ήδη αποθηκευμένες πληροφορίες στον "
                   "τερματικό εξοπλισμό συνδρομητή ή χρήστη επιτρέπεται μόνο αν ο συγκεκριμένος συνδρομητής ή χρήστης έχει "
                   "δώσει τη συγκατάθεσή του"),
    "gr_exception": ("n3471_4_5", "Τα παραπάνω δεν εμποδίζουν την οποιαδήποτε τεχνικής φύσεως αποθήκευση ή πρόσβαση, "
                     "αποκλειστικός σκοπός της οποίας είναι η διενέργεια της διαβίβασης μίας επικοινωνίας μέσω δικτύου "
                     "ηλεκτρονικών επικοινωνιών ή η οποία είναι αναγκαία για την παροχή υπηρεσίας της κοινωνίας της "
                     "πληροφορίας, την οποία έχει ζητήσει ρητά ο χρήστης ή ο συνδρομητής"),
    "gdpr_consent": ("gdpr_6_1_a", "το υποκείμενο των δεδομένων έχει συναινέσει στην επεξεργασία των δεδομένων προσωπικού "
                     "χαρακτήρα του για έναν ή περισσότερους συγκεκριμένους σκοπούς"),
    "gdpr_withdraw": ("gdpr_7_3", "Το υποκείμενο των δεδομένων έχει δικαίωμα να ανακαλέσει τη συγκατάθεσή του ανά πάσα στιγμή."),
    "dpa_any": ("dpa_A1", "Για την τοποθέτηση ενός ιχνηλάτη σε τερματική συσκευή απαιτείται κατ’ αρχήν η συγκατάθεση του χρήστη"),
    "dpa_exempt": ("dpa_A2", "Οι ιχνηλάτες που εξαιρούνται από την υποχρέωση λήψης συγκατάθεσης είναι εκείνοι που θεωρούνται "
                   "τεχνικά απαραίτητοι για την πραγματοποίηση της σύνδεσης στην ιστοσελίδα ή για την παροχή της υπηρεσίας "
                   "διαδικτύου την οποία έχει ζητήσει ο ίδιος ο χρήστης."),
    "dpa_ads": ("dpa_A3", "επιτρέπονται μόνο εφόσον έχει ληφθεί προηγουμένως η συγκατάθεση του χρήστη"),
    "dpa_analytics": ("dpa_A4", "Η χρήση ιχνηλατών τρίτων, όπως η υπηρεσία Google Analytics με σκοπό την στατιστική ανάλυση "
                      "(web analytics), μπορεί να γίνει μόνο κατόπιν συγκατάθεσης του χρήστη της ιστοσελίδας."),
    "dpa_nochoice": ("dpa_C3", "Ελλείψει οποιασδήποτε εκδήλωσης επιλογής (ούτε αποδοχής ούτε απόρριψης), δεν πρέπει να γίνεται "
                     "χρήση κανενός μη απαραίτητου ιχνηλάτη."),
    "dpa_same_level": ("dpa_C4", "Θα πρέπει ο χρήστης να μπορεί, με τον ίδιο αριθμό ενεργειών («κλικ») και από το ίδιο επίπεδο, "
                       "είτε να αποδέχεται τη χρήση των ιχνηλατών (εκείνων για τους οποίους απαιτείται συγκατάθεση) είτε να την "
                       "απορρίπτει"),
    "eaa_alt": ("eaa_annex1_3_b_vi", "συμπληρώνοντας κάθε περιεχόμενο που δεν είναι κείμενο με εναλλακτική παρουσίαση του "
                "συγκεκριμένου περιεχομένου"),
    "eaa_web": ("eaa_annex1_3_c", "με την εξασφάλιση της συνεπούς και κατάλληλης προσβασιμότητας των διαδικτυακών τόπων"),
    "gr_eaa": ("n4994_5_2", "όλες οι υπηρεσίες τηρούν τις απαιτήσεις προσβασιμότητας"),
    "wad": ("wad_4", "οι οργανισμοί του δημόσιου τομέα λαμβάνουν τα απαραίτητα μέτρα για να προσδώσουν στους ιστότοπους τους "
            "και στις εφαρμογές για φορητές συσκευές μεγαλύτερη προσβασιμότητα"),
    "gr_public": ("n4727_39_1", "Οι οργανισμοί του δημόσιου τομέα σχεδιάζουν, αναπτύσσουν, λειτουργούν και συντηρούν ιστότοπους "
                  "και εφαρμογές για φορητές συσκευές, τηρώντας τις αρχές της προσβασιμότητας"),
    "ai_inform": ("ai_50_1", "επιτρέπει στα ενδιαφερόμενα φυσικά πρόσωπα να ενημερώνονται ότι αλληλεπιδρούν με σύστημα ΤΝ"),
    "ai_obvious": ("ai_50_1", "εκτός εάν αυτό είναι προφανές από τη σκοπιά φυσικού προσώπου που είναι ευλόγως καλά ενημερωμένο, "
                   "παρατηρητικό και προσεκτικό, λαμβανομένων υπόψη των περιστάσεων και του πλαισίου χρήσης"),
    "ai_when": ("ai_50_5", "με σαφή και διακριτό τρόπο, το αργότερο κατά τη στιγμή της πρώτης αλληλεπίδρασης ή έκθεσης"),
    "ai_deepfake": ("ai_50_4", "Οι φορείς εφαρμογής συστήματος ΤΝ που δημιουργεί ή χειρίζεται περιεχόμενο εικόνας, ήχου ή "
                    "βίντεο που συνιστά προϊόν βαθυπαραποίησης, γνωστοποιούν ότι το περιεχόμενο έχει παραχθεί ή υποστεί "
                    "χειρισμό τεχνητά"),
    "ai_marking": ("ai_50_2", "τα στοιχεία εξόδου του συστήματος ΤΝ επισημαίνονται σε μηχαναγνώσιμο μορφότυπο"),
}

VERDICT = {"violation": "Ένδειξη παραβίασης", "review": "Θέλει ανθρώπινη κρίση", "ok": "Επιτρέπεται / τηρείται",
           "not_checked": "Δεν κρίθηκε"}
KIND = {"violation": "missing", "review": "review", "ok": "met", "not_checked": "not_checked"}
ALT_RULES = {"image-alt", "input-image-alt", "area-alt", "svg-img-alt", "role-img-alt", "object-alt"}


def _ref(key: str, verdict: str, why: str) -> dict:
    lid, sentence = SENT[key]
    law = provisions()[lid]
    return {"id": lid, "short": SHORT.get(lid, ""), **{k: law.get(k, "") for k in ("cite", "title", "url", "source", "note", "retrieved")},
            "text": law.get("text", []), "mark": [sentence], "judge": [], "sentence": sentence,
            "kind": KIND[verdict], "gap": why}


def _rule_of(f: dict) -> tuple[str, str]:
    d = f.get("detail") or {}
    return d.get("rule") or "", ", ".join(c.get("sc", "") for c in d.get("criteria") or [])


def meta_banner_found(f: dict) -> bool:
    return bool((f.get("detail") or {}).get("_banner_found", True))


def judge_finding(rule_id: str, status: str, f: dict, basis_ids: set[str]) -> dict | None:
    """-> {verdict, label, why, refs:[...]} : which sentence of which provision this one finding is judged by."""
    d, msg = f.get("detail") or {}, f.get("message") or ""
    def out(verdict, why, keys):
        return {"verdict": verdict, "label": VERDICT[verdict], "why": why, "refs": [_ref(k, verdict, why) for k in keys]}
    if rule_id == "P1":
        name, cls, label = d.get("name", ""), d.get("class", ""), d.get("label", "")
        if cls == "tracking":
            dpa = "dpa_analytics" if "analytics" in label.lower() else "dpa_ads" if "marketing" in label.lower() else "dpa_any"
            return out("violation", f"Το cookie «{name}» ({label}) γράφτηκε πριν από κάθε επιλογή του επισκέπτη. Η διάταξη "
                                    "το επιτρέπει μόνο με συγκατάθεση· συγκατάθεση δεν είχε δοθεί.",
                       ["ep_consent", "gr_consent", dpa])
        if name:
            return out("review", f"Το cookie «{name}» γράφτηκε πριν από κάθε επιλογή. Χωρίς συγκατάθεση επιτρέπεται μόνο αν είναι "
                                 "απολύτως αναγκαίο για την υπηρεσία που ζήτησε ο επισκέπτης (εξαίρεση της διάταξης). Το αν "
                                 "είναι, το κρίνει άνθρωπος: τι κάνει αυτό το cookie;",
                       ["ep_exception", "gr_exception", "dpa_exempt"])
        return None
    if rule_id in ("P2", "P4") and d.get("host"):
        host, cat, vendor = d.get("host"), d.get("category", ""), d.get("vendor") or d.get("host")
        after = rule_id == "P4"
        if cat in ("tag-manager", "unlisted-heuristic") or "αμφιλεγόμενο" in msg:
            return out("review", f"Φόρτωσε το {vendor} ({host}). Από μόνο του δεν αποδεικνύει ιχνηλάτηση· αν μέσω αυτού "
                                 "τρέχουν μη απαραίτητοι ιχνηλάτες χωρίς επιλογή του επισκέπτη, ισχύει η επισημασμένη φράση.",
                       ["dpa_nochoice", "ep_exception"])
        dpa = "dpa_analytics" if cat == "analytics" else "dpa_ads" if cat in ("marketing", "advertising", "ads") else "dpa_any"
        if d.get("consent_mode") == "denied":
            # the rule already sent it to review (WARN): every hit declared Consent Mode "denied", i.e. cookieless;
            # whether a cookieless ping still needs consent under 5(3) is interpretation (EDPB 2/2023)
            when = "μετά την «Απόρριψη»" if after else "πριν από κάθε επιλογή"
            return out("review", f"Ο browser έστειλε αιτήματα στο {vendor} ({host}) {when}, αλλά κάθε αίτημα δηλώνει Google "
                                 "Consent Mode «χωρίς συναίνεση»: η Google λέει ότι στέλνονται χωρίς cookie ή αναγνωριστικό, "
                                 "και αυτό το εργαλείο δεν μπορεί να το επαληθεύσει. Αν και τέτοια αποστολή θέλει συγκατάθεση "
                                 "κατά το 5(3) είναι ερμηνεία (EDPB, Κατευθυντήριες Γραμμές 2/2023): το κρίνει άνθρωπος.",
                       ["ep_consent", dpa])
        if after:
            return out("violation", f"Ο επισκέπτης πάτησε «Απόρριψη», κι όμως ο browser έστειλε δεδομένα στο {vendor} ({host}). "
                                    "Χωρίς συγκατάθεση η επεξεργασία δεν έχει αυτή τη νόμιμη βάση.",
                       ["gdpr_consent", "ep_consent", dpa])
        return out("violation", f"Ο browser έστειλε δεδομένα (IP, αναγνωριστικά) στο {vendor} ({host}) πριν από κάθε επιλογή. "
                                "Νόμιμη βάση θα ήταν η συγκατάθεση, που δεν είχε δοθεί.",
                   ["ep_consent", "gdpr_consent", dpa])
    if rule_id == "P4":
        if d.get("name") or "μετά την «Απόρριψη»" in msg:
            return out("violation", "Μετά την «Απόρριψη» γράφτηκε ή ανανεώθηκε cookie ιχνηλάτησης: η άρνηση του επισκέπτη δεν "
                                    "τηρήθηκε.", ["ep_consent", "gdpr_consent", "gdpr_withdraw"])
        if "Απόρριψη" in msg or "banner" in msg:
            if not (meta_banner_found(f)):
                return out("not_checked", "Δεν βρέθηκε banner συναίνεσης, άρα δεν υπήρχε «Απόρριψη» να πατηθεί. Αν το site δεν "
                                          "χρησιμοποιεί μη απαραίτητα cookies ή trackers (δες P1, P2), δεν χρειάζεται καν "
                                          "banner· αν χρησιμοποιεί, η απουσία επιλογής είναι το πρόβλημα (ΑΠΔΠΧ Γ.3).",
                           ["dpa_nochoice"])
            return out("not_checked", "Υπάρχει banner, αλλά χωρίς κουμπί «Απόρριψη» ούτε στο 2ο επίπεδο, άρα δεν υπήρξε άρνηση "
                                      "για να φανεί αν τηρείται. Το αν λείπει το κουμπί το κρίνει άνθρωπος: η ΑΠΔΠΧ ζητά "
                                      "αποδοχή και απόρριψη με τον ίδιο κόπο και από το ίδιο επίπεδο.", ["dpa_same_level"])
        return None
    if rule_id == "A11Y":
        axe, sc = _rule_of(f)
        if not axe:
            if status == "pass":
                keys = ["wad"] if "wad_4" in basis_ids else ["eaa_web"]
                n = len(d.get("pages") or []) or 1
                return out("ok", f"Το axe-core έτρεξε σε {n} σελίδ{'α' if n == 1 else 'ες'} και δεν βρήκε παραβίαση WCAG 2.1 A/AA "
                                 "που ανιχνεύεται αυτόματα. Τα κριτήρια που θέλουν άνθρωπο (~60–70 %, π.χ. αν το εναλλακτικό "
                                 "κείμενο περιγράφει σωστά την εικόνα) δεν ελέγχθηκαν.", keys)
            return None
        verdict = "violation" if status == "fail" else "review"
        what = d.get("help") or axe
        if "wad_4" in basis_ids:
            keys = ["wad", "gr_public"]
        else:
            keys = (["eaa_alt"] if axe in ALT_RULES else ["eaa_web"]) + (["gr_eaa"] if "n4994_5_2" in basis_ids else [])
        why = f"«{what}» (WCAG {sc}): " + ("εικόνες χωρίς εναλλακτικό κείμενο, ενώ η διάταξη ζητά εναλλακτική παρουσίαση για "
                                           "ό,τι δεν είναι κείμενο." if axe in ALT_RULES else
                                           "το site δεν είναι προσβάσιμο σε αυτό το σημείο, όπως ζητά η διάταξη.")
        if verdict == "review":
            why += " Το site δεν δήλωσε ότι υπάγεται στον νόμο, ή η παραβίαση είναι ήσσονος σοβαρότητας."
        return out(verdict, why, keys)
    if rule_id == "T1":
        if status == "fail":
            return out("violation", "Το παράθυρο συνομιλίας ήταν ανοιχτό χωρίς καμία ένδειξη ότι απαντά σύστημα ΤΝ. Εξαίρεση: αν "
                                    "είναι «προφανές» (δεύτερη επισημασμένη φράση), που το κρίνει άνθρωπος.",
                       ["ai_inform", "ai_when", "ai_obvious"])
        if status == "warn":
            return out("review", "Υπάρχει chat χωρίς ένδειξη ΤΝ, αλλά κλειστό ή ίσως με άνθρωπο. Η ενημέρωση οφείλεται το αργότερο "
                                 "στην πρώτη αλληλεπίδραση, που το εργαλείο δεν ανοίγει.", ["ai_when", "ai_inform"])
        if "ορατή ένδειξη" in msg:
            return out("ok", "Το chat δείχνει ορατά ότι πρόκειται για σύστημα ΤΝ, πριν από την πρώτη αλληλεπίδραση.",
                       ["ai_inform", "ai_when"])
        return None
    if rule_id == "T2":
        if "καμία ορατή" in msg:
            return out("review", "Η εικόνα φέρει μηχαναγνώσιμη σήμανση ΤΝ αλλά καμία ορατή ένδειξη. Γνωστοποίηση οφείλεται μόνο αν "
                                 "είναι «προϊόν βαθυπαραποίησης»· αυτό το κρίνει άνθρωπος.", ["ai_deepfake"])
        if "ορατή επισήμανση" in msg:
            return out("ok", "Η εικόνα φέρει σήμανση ΤΝ και ορατή επισήμανση για τον επισκέπτη.", ["ai_deepfake", "ai_marking"])
        if "όχι AI" in msg:
            return out("ok", "Η εικόνα έχει υπογεγραμμένη προέλευση (C2PA), π.χ. από κάμερα, χωρίς σήμανση ότι παράχθηκε με ΤΝ· "
                             "δεν τίθεται θέμα γνωστοποίησης.", ["ai_deepfake"])
        return None
    return None


def _short_list(xs: list[str], n: int = 5, total: int | None = None) -> str:
    total = len(xs) if total is None else total
    return ", ".join(xs[:n]) + (f" και άλλα {total - n}" if total > n else "")


def pass_reason(rule_id: str, status: str, meta: dict) -> dict | None:
    """For a rule that passed: what was looked at, and the sentence of the law it is measured against.
    Always tells "nothing was there" apart from "it was there, and it is allowed (and why)"."""
    if status != "pass":
        return None
    ck = meta.get("checked") or {}
    def out(why, keys, kind="ok"):
        return {"verdict": kind, "label": VERDICT[kind] if kind != "ok" else "Τι ελέγχθηκε", "case": None,
                "why": why, "refs": [_ref(k, kind, why) for k in keys]}
    if rule_id == "P1":
        n, ess = ck.get("cookies_preconsent"), ck.get("cookies_essential") or []
        if n is None:
            return None
        if n == 0:
            r = out("Δεν υπήρχε τίποτα να κριθεί: πριν από κάθε επιλογή του επισκέπτη δεν γράφτηκε κανένα cookie, άρα "
                    "δεν έγινε αποθήκευση που να χρειάζεται συγκατάθεση.", ["ep_consent"])
            r["case"] = "nothing"
            return r
        r = out(f"Υπήρχαν {n} cookies πριν από κάθε επιλογή" + (f" ({_short_list(ess, 6)})" if ess else "") + ", και κρίθηκαν "
                "όλα αυστηρά απαραίτητα (π.χ. συνεδρίας, ασφάλειας ή αποθήκευσης της επιλογής του banner). Αυτά "
                "επιτρέπονται χωρίς συγκατάθεση, βάσει της εξαίρεσης.", ["ep_exception", "dpa_exempt"])
        r["case"] = "allowed"
        return r
    if rule_id == "P2":
        n = ck.get("requests_preconsent", meta.get("requests_preconsent"))
        if n is None:
            return None
        hosts, k = ck.get("third_party_hosts_preconsent") or [], ck.get("third_party_count_preconsent", 0)
        count = "1 request" if n == 1 else f"{n} requests"
        if not k:
            own = ("έγινε 1 request, προς το ίδιο το site" if n == 1 else
                   f"έγιναν {count}, όλα προς το ίδιο το site" if n else "δεν έγινε κανένα request")
            r = out(f"Δεν υπήρχε τίποτα να κριθεί: πριν από κάθε επιλογή {own}. Κανένα δεν πήγε σε τρίτο, άρα δεν "
                    "στάλθηκαν δεδομένα σε τρίτους.", ["ep_consent", "gdpr_consent"])
            r["case"] = "nothing"
            return r
        to = "έναν τρίτο" if k == 1 else f"{k} τρίτους"
        r = out(f"Υπήρχαν requests προς {to} πριν από κάθε επιλογή ({_short_list(hosts, 5, k)}), αλλά κανένας δεν είναι "
                "γνωστός tracker (π.χ. γραμματοσειρές, CDN, χάρτες). Δεν μετρούν ως ιχνηλάτηση· αν κάποιος από αυτούς "
                "συλλέγει δεδομένα για δικό του σκοπό, το κρίνει άνθρωπος.", ["ep_exception", "gdpr_consent"])
        r["case"] = "allowed"
        return r
    if rule_id == "P4":
        if not meta.get("reject_clicked"):
            return None
        layer = meta.get("reject_layer")
        clicked = "Πατήθηκε «Απόρριψη»" + (f" ({layer}ο επίπεδο)" if layer else "") + " και η σελίδα ξαναφορτώθηκε."
        hosts, k = ck.get("third_party_hosts_postreject") or [], ck.get("third_party_count_postreject", 0)
        cookies = ck.get("cookies_postreject_names") or []
        parts, allowed = [], False
        if k:
            allowed = True
            to = "έναν τρίτο" if k == 1 else f"{k} τρίτους"
            parts.append(f"έγιναν requests προς {to} ({_short_list(hosts, 4, k)}) που δεν είναι γνωστοί trackers")
        if cookies:
            allowed = True
            m = len(cookies)
            parts.append((f"έμεινε 1 cookie ({cookies[0]})" if m == 1 else f"έμειναν {m} cookies ({_short_list(cookies, 4)})")
                         + " που δεν είναι ιχνηλάτησης, συνήθως για να θυμάται την ίδια την απόρριψη ή τη συνεδρία")
        if not allowed:
            r = out(clicked + " Μετά την απόρριψη δεν έγινε κανένα request σε τρίτο και δεν γράφτηκε κανένα cookie "
                    "ιχνηλάτησης. Η άρνηση τηρήθηκε.", ["gdpr_withdraw", "ep_consent"])
            r["case"] = "nothing"
            return r
        r = out(clicked + " Μετά την απόρριψη " + " και ".join(parts) + ". Τίποτα από αυτά δεν είναι ιχνηλάτηση, άρα η "
                "άρνηση τηρήθηκε.",
                ["gdpr_withdraw", "ep_exception"])
        r["case"] = "allowed"
        return r
    if rule_id == "T1":
        if meta.get("chat_vendors"):
            return None
        r = out("Δεν υπήρχε τίποτα να κριθεί: δεν βρέθηκε chat ή chatbot στη σελίδα, άρα η υποχρέωση ενημέρωσης δεν τίθεται.",
                ["ai_inform"])
        r["case"] = "nothing"
        return r
    if rule_id == "T2":
        n = meta.get("images_checked", 0)
        if not n:
            r = out("Δεν υπήρχε τίποτα να κριθεί: η σελίδα δεν έχει φωτογραφίες (JPEG, PNG, WebP κ.ά.) που θα μπορούσαν να "
                    "φέρουν σήμανση AI. Γραφικά SVG και εικονίδια δεν ελέγχονται.", ["ai_deepfake"])
            r["case"] = "nothing"
            return r
        r = out(("Ελέγχθηκε 1 εικόνα· δεν φέρει" if n == 1 else f"Ελέγχθηκαν {n} εικόνες· καμία δεν φέρει") +
                " μηχαναγνώσιμη σήμανση AI (C2PA/IPTC). Δεν τίθεται θέμα γνωστοποίησης, εκτός αν ξέρεις ότι κάποια είναι "
                "AI χωρίς σήμανση (αυτό δεν ανιχνεύεται).", ["ai_deepfake"])
        r["case"] = "nothing"
        return r
    return None


def annotate(report: dict) -> dict:
    """Add 'basis_refs' (per legal-basis line), 'finding_refs' (per finding) and, for a rule that passed with nothing
    to show, 'pass_reason' (what was looked at and why it is allowed) to every result (in place)."""
    meta = report.get("meta") or {}
    for r in report.get("results") or []:
        r["basis_refs"] = refs_for(r, meta)
        ids = {law["id"] for b in r["basis_refs"] for law in b["laws"]}
        banner = bool((meta.get("banner") or {}).get("found"))
        r["finding_refs"] = [judge_finding(r.get("rule_id", ""), r.get("status", ""),
                                           {**f, "detail": {**(f.get("detail") or {}), "_banner_found": banner}}, ids)
                             for f in r.get("findings") or []]
        r["pass_reason"] = None if any(r["finding_refs"]) else pass_reason(r.get("rule_id", ""), r.get("status", ""), meta)
    return report

# Demo repo: fail → fix → pass (Μέρα 18)

Ένα σύγχρονο στατικό site («My Domain Site», specialty καφές με e-shop: αρχική με προϊόντα, «Η ιστορία μας», πολιτική απορρήτου· χωρίς CDN ή εξωτερικά fonts, όλες οι εικόνες SVG) σε δύο εκδόσεις, με το ίδιο design.
Το ίδιο site υπάρχει μέσα στο εργαλείο (`rulegate_gr/data/demo/`) ως ο «ιστότοπος δοκιμής» του desktop app· ένα test κρατά τα δύο αντίγραφα ίδια. Επειδή πουλά online, είναι
υπηρεσία ηλεκτρονικού εμπορίου κατά τον ν. 4994/2022 (EAA)· το δηλώνει με `--scope eaa` (ή στην εφαρμογή: «Ποιος έχει το site;» → e-shop), άρα η προσβασιμότητα είναι νομική υποχρέωση και ο A11Y μπλοκάρει.

| Φάκελος | Τι έχει | Gate |
|---|---|---|
| `site/` | GA + Meta Pixel πριν τη συναίνεση, banner χωρίς «Απόρριψη» (ο P4 δεν ελέγχεται), εικόνες χωρίς alt, ανοιχτό chatbot χωρίς ένδειξη AI | **BLOCKED** (P1, P2, A11Y, T1) |
| `site-fixed/` | trackers μόνο μετά από αποδοχή, «Απόρριψη» ισότιμη και σεβαστή στο reload, alt text, «Εικονικός βοηθός (AI)» | **PASSED** |

## Τρέξε το τοπικά

```bash
poetry run rulegate-gr gate --serve demo_repo/site --scope eaa --pages 2 --html before.html   # exit 1
poetry run rulegate-gr gate --serve demo_repo/site-fixed --scope eaa --pages 2 --html after.html   # exit 0
```

## Σε GitHub Actions

Το `.github/workflows/rulegate.yml` αυτού του φακέλου είναι έτοιμο για ένα repo που περιέχει μόνο το site:
σε κάθε pull request τρέχει `rulegate-gr gate --serve site` και το PR κοκκινίζει όσο υπάρχει blocker.
Σενάριο για το βίντεο:

1. Ανοίγεις PR με το `site/` → το check «RuleGate GR» αποτυγχάνει, η αναφορά ανεβαίνει ως artifact.
2. Κάνεις τις διορθώσεις του `site-fixed/` (diff: ~15 γραμμές) → το check γίνεται πράσινο.
3. Το merge επιτρέπεται. Ο κανόνας έγινε κώδικας που εμποδίζει τη μη συμμόρφωση *πριν* δημοσιευτεί.

Αυτό είναι η τεχνορύθμιση σε πράξη: design-based regulation (Lessig: «code is law») αντί για detection-based εποπτεία μετά το γεγονός.

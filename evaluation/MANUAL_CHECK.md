# Χειροκίνητος έλεγχος των έξι κανόνων (πρωτόκολλο για τον ερευνητή)

Σκοπός: να επιβεβαιώσεις **εσύ**, όχι άλλο πρόγραμμα, ότι κάθε FAIL/PASS του εργαλείου αντιστοιχεί σε κάτι που
βλέπεις με τα μάτια σου στον browser. Κάθε κανόνας κρίνεται από καταγεγραμμένα γεγονότα (cookies, requests, παραβιάσεις
axe, DOM, μεταδεδομένα), άρα κάθε εύρημα έχει ένα συγκεκριμένο σημείο στα DevTools όπου φαίνεται.

## Προετοιμασία (μία φορά)

1. Chrome, **νέο παράθυρο incognito** (Ctrl+Shift+N), γλώσσα el-GR, χωρίς extensions εκτός από το **axe DevTools**
   (δωρεάν έκδοση, Chrome Web Store· ελέγχει την ίδια έκδοση axe-core 4.14 που χρησιμοποιεί το εργαλείο).
2. F12 → Network: τσέκαρε **Preserve log** και **Disable cache**. Application → Cookies.
3. Το πακέτο ελέγχου:
   ```bash
   poetry run python scripts/manual_sample.py --seed 2026 --n 30 -o evaluation/manual_sites.csv
   poetry run python scripts/manual_pack.py evaluation/manual_sites.csv -o evaluation/manual_pack.html --csv evaluation/manual_round3.csv
   ```
   Το `manual_pack.html` έχει, ανά site και κανόνα, ακριβώς τι είδε το εργαλείο (λίστα cookies, hosts, selectors).
   Το `manual_round3.csv` έχει μία γραμμή ανά (site, κανόνας) με κενή στήλη `truth`: γράφεις `fail`, `pass` ή `unsure`
   και στο `note` τι είδες (π.χ. «_ga@.site.gr στο Application πριν από click»).

Χρόνος: περίπου 8–10 λεπτά ανά site. Δείγμα 30 sites = ένα απόγευμα.

## Ανά κανόνα: τι κοιτάς και πότε συμφωνείς με το εργαλείο

### P1 — cookies πριν από κάθε ενέργεια
1. Φόρτωσε την αρχική σελίδα. **Μην πατήσεις τίποτα** για 10 δευτερόλεπτα. Μετά κάνε **ένα scroll** μέχρι κάτω και πίσω
   (το scroll δεν είναι συγκατάθεση) και περίμενε άλλα 3-4 δευτερόλεπτα: το εργαλείο κοιτάζει ακριβώς αυτό το παράθυρο.
2. Application → Cookies → κάθε domain. Σύγκρινε με τη λίστα «P1: cookies πριν τη συναίνεση» του πακέτου.
3. Για κάθε cookie που το εργαλείο λέει **tracking**: υπάρχει στη λίστα σου, με το ίδιο domain; Είναι όντως analytics
   ή διαφήμισης (`_ga*`, `_gid`, `_fbp`, `_gcl_au`, `_ttp`, `_uetsid`, `_hjSession*`, `IDE`, `uid`…); Αν δεν είσαι σίγουρος
   για ένα όνομα, κλικ στο Network → φίλτρο με το όνομα → ποιο script το έγραψε (Initiator).
4. `truth = fail` αν **έστω ένα** τέτοιο cookie υπάρχει πριν από κάθε ενέργεια. `truth = pass` αν υπάρχουν μόνο cookies
   συνεδρίας/ασφάλειας/CMP (π.χ. `PHPSESSID`, `csrftoken`, `CookieConsent`, `OptanonConsent`, `__cf_bm`).
5. Διαφωνίες που αξίζει να σημειώσεις: cookie που το εργαλείο λέει tracking αλλά εσύ το βλέπεις ως αναγκαίο
   (γράψε γιατί), ή tracking cookie που βλέπεις εσύ και το εργαλείο δεν ανέφερε (πιθανό false negative).
   Ειδική περίπτωση, **WARN «ιχνηλάτηση κατά λίστα, χρειάζεται ανθρώπινη κρίση»** (π.χ. οικογένεια `sbjs_*` του
   WooCommerce): εδώ το εργαλείο **δεν κρίνει**, γιατί ο νόμος ζητά το «απολύτως αναγκαίο» και αυτό δεν μετριέται.
   Εσύ επιβεβαιώνεις μόνο τα γεγονότα: το cookie υπάρχει, το domain είναι του ίδιου του site, η τιμή του είναι
   ρύθμιση (π.χ. `typ=typein|||src=(direct)`) και όχι αναγνωριστικό, και είναι συνεδρίας ή σύντομης διάρκειας.
   Αν όλα ισχύουν → `pass` με note «WARN σωστό: πρώτου μέρους, χωρίς αναγνωριστικό». Αν δεις ότι το cookie είναι
   τρίτου μέρους ή έχει τιμή-αναγνωριστικό με διάρκεια ημερών → `fail` (το εργαλείο έπρεπε να το κόψει).
   Το FAIL του P1 προκύπτει μόνο από πέντε σκληρά αποδεικτικά: vendor της χειροποίητης λίστας (GA, Meta, Ads…),
   δήλωση Targeting από το CMP του site, γράψιμο από tracker host, domain τρίτου, ή τιμή-αναγνωριστικό ≥ 1 ημέρα.

### P2 — requests προς trackers πριν από κάθε ενέργεια
1. Ίδια φόρτωση (ή ξανά σε νέο incognito). Network → φίλτρο **Third-party requests** ή γράψε έναν-έναν τους hosts
   από τη λίστα «P2: trackers» του πακέτου (π.χ. `google-analytics`, `doubleclick`, `facebook.net`, `tiktok`, `clarity`,
   `adman`, `smartadserver`).
2. `truth = fail` αν **έστω ένα** request προς host διαφήμισης/analytics έγινε πριν πατήσεις οτιδήποτε.
   Προσοχή: `googletagmanager.com` μόνο του **δεν** μετρά (το εργαλείο το δίνει WARN)· μετρά ό,τι φορτώνει μετά από αυτό.
   Cookieless μετρήσεις (Cloudflare Insights) **δεν** μετρούν (WARN). Αν το pack δείχνει WARN «εκτός λίστας, μονοπάτι που
   μοιάζει με ιχνηλάτηση», κοίτα αυτόν τον host: αν είναι όντως διαφημιστικός/analytics γράψε `fail` με το όνομά του (κενό της λίστας).
3. Έλεγχος recall: κοίτα τα third-party hosts που **δεν** αναφέρει το εργαλείο. Αν ένας είναι προφανώς διαφημιστικός
   (π.χ. `*.adsrvr.org`, `*.criteo.com`) γράψε τον στο `note`: είναι κενό της λίστας trackers, διορθώνεται.

### P4 — μετά την «Απόρριψη»
1. Σε νέο incognito, Network με Preserve log. Φόρτωσε, περίμενε 5 s, πάτα **το ίδιο κουμπί** που αναφέρει το πακέτο
   («Απόρριψη όλων», «Μόνο τα απαραίτητα», …). Αν το pack λέει «2ο επίπεδο», άνοιξε πρώτα τις «Ρυθμίσεις» και πάτα την
   απόρριψη εκεί. Σημείωσε την ώρα του κλικ (η στήλη Time/Waterfall).
2. Περίμενε 8 s, κάνε **reload** (F5), περίμενε άλλα 8 s.
3. `truth = fail` αν **μετά** το κλικ εμφανίζεται request προς tracker host ή γράφεται νέο tracking cookie
   (Application → Cookies, σύγκρινε με πριν). Requests προς το CMP (cookiebot.com, onetrust…) για να αποθηκευτεί η
   επιλογή **δεν** μετρούν.
4. `truth = pass` αν τίποτα από τα παραπάνω. Αν το κουμπί δεν υπάρχει ή δεν δούλεψε, γράψε `unsure` + «δεν υπάρχει
   απόρριψη»: το εργαλείο εκεί βγάζει SKIPPED και δεν κρίνεται.

### A11Y — παραβιάσεις WCAG 2.1 A/AA
1. Στην αρχική (χωρίς κλικ), axe DevTools → **Scan ALL of my page**. Στο αποτέλεσμα κοίτα μόνο τις **Violations**
   (όχι Needs review, όχι Best practices).
2. Σύγκρινε τα rule ids με τη λίστα «A11Y» του πακέτου (π.χ. `color-contrast`, `link-name`, `image-alt`, `button-name`).
   Αριθμοί στοιχείων ±20 % είναι φυσιολογικοί (carousel, lazy περιεχόμενο)· το ερώτημα είναι αν **υπάρχει τουλάχιστον μία**
   παραβίαση WCAG A/AA.
3. `truth = fail` αν το axe δείχνει ≥1 violation με tag wcag2a/wcag2aa/wcag21a/wcag21aa. `truth = pass` αν 0.
   Γράψε στο `note` αν το εργαλείο είπε blocker (δημόσιος φορέας / EAA) ενώ κατά τη γνώμη σου ο ιστότοπος δεν
   είναι (ή το αντίστροφο): αυτό ελέγχει το `scope.py`, όχι το axe.

### T1 — chatbot χωρίς ένδειξη AI
1. Υπάρχει εικονίδιο/πλαίσιο chat; Αν ναι, **άνοιξέ** το (μόνο κλικ στο launcher, μη γράψεις).
2. Πριν γράψεις, φαίνεται πουθενά «ψηφιακός βοηθός», «bot», «AI», «αυτόματη απάντηση», «virtual assistant»;
3. `truth = fail` μόνο αν το πλαίσιο είναι **ανοιχτό στη φόρτωση** (ή ανοίγει μόνο του) και απαντά bot χωρίς καμία
   ένδειξη. Αν ανοίγει μόνο με κλικ ή είναι live-chat με άνθρωπο → `pass` (το εργαλείο δίνει WARN, που δεν κόβει).
   Γράψε το όνομα του vendor που βλέπεις (tawk.to, Zendesk, Moveo…).

### T2 — εικόνες με σήμανση AI χωρίς ορατή επισήμανση
1. Για κάθε εικόνα που αναφέρει το πακέτο: δεξί κλικ → «Άνοιγμα εικόνας σε νέα καρτέλα» → αντιγραφή URL →
   https://contentcredentials.org/verify (ή https://verify.contentauthenticity.org) → ανέβασε/επικόλλησε.
2. Αν το εργαλείο επαλήθευσης δείχνει «AI-generated / trainedAlgorithmicMedia» **και** στη σελίδα δεν υπάρχει καμία
   λεζάντα/alt/σήμα που να το λέει → `truth = fail` (ο κανόνας του εργαλείου δίνει WARN· κρίνουμε αν η σήμανση
   υπάρχει, όχι αν ισχύει η εξαίρεση του 50(4)). Αλλιώς `pass`.

## Μετά

```bash
poetry run python scripts/apply_review.py evaluation/manual_round3.csv evaluation/labels.csv --who manual
poetry run python scripts/evaluate.py evaluation/labels.csv --reports evaluation/reports --json evaluation/metrics.json
```

Το `manual_pack.py` αντιγράφει τα JSON των 30 sites στο `evaluation/reports/`, ώστε το `evaluate.py` να τα βρει.
Κριτήριο για να ξανατρέξει η απογραφή των 100.000: **καμία διαφωνία** ανά κανόνα στα 30 sites. Κάθε διαφωνία
διορθώνεται στον κώδικα (λίστα, κατηγορία cookie) ή υποβιβάζει την κατηγορία ευρήματος σε WARN με αιτιολογία στο
`rulegate_gr/rules.yaml`, και ο έλεγχος επαναλαμβάνεται για τα sites που επηρεάζονται.

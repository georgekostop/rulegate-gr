"""Every .gr domain in the Common Crawl domain-level web graph, by harmonic-centrality rank.

  python scripts/cc_gr_domains.py evaluation/census/gr_domains_cc.tsv

Streams the ~4 GB ranks file (184.6 M domains, cc-main-2025-jul-aug-sep) without storing it; ~7 minutes.
"""
"""(details) Stream the Common Crawl domain-level ranks file and keep every .gr domain (reversed form 'gr.xxx').
Output: tsv  harmonic_rank  pagerank_rank  n_hosts  domain  — sorted as in the source (by harmonic centrality)."""
import gzip, io, sys, time, urllib.request
URL = "https://data.commoncrawl.org/projects/hyperlinkgraph/cc-main-2025-jul-aug-sep/domain/cc-main-2025-jul-aug-sep-domain-ranks.txt.gz"
out = open(sys.argv[1], "w", encoding="utf-8", newline="\n")
t0 = time.time(); n = kept = 0; header = None
with urllib.request.urlopen(URL, timeout=120) as resp:
    with gzip.GzipFile(fileobj=resp) as gz:
        for raw in io.TextIOWrapper(gz, encoding="utf-8", errors="replace"):
            n += 1
            if raw.startswith("#"):
                header = raw.strip(); out.write("# " + header + "  (source: " + URL + ")\n"); continue
            parts = raw.rstrip("\n").split("\t")
            rev = parts[4]  # columns: harmonicc_pos harmonicc_val pr_pos pr_val host_rev n_hosts
            if rev.startswith("gr.") or rev == "gr":
                dom = ".".join(reversed(rev.split(".")))
                out.write("\t".join(parts[:-1] + [dom]) + "\n"); kept += 1
            if n % 5_000_000 == 0:
                print(f"{n/1e6:.0f}M lines, {kept} .gr, {time.time()-t0:.0f}s", flush=True)
out.close()
print(f"DONE: {n} lines, {kept} .gr domains in {time.time()-t0:.0f}s", flush=True)

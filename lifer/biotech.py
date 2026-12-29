"""What an uncultured organism might be worth.

The agent looks for enzyme families that have industrial or research uses,
for what the cell keeps that a host or partner might want, and for how much
of the proteome nobody can name. A family being present is not proof that
the organism does the thing. Everything here is a lead, not a finding.
"""
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from .sources import _get

UNIPROT = "https://rest.uniprot.org"
INTERPRO = "https://www.ebi.ac.uk/interpro/api"

# Each row: capability, where to look, the query, what it is used for.
# "uniprot" rows are a UniProtKB query added to (proteome:ID). "pfam" rows ask
# InterPro how many proteins of the proteome carry that Pfam family.
# "group" is "use" for things people put to work, "keeps" for pathways a host
# or partner might be keeping the cell for.
TABLE = [
    ("polyphosphate kinase and exopolyphosphatase", "use", "uniprot",
     "(ec:2.7.4.1) OR (ec:3.6.1.11)",
     "Polyphosphate handling, relevant to recovering phosphorus from wastewater."),
    ("glycoside hydrolases", "use", "uniprot", "(ec:3.2.1.*)",
     "Breaking down plant or other complex carbohydrate. Includes many housekeeping "
     "enzymes, so a hit alone says little."),
    ("cellulase", "use", "uniprot", "(ec:3.2.1.4)",
     "Cellulose breakdown, for biofuel and textile work."),
    ("chitinase", "use", "uniprot", "(ec:3.2.1.14)",
     "Chitin breakdown, for biocontrol and chitin processing."),
    ("lipase", "use", "uniprot", "(ec:3.1.1.3)",
     "Fat and oil processing, detergents, biodiesel."),
    ("secreted protease", "use", "uniprot", "(ec:3.4.*) AND (keyword:KW-0964)",
     "Protein breakdown outside the cell, for detergents and food processing."),
    ("nitrogenase", "use", "uniprot", "(ec:1.18.6.1)",
     "Fixing nitrogen from air. A partner may be keeping the cell for it."),
    ("hydrogenase", "use", "uniprot", "(ec:1.12.*)",
     "Making or using hydrogen, for biohydrogen and fuel-cell research."),
    ("flavin-dependent halogenase", "use", "pfam", "PF04820",
     "Adding halogens to natural products, a hard step in chemistry."),
    ("non-ribosomal peptide condensation domain", "use", "pfam", "PF00668",
     "Non-ribosomal peptide synthesis, a route to antibiotics and other natural products."),
    ("polyketide synthase dehydratase domain", "use", "pfam", "PF14765",
     "Modular polyketide synthesis, a route to antibiotics and other natural products."),
    ("ketosynthase domain", "use", "pfam", "PF00109",
     "Polyketide or fatty acid chain building. Also part of ordinary fatty acid "
     "synthesis, so a hit alone is weak."),
    ("CRISPR-associated proteins", "use", "uniprot",
     '(protein_name:"CRISPR-associated")',
     "Genome editing and defence research. Found by name, so it depends on annotation."),
    ("restriction and modification systems", "use", "uniprot", "(keyword:KW-0680)",
     "Cutting DNA at set sites, a standard molecular biology tool."),
    ("vitamin B12 synthesis (cobalamin)", "keeps", "uniprot",
     "(ec:2.1.1.151) OR (ec:6.3.5.10)",
     "A vitamin many hosts and partners cannot make."),
    ("riboflavin synthesis", "keeps", "uniprot", "(ec:3.5.4.25) OR (ec:2.5.1.78)",
     "A vitamin a host or partner may take from the cell."),
    ("biotin synthesis", "keeps", "uniprot", "(ec:2.8.1.6) OR (ec:6.3.3.3)",
     "A vitamin a host or partner may take from the cell."),
    ("thiamine synthesis", "keeps", "uniprot", "(ec:4.1.99.17) OR (ec:2.5.1.3)",
     "A vitamin a host or partner may take from the cell."),
    ("folate synthesis", "keeps", "uniprot", "(ec:2.5.1.15) OR (ec:6.3.2.12)",
     "A vitamin a host or partner may take from the cell."),
    ("tryptophan synthesis", "keeps", "uniprot", "(ec:4.2.1.20) OR (ec:4.1.3.27)",
     "An amino acid a host or partner may take from the cell."),
    ("lysine synthesis", "keeps", "uniprot", "(ec:4.1.1.20) OR (ec:2.3.1.117)",
     "An amino acid a host or partner may take from the cell."),
]

CAVEAT = ("A family being present is not proof that the organism does the thing; "
          "it only says the gene for a protein of that kind is annotated.")


def _uniprot_total(query):
    """Number of UniProtKB entries matching, read from the result header."""
    import urllib.request
    from .sources import UA
    url = (f"{UNIPROT}/uniprotkb/search?query={urllib.parse.quote(query)}"
           f"&size=1&fields=accession")
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return int(resp.headers.get("X-Total-Results", 0))
        except Exception as exc:          # noqa: BLE001 - network is flaky by nature
            last = exc
            import time
            time.sleep(1 + attempt)
    raise last


def _pfam_total(upid, pfam):
    """InterPro's count of proteins in the proteome with this Pfam family.

    InterPro answers 204 with no body when there are none, which _get would
    retry and then fail on, so the body is read here directly.
    """
    import json, time, urllib.request
    from .sources import UA
    url = (f"{INTERPRO}/protein/uniprot/proteome/uniprot/{upid}/entry/pfam/{pfam}/"
           f"?page_size=1")
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read().decode("utf-8", "replace")
            return int(json.loads(body).get("count", 0)) if body.strip() else 0
        except Exception as exc:          # noqa: BLE001 - network is flaky by nature
            last = exc
            time.sleep(1 + attempt)
    raise last


def _evidence(source, spec, upid):
    if source == "uniprot":
        return f"(proteome:{upid}) AND ({spec})"
    return f"InterPro: protein/uniprot/proteome/uniprot/{upid}/entry/pfam/{spec}"


def _count(source, spec, upid):
    if source == "uniprot":
        return _uniprot_total(f"(proteome:{upid}) AND ({spec})")
    return _pfam_total(upid, spec)


def _lineage(upid):
    data = _get(f"{UNIPROT}/proteomes/{upid}.json")
    ranks = [(l["scientificName"], l["taxonId"], l.get("rank", ""))
             for l in data.get("taxonLineage", []) if not l.get("hidden")]
    return data.get("proteinCount"), ranks


def relatives(upid, want=5, search=60):
    """Proteomes of near relatives, widening the group until there are enough.

    Returns the group used and a sample spread across it, so the comparison
    is with the group, not one neighbour.
    """
    size, ranks = _lineage(upid)
    for name, taxid, rank in reversed(ranks):
        if rank in ("domain", "kingdom"):
            break
        url = (f"{UNIPROT}/proteomes/search?query="
               f"{urllib.parse.quote(f'(taxonomy_id:{taxid})')}&size={search}"
               f"&fields=upid,organism,protein_count")
        found = [r for r in _get(url).get("results", [])
                 if r["id"] != upid and r.get("proteinCount")]
        if len(found) >= want:
            step = len(found) / want
            sample = [found[int(i * step)] for i in range(want)]
            return {"group": name, "rank": rank, "size": size,
                    "proteomes": [{"id": r["id"], "organism": r["taxonomy"]["scientificName"],
                                   "proteins": r["proteinCount"]} for r in sample]}
    return {"group": "", "rank": "", "size": size, "proteomes": []}


def _run(jobs):
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(lambda job: _count(*job), jobs))


def potential(upid, compare=True):
    """Capabilities present in the proteome that have a use, with what found them.

    Each record has capability, evidence (the query), count, and use. It also
    carries group ("use" or "keeps") and, when compare is on, how many of a
    sample of relatives hold the same family.
    """
    jobs = [(src, spec, upid) for _, _, src, spec, _ in TABLE]
    counts = _run(jobs)
    kin = relatives(upid) if compare else {"proteomes": []}
    kin_counts = []
    for rel in kin["proteomes"]:
        kin_counts.append(_run([(src, spec, rel["id"]) for _, _, src, spec, _ in TABLE]))
    out = []
    for i, (name, group, src, spec, use) in enumerate(TABLE):
        n = counts[i]
        if not n:
            continue
        rec = {"capability": name, "evidence": _evidence(src, spec, upid), "count": n,
               "use": use, "group": group}
        if kin["proteomes"]:
            rec["relatives_with"] = sum(1 for row in kin_counts if row[i])
            rec["relatives_sampled"] = len(kin_counts)
            rec["relatives_group"] = kin["group"]
        out.append(rec)
    return out


def unknown_fraction(upid):
    """How much of the proteome has no known function.

    Uncharacterised means named as an uncharacterised, hypothetical or DUF
    protein. no_domain_hit counts proteins with no InterPro match at all.
    """
    total = _uniprot_total(f"(proteome:{upid})")
    names = ('(protein_name:"uncharacterized protein") OR (protein_name:hypothetical) '
             'OR (protein_name:DUF*)')
    unchar = _uniprot_total(f"(proteome:{upid}) AND ({names})")
    bare = _uniprot_total(f"(proteome:{upid}) AND NOT (database:interpro)")
    return {"total": total, "uncharacterised": unchar,
            "share": round(unchar / total, 3) if total else 0.0,
            "no_domain_hit": bare,
            "evidence": f"(proteome:{upid}) AND ({names})"}


def reading(potential, unknown):
    """A short plain-English reading of the above, with the caveats."""
    uses = [p for p in potential if p.get("group") == "use"]
    keeps = [p for p in potential if p.get("group") == "keeps"]
    parts = []
    if uses:
        names = ", ".join(f"{p['capability']} ({p['count']})" for p in uses)
        parts.append(f"Protein families with known uses are annotated: {names}.")
    else:
        parts.append("Little to report: no annotated protein family with an industrial or "
                     "research use turned up in the families checked.")
    if keeps:
        names = ", ".join(p["capability"] for p in keeps)
        small = unknown and unknown.get("total", 0) and unknown["total"] < 1500
        if small:
            parts.append(f"With a small proteome, its genes for {names} may be what a host "
                         f"or partner keeps it for, though nothing here shows that it does.")
        else:
            parts.append(f"It holds genes for {names}, but these are common in free-living "
                         f"cells, so they say little about what a partner might want.")
    odd = [p["capability"] for p in potential
           if p.get("relatives_sampled", 0) >= 3 and p.get("relatives_with") == 0]
    if odd:
        group = potential[0].get("relatives_group", "its group")
        parts.append(f"Not seen in any of the relatives sampled from {group}: "
                     f"{', '.join(odd)}. Worth a closer look, but the "
                     f"relatives may simply be less well annotated.")
    parts.append(CAVEAT)
    if unknown and unknown.get("total"):
        pct = round(100 * unknown["share"])
        parts.append(f"{unknown['uncharacterised']} of {unknown['total']} proteins "
                     f"(about {pct} per cent) have no known function, and "
                     f"{unknown['no_domain_hit']} match no InterPro family at all. That is "
                     f"where unexplored value could sit, but it is also what poor annotation "
                     f"of an uncultured genome looks like.")
    return " ".join(parts)


if __name__ == "__main__":
    import sys, json
    for upid in sys.argv[1:] or ["UP000020218"]:
        pot, unk = potential(upid), unknown_fraction(upid)
        print(json.dumps({"upid": upid, "potential": pot, "unknown": unk}, indent=1))
        print(reading(pot, unk))

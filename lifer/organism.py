"""Evidence about an organism nobody has grown.

The question is not what a molecule does but what a cell needs. The agent
looks for the things the genome cannot make, the things it is equipped to
take in, how much of a genome is left, and who it lives on.
"""
import urllib.parse
from .sources import _get

UNIPROT = "https://rest.uniprot.org"

# One marker enzyme per pathway. Absence of the marker is weak evidence on its
# own; absence of every marker in a pathway is the evidence that counts.
PATHWAYS = {
    "tryptophan":  ["4.2.1.20", "4.1.3.27"],
    "histidine":   ["4.2.1.19", "1.1.1.23"],
    "methionine":  ["2.1.1.14", "2.1.1.13"],
    "lysine":      ["4.1.1.20", "2.3.1.117"],
    "leucine":     ["4.2.1.33", "1.1.1.85"],
    "purines":     ["2.4.2.14", "6.3.4.13"],
    "pyrimidines": ["2.1.3.2", "1.3.5.2"],
    "thiamine":    ["4.1.99.17", "2.5.1.3"],
    "biotin":      ["2.8.1.6", "6.3.3.3"],
    "riboflavin":  ["3.5.4.25", "2.5.1.78"],
    "folate":      ["2.5.1.15", "6.3.2.12"],
    "cobalamin":   ["2.1.1.151", "6.3.5.10"],
    "NAD":         ["2.5.1.72", "6.3.1.5"],
    "fatty acids": ["2.3.1.179", "6.4.1.2"],
    "haem":        ["4.2.1.24", "4.99.1.1"],
}


def _count(query):
    url = (f"{UNIPROT}/uniprotkb/search?query={urllib.parse.quote(query)}"
           f"&size=1&fields=accession")
    data = _get(url)
    return len(data.get("results", []))


def proteome(upid):
    data = _get(f"{UNIPROT}/proteomes/{upid}.json")
    tax = data.get("taxonomy", {})
    # The lineage is top level in the proteome record, not inside taxonomy.
    lineage = [t.get("scientificName", "") for t in data.get("taxonLineage", [])]
    return {
        "id": upid,
        "organism": tax.get("scientificName", ""),
        "taxon_id": tax.get("taxonId"),
        "lineage": lineage,
        "proteins": data.get("proteinCount"),
        "level": data.get("proteomeType"),
        "components": [c.get("name") for c in data.get("components", [])][:8],
    }


def missing_pathways_subset(upid, names):
    """Check only these pathways, so a day's work stays small."""
    out = []
    for pathway in names:
        enzymes = PATHWAYS[pathway]
        found = [ec for ec in enzymes if _count(f"(proteome:{upid}) AND (ec:{ec})")]
        out.append({"pathway": pathway, "markers": enzymes, "markers_found": found,
                    "verdict": "present" if found else "no evidence of"})
    return out


def missing_pathways(upid):
    """Which pathways show no sign of their marker enzymes."""
    out = []
    for pathway, enzymes in PATHWAYS.items():
        found = []
        for ec in enzymes:
            if _count(f"(proteome:{upid}) AND (ec:{ec})"):
                found.append(ec)
        out.append({
            "pathway": pathway,
            "markers": enzymes,
            "markers_found": found,
            "verdict": "present" if found else "no evidence of",
        })
    return out


def transporters(upid, limit=30):
    """What the cell is equipped to take in from outside."""
    url = (f"{UNIPROT}/uniprotkb/search?"
           f"query={urllib.parse.quote(f'(proteome:{upid}) AND (keyword:KW-0813)')}"
           f"&size={limit}&fields=accession,protein_name")
    data = _get(url)
    names = []
    for rec in data.get("results", []):
        desc = rec.get("proteinDescription", {})
        named = desc.get("recommendedName") or (desc.get("submissionNames") or [{}])[0]
        value = (named.get("fullName") or {}).get("value", "")
        if value:
            names.append(value)
    return names


def relatives(lineage, exclude_upid, limit=6):
    """Proteome sizes of near relatives, so reduction can be measured."""
    if len(lineage) < 2:
        return []
    group = lineage[-1] if isinstance(lineage[-1], str) else lineage[-1].get("scientificName", "")
    for level in reversed(lineage[:-1]):
        name = level if isinstance(level, str) else level.get("scientificName", "")
        if name and name not in ("Bacteria", "Archaea", "cellular organisms"):
            group = name
            break
    url = (f"{UNIPROT}/proteomes/search?query={urllib.parse.quote(group)}"
           f"&size={limit + 2}&format=json")
    out = []
    for rec in _get(url).get("results", []):
        if rec["id"] == exclude_upid:
            continue
        out.append({"id": rec["id"], "organism": rec["taxonomy"]["scientificName"],
                    "proteins": rec.get("proteinCount")})
    return out[:limit]


def _subject(organism, lineage=None):
    """Search the species, its genus and its group.

    Species names of uncultured organisms are often too new to appear in
    print, while the genus has a literature.
    """
    names = [organism]
    parts = organism.split()
    genus = " ".join(parts[:2]) if parts[0] == "Candidatus" else parts[0]
    if genus and genus != organism:
        names.append(genus)
    for level in reversed(lineage or []):
        name = level if isinstance(level, str) else level.get("scientificName", "")
        if name and name not in ("Bacteria", "Archaea", "cellular organisms") \
                and name not in names:
            names.append(name)
            break
    return "(" + " OR ".join(f'"{n}"' for n in names) + ")"


def host_clues(organism, lineage=None, limit=15):
    """What the literature says about where it lives and who feeds it."""
    terms = ["host", "symbiont", "endosymbiont", "obligate", "culture", "cultivation",
             "medium", "enrichment", "co-culture", "isolate", "axenic"]
    query = f'{_subject(organism, lineage)} AND ({" OR ".join(terms)})'
    url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
           f"query={urllib.parse.quote(query)}&format=json&pageSize={limit}&resultType=core")
    out = []
    for rec in _get(url).get("resultList", {}).get("result", []):
        out.append({"id": rec.get("id"), "title": rec.get("title"),
                    "year": rec.get("pubYear"),
                    "abstract": (rec.get("abstractText") or "")[:2500]})
    return out


def medium(missing):
    """The shopping list a dish would have to supply."""
    return [row["pathway"] for row in missing if row["verdict"] != "present"]


def judge(facts, missing, kin, papers):
    gaps = medium(missing)
    sizes = [k["proteins"] for k in kin if k.get("proteins")]
    median = sorted(sizes)[len(sizes) // 2] if sizes else None
    reduced = (facts["proteins"] and median and facts["proteins"] < 0.6 * median)
    confidence = min(0.7, 0.1 + 0.04 * len(gaps) + (0.15 if reduced else 0) +
                     (0.1 if papers else 0))
    if not gaps:
        claim = ("Nothing essential looks missing, so this organism is probably not waiting "
                 "to be fed. Whatever stops it growing is a condition, not a nutrient.")
    else:
        plural = "them all" if len(gaps) > 1 else "it"
        claim = (f"No evidence that it can make: {', '.join(gaps)}. A medium would have to "
                 f"supply {plural}.")
        if reduced:
            claim += (f" Its {facts['proteins']} proteins against a median of {median} in its "
                      f"relatives fits a genome that has shed what a host or partner provides.")
    return claim, round(confidence, 2), (
        "Finding any marker enzyme for a pathway listed above, or an annotation update that "
        "fills these gaps, would overturn the list. Thin annotation, not true absence, is the "
        "standing risk, and every gap here means no evidence found rather than proof of lack.")


def offers(missing, facts):
    """What the cell still makes, which is what a host or partner might be keeping it for."""
    kept = [row["pathway"] for row in missing if row["verdict"] == "present"]
    return {
        "keeps": kept,
        "reading": ("A reduced genome that holds on to something is usually holding it for a "
                    "reason. These are what a partner would be buying."
                    if kept and facts.get("proteins", 0) < 1500 else
                    "Not reduced enough yet for what it keeps to mean much."),
    }


CONSORTIUM_TERMS = ["co-culture", "coculture", "consortium", "syntrophic", "cross-feeding",
                    "helper strain", "tripartite", "partner", "enrichment culture"]


def consortium_hints(organism, lineage, limit=15):
    """Evidence that it may need company rather than a richer dish."""
    group = ""
    for level in reversed(lineage or []):
        name = level if isinstance(level, str) else level.get("scientificName", "")
        if name and name not in ("Bacteria", "Archaea", "cellular organisms"):
            group = name
            break
    query = f'{_subject(organism, lineage)} AND ({" OR ".join(CONSORTIUM_TERMS)})'
    url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
           f"query={urllib.parse.quote(query)}&format=json&pageSize={limit}&resultType=core")
    out = []
    for rec in _get(url).get("resultList", {}).get("result", []):
        text = (rec.get("abstractText") or "")
        hit = [t for t in CONSORTIUM_TERMS if t in text.lower()]
        out.append({"id": rec.get("id"), "title": rec.get("title"),
                    "year": rec.get("pubYear"), "terms": hit})
    return out


STANDING_QUESTIONS = [
    ("What would a dish have to supply?",
     "Every pathway with no marker enzyme is something the medium must provide."),
    ("What is it being kept for?",
     "A shrinking genome keeps what a partner wants. What it still makes is the answer."),
    ("Does it need company rather than a richer dish?",
     "Some organisms will not grow alone at any nutrient concentration. Co-culture and "
     "cross-feeding reports are the evidence to watch."),
    ("Is the partnership obligate?",
     "A genome missing too much to live alone answers this on its own."),
    ("Could another microbe do the same job?",
     "If close relatives of the host carry a different symbiont with the same intact "
     "pathways, the role matters more than the occupant."),
]

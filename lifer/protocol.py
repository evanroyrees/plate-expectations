"""Turn the evidence into a plan somebody could follow.

Where to go, what to bring back, what to put it in, who to grow it with,
and how to tell whether it worked. Every line carries what it rests on.
"""
import collections, urllib.parse
from . import organism
from .sources import _get

UNIPROT = "https://rest.uniprot.org"

# Marker enzymes that say how the cell handles oxygen.
OXYGEN = {
    "catalase": "1.11.1.6",
    "superoxide dismutase": "1.15.1.1",
    "cytochrome c oxidase": "1.9.3.1",
    "cytochrome bd oxidase": "1.10.3.14",
    "pyruvate ferredoxin oxidoreductase": "1.2.7.1",
}
AEROBIC = {"catalase", "superoxide dismutase", "cytochrome c oxidase", "cytochrome bd oxidase"}
ANAEROBIC = {"pyruvate ferredoxin oxidoreductase"}

VITAMINS = {"thiamine", "biotin", "riboflavin", "folate", "cobalamin", "NAD"}


def _has(upid, ec):
    url = (f"{UNIPROT}/uniprotkb/search?"
           f"query={urllib.parse.quote(f'(proteome:{upid}) AND (ec:{ec})')}&size=1&fields=accession")
    return bool(_get(url).get("results"))


def oxygen_tolerance(upid):
    """What the genome suggests about air, with the markers that say so."""
    found = [name for name, ec in OXYGEN.items() if _has(upid, ec)]
    aerobic = [f for f in found if f in AEROBIC]
    anaerobic = [f for f in found if f in ANAEROBIC]
    if aerobic and not anaerobic:
        verdict = "handle in air, but try a low-oxygen set as well"
    elif anaerobic and not aerobic:
        verdict = "anaerobic. Collect and transfer without air"
    elif aerobic and anaerobic:
        verdict = "equipped for both, so run an aerobic and an anaerobic set in parallel"
    else:
        verdict = "no oxygen markers found either way, so run both and let the organism choose"
    return {"markers_found": found, "advice": verdict,
            "evidence": "presence of marker enzymes in the genome's annotation"}


def sites(sightings, top=5):
    """The places worth going, best first."""
    scored = []
    for record in sightings:
        if not record.get("location") and not record.get("country"):
            continue
        score = 0
        if record.get("scope") == "species":
            score += 3
        if record.get("location"):
            score += 2
        if record.get("collection_date"):
            score += 1
        if record.get("depth"):
            score += 1
        scored.append((score, record))
    scored.sort(key=lambda pair: -pair[0])
    out = []
    for score, record in scored[:top]:
        out.append({
            "where": record.get("location") or record.get("country"),
            "country": record.get("country"),
            "matrix": record.get("environment") or record.get("biome") or "not recorded",
            "depth_m": record.get("depth"),
            "when_found": record.get("collection_date"),
            "named_as": record.get("name_on_record"),
            "certainty": "this species" if record.get("scope") == "species" else "its genus only",
            "accession": record.get("accession"),
            "lat": record.get("lat"),
            "lon": record.get("lon"),
            "scope": record.get("scope"),
        })
    return out


def season(sightings):
    """The months it has been caught in, when there are enough to say."""
    months = collections.Counter()
    for record in sightings:
        date = record.get("collection_date") or ""
        if len(date) >= 7 and date[4] == "-":
            months[date[5:7]] += 1
    dated = sum(months.values())
    if dated < 8:
        return {"months": dict(months), "dated": dated,
                "advice": "too few dated samples to pick a season"}
    best = months.most_common(3)
    share = sum(count for _, count in best) / dated
    if share < 0.5:
        return {"months": dict(months), "dated": dated,
                "advice": "found all year round, so timing is probably not the obstacle"}
    names = {"01": "January", "02": "February", "03": "March", "04": "April", "05": "May",
             "06": "June", "07": "July", "08": "August", "09": "September", "10": "October",
             "11": "November", "12": "December"}
    return {"months": dict(months), "dated": dated,
            "advice": "most often caught in " + ", ".join(names[m] for m, _ in best)}


def collection(facts, top_sites):
    """What to bring back, and how."""
    small = (facts.get("proteins") or 0) < 1200
    matrix = (top_sites[0]["matrix"] if top_sites else "unknown").lower()
    steps = []
    if "water" in matrix or "marine" in matrix or "ocean" in matrix or "sea" in matrix:
        steps.append("Filter a large volume, tens of litres, since cells will be sparse.")
        steps.append("Prefilter at 3 micrometres to drop particles and larger cells, then "
                     "collect on 0.2 micrometre membranes.")
    elif "sludge" in matrix or "bioreactor" in matrix or "wastewater" in matrix:
        steps.append("Take mixed liquor straight from the aeration basin, a litre is plenty, "
                     "and keep it at the plant's own temperature on the way back.")
        steps.append("Settle and wash the floc gently, because these cells live inside it.")
    elif "sediment" in matrix or "soil" in matrix:
        steps.append("Take cores rather than scoops, and keep the depth layers apart.")
    elif "gut" in matrix or "host" in matrix:
        steps.append("Dissect the host organ on site and keep the contents at its body "
                     "temperature, not on ice.")
    else:
        steps.append("Collect the matrix the records name, and record everything the sample "
                     "sheets left blank, because those blanks are why this is hard.")
    if small:
        steps.append(f"The genome is small, about {facts.get('proteins')} proteins, so the cells "
                     "are probably tiny. Keep what passes a 0.2 micrometre filter as well as "
                     "what it catches, because a small cell can slip through.")
    steps.append("Split every sample three ways: one fixed for counting and probing, one "
                 "frozen for sequencing, one kept alive and cool for the enrichment.")
    return steps


def medium(gaps, facts, top_sites, air):
    """The dish."""
    lines = []
    if gaps:
        lines.append("Supply, because the genome shows no sign of making them: "
                     + ", ".join(gaps) + ".")
    else:
        lines.append("Nothing essential looks missing from the genome, so a plain medium may "
                     "be enough and the obstacle is a condition rather than a nutrient.")
    matrix = (top_sites[0]["matrix"] if top_sites else "").lower()
    if any(word in matrix for word in ("ocean", "marine", "sea", "saline")):
        lines.append("Make it up in filtered, aged water from the collection site rather than "
                     "in a laboratory salt mix, so the trace chemistry comes with it.")
    if top_sites and top_sites[0].get("depth_m"):
        lines.append(f"It was found around {top_sites[0]['depth_m']} metres down, so keep it cold "
                     "and dark, and consider pressure if you have the kit.")
    lines.append("Oxygen: " + air["advice"] + ".")
    lines.append("Start dilute. Most of these organisms are poisoned by a rich broth, so run a "
                 "dilution series down to a few cells per well and give it months, not days.")
    return lines


def partners(gaps, company):
    """When it may need company rather than a richer dish."""
    vitamin_gaps = [g for g in gaps if g in VITAMINS]
    out = []
    if vitamin_gaps:
        out.append(f"It shows no way to make {', '.join(vitamin_gaps)}. Those are classically "
                   "traded between cells, so a helper strain that makes them may work better "
                   "than adding them pure.")
    if company:
        out.append(f"{len(company)} paper(s) on this group mention co-culture, cross-feeding or "
                   "syntrophy. Read those before building a medium from scratch.")
    if not out:
        out.append("Nothing yet suggests it needs a partner.")
    return out


def detection(facts):
    """How to tell whether you have it."""
    return [
        "Probe for its own 16S or 18S sequence from the published genome, by FISH on the "
        "enrichment and by amplicon sequencing of each passage.",
        "Track the share of reads it holds from one passage to the next. A medium that is "
        "working shows it rising even before anything is visible.",
        f"Watch for the proteins that only it carries, which is where its "
        f"{facts.get('proteins', 0)} protein genome differs from its relatives.",
    ]


def points(sightings):
    """Every record that can be put on a map, kept whole."""
    return [{"lat": s["lat"], "lon": s["lon"], "scope": s.get("scope"),
             "location": s.get("location"), "country": s.get("country"),
             "environment": s.get("environment"), "depth": s.get("depth"),
             "collection_date": s.get("collection_date"),
             "accession": s.get("accession")}
            for s in sightings
            if isinstance(s.get("lat"), float) and isinstance(s.get("lon"), float)]


def build(upid, facts, gaps, sightings, company):
    """The whole plan."""
    found = sites(sightings)
    air = oxygen_tolerance(upid)
    return {
        "organism": facts["organism"],
        "where_to_go": found,
        "when": season(sightings),
        "what_to_bring_back": collection(facts, found),
        "the_dish": medium(gaps, facts, found, air),
        "who_to_grow_it_with": partners(gaps, company),
        "how_you_will_know": detection(facts),
        "oxygen": air,
        "points": points(sightings),
    }

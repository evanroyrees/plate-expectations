"""Where an uncultured organism has been seen.

Sequences of an organism sit in public archives with the sample they came
from. The sample record says where it was taken, from what, and when. That is
the nearest thing to a field note for something nobody has grown. Sightings are
where DNA was found, not where the cells thrive, and the agent should say so.
"""
import collections
import re
import urllib.parse
from .sources import _get

ENA = "https://www.ebi.ac.uk/ena/portal/api"
UNIPROT = "https://rest.uniprot.org"

FIELDS = ("accession,scientific_name,country,location,lat,lon,environment_biome,"
          "environment_feature,environment_material,isolation_source,collection_date,"
          "host,host_tax_id,host_scientific_name,depth,temperature")

# Archives fill empty fields with these. They mean "no answer", not a place.
EMPTY = ("", "missing", "not provided", "not applicable", "not collected", "unknown",
         "na", "n/a", "none", "restricted access", "not available")

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Fewer than this at species level and the agent also looks at the genus.
THIN = 5


def _clean(value):
    """Turn the archive's placeholders into None."""
    if value is None:
        return None
    text = str(value).strip()
    low = text.lower()
    if low in EMPTY or low.startswith("missing"):
        return None
    return text


def resolve(upid):
    """Name, taxon id, genus and source samples of a UniProt proteome."""
    data = _get(f"{UNIPROT}/proteomes/{upid}.json")
    tax = data.get("taxonomy", {})
    samples = []
    for comp in data.get("components", []):
        for ref in comp.get("proteomeCrossReferences", []):
            if ref.get("database") == "Biosample" and ref.get("id") not in samples:
                samples.append(ref["id"])
    out = {"organism": tax.get("scientificName"), "taxon_id": tax.get("taxonId"),
           "genus_id": None, "genus": None, "biosamples": samples}
    try:
        node = _get(f"{UNIPROT}/taxonomy/{out['taxon_id']}.json")
        for level in node.get("lineage", []):
            if level.get("rank") == "genus":
                out["genus_id"], out["genus"] = level.get("taxonId"), level.get("scientificName")
    except Exception:                      # noqa: BLE001 - genus is a bonus, not a need
        pass
    return out


def _search(query, limit):
    url = (f"{ENA}/search?result=sample&query={urllib.parse.quote(query)}"
           f"&fields={FIELDS}&format=json&limit={int(limit)}")
    return _get(url) or []


def _float(value):
    """A coordinate, or None. The archive writes them as strings, sometimes blank."""
    try:
        out = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return out if -180.0 <= out <= 180.0 else None


def _record(row, scope):
    where = [_clean(row.get("country")), _clean(row.get("location"))]
    if not where[1] and _clean(row.get("lat")) and _clean(row.get("lon")):
        where[1] = f"{row['lat']}, {row['lon']}"
    env = None
    for key in ("isolation_source", "environment_material", "environment_feature",
                "environment_biome"):
        env = _clean(row.get(key))
        if env:
            break
    return {
        "country": where[0],
        "location": where[1],
        "lat": _float(row.get("lat")),
        "lon": _float(row.get("lon")),
        "environment": env,
        "biome": _clean(row.get("environment_biome")),
        "collection_date": _clean(row.get("collection_date")),
        "accession": row.get("accession"),
        "source": "ENA sample",
        "scope": scope,
        "name_on_record": row.get("scientific_name"),
        "host": _clean(row.get("host_scientific_name")) or _clean(row.get("host")),
        "depth": _clean(row.get("depth")),
        "temperature": _clean(row.get("temperature")),
    }


def sightings(taxon_id=None, organism=None, limit=200, upid=None, genus_id=None,
              biosamples=None, widen=True):
    """Samples that carry sequences of this organism, as plain records.

    Looks at the species first. If that gives fewer than a handful of samples
    it also looks at the genus, and marks each record with its scope so the
    two are never mixed up. Pass upid to take the taxon and its source sample
    from a UniProt proteome.
    """
    if upid and not taxon_id:
        info = resolve(upid)
        taxon_id = info["taxon_id"]
        organism = organism or info["organism"]
        genus_id = genus_id or info["genus_id"]
        biosamples = biosamples or info["biosamples"]
    rows, seen = [], set()

    def add(found, scope):
        for row in found:
            if row.get("accession") not in seen:
                seen.add(row.get("accession"))
                rows.append(_record(row, scope))

    if taxon_id:
        add(_search(f"tax_tree({taxon_id})", limit), "species")
    for acc in biosamples or []:
        if acc not in seen:
            add(_search(f"accession={acc}", 1), "source of the genome")
    if widen and genus_id and len([r for r in rows if r["scope"] == "species"]) < THIN:
        add(_search(f"tax_tree({genus_id})", limit), "genus")
    if not rows and organism and not taxon_id:
        add(_search(f'tax_name("{organism}")', limit), "species")
    return rows[:limit]


def _month(date):
    """Month number from dates like 2011-09-07, 2011-09 or 2011-09-07/2011-09-10."""
    match = re.match(r"^\s*(\d{4})-(\d{2})", date or "")
    if match and 1 <= int(match.group(2)) <= 12:
        return int(match.group(2))
    return None


def _year(date):
    match = re.match(r"^\s*(\d{4})", date or "")
    return int(match.group(1)) if match else None


def _top(counter, n=3):
    return ", ".join(f"{k} ({v})" for k, v in counter.most_common(n))


def summarise(found):
    """Counts by country, environment and month, with a plain reading."""
    countries, envs, months = collections.Counter(), collections.Counter(), collections.Counter()
    hosts, years, scopes = collections.Counter(), [], collections.Counter()
    undated = 0
    for rec in found:
        scopes[rec.get("scope") or "unknown"] += 1
        if rec.get("country"):
            countries[rec["country"].split(":")[0].strip()] += 1
        if rec.get("environment"):
            envs[rec["environment"].lower()] += 1
        if rec.get("host"):
            hosts[rec["host"]] += 1
        month = _month(rec.get("collection_date"))
        year = _year(rec.get("collection_date"))
        if year:
            years.append(year)
        if month:
            months[MONTHS[month - 1]] += 1
        else:
            undated += 1
    out = {
        "samples": len(found),
        "scopes": dict(scopes),
        "by_country": dict(countries.most_common()),
        "by_environment": dict(envs.most_common()),
        "by_month": {m: months[m] for m in MONTHS if months[m]},
        "hosts": dict(hosts.most_common()),
        "years": [min(years), max(years)] if years else None,
        "without_month": undated,
    }
    out["reading"] = _reading(out, countries, envs, months, hosts)
    return out


def _reading(out, countries, envs, months, hosts):
    n = out["samples"]
    if not n:
        return "No sample records were found for this organism, so nothing can be said about where it lives."
    parts = [f"{n} sample record{'s' if n != 1 else ''}"]
    if out["scopes"].get("genus"):
        parts[0] += (f", of which {out['scopes']['genus']} are for the genus rather than "
                     "the species")
    if countries:
        parts.append("from " + _top(countries))
    else:
        parts.append("with no country recorded")
    if envs:
        top = envs.most_common(1)[0][1]
        parts.append(("mostly in " if top > 0.5 * sum(envs.values()) else "including ")
                     + _top(envs, 2))
    else:
        parts.append("with no environment recorded")
    if hosts:
        parts.append("with a host noted: " + _top(hosts, 2))
    else:
        parts.append("with no host noted, which is not the same as having none")
    if out["years"]:
        span = (str(out["years"][0]) if out["years"][0] == out["years"][1]
                else f"{out['years'][0]} to {out['years'][1]}")
        parts.append(f"collected {span}")
    dated = sum(months.values())
    if dated < 6:
        season = (f"Only {dated} sample{'s' if dated != 1 else ''} carry a month, too few to "
                  "say anything about season.")
    else:
        top = months.most_common(1)[0]
        if top[1] >= 0.5 * dated:
            season = (f"{top[1]} of {dated} dated samples fall in {top[0]}, but sampling "
                      "effort is not even, so this may reflect when people looked.")
        else:
            season = f"The {dated} dated samples are spread across the year with no clear season."
    return ", ".join(parts) + ". " + season + " These are places the DNA was found, not proof of where it grows."


def find(upid):
    """Resolve a proteome and return its sightings with a summary."""
    info = resolve(upid)
    found = sightings(upid=upid)
    return {"organism": info["organism"], "taxon_id": info["taxon_id"],
            "genus": info["genus"], "sightings": found, "summary": summarise(found)}

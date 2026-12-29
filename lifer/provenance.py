"""Who has worked on an organism, and since when.

Everything here comes from Europe PMC. It reads titles and abstracts for every
record but full text only for open ones, so these are counts of what it can
see, not of everything ever written.
"""
import datetime
import html
import re
import urllib.parse
from .organism import _subject
from .sources import _get, _strip_tags

SEARCH = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

RECENT_YEARS = 5      # what counts as working on it now
THIN = 5              # fewer papers than this about a name is a thin record
CROWD = 40            # author lists longer than this say little about a lab
TOO_BROAD = ("Bacteria", "Archaea", "cellular organisms")

# Lists of names are bookkeeping. Their compilers are not working on the organism.
NAME_LIST = re.compile(r"^(candidatus lists?\b|lists? of |validation list|notification list)", re.I)
NAMING = re.compile(r"\b(gen|sp)\.\s*nov\b|\bwe (here )?propose\b|\bpropose the name", re.I)


def _query(query, size=25, sort=None, kind="core", cursor=None):
    url = (f"{SEARCH}?query={urllib.parse.quote(query)}&format=json"
           f"&pageSize={size}&resultType={kind}")
    if sort:
        url += f"&sort={urllib.parse.quote(sort)}"
    if cursor:
        url += f"&cursorMark={urllib.parse.quote(cursor)}"
    return _get(url)


def _all(query, limit, sort=None, kind="core"):
    """Page through a search up to the limit. Returns the records and the true total."""
    out, total, cursor = [], 0, None
    while len(out) < limit:
        data = _query(query, min(200 if kind == "core" else 1000, limit - len(out)),
                      sort, kind, cursor)
        page = data.get("resultList", {}).get("result", [])
        total = data.get("hitCount", 0)
        out.extend(page)
        following = data.get("nextCursorMark")
        if not page or not following or following == cursor or len(out) >= total:
            break
        cursor = following
    return out, total


def _names(organism):
    """The name without Candidatus, which papers shorten or drop, and its genus."""
    bare = re.sub(r"^\s*(Candidatus|Ca\.)\s+", "", organism).strip()
    parts = bare.split()
    if len(parts) < 2:
        return bare, None, bare
    if parts[1].lower() in ("bacterium", "archaeon"):
        return bare, None, None          # a placeholder name, with no genus to speak of
    return bare, bare, parts[0]


def _group(lineage, taken):
    """The narrowest higher group that is not the organism's own name."""
    if isinstance(lineage, str):
        lineage = [lineage]
    for level in reversed(lineage or []):
        name = level if isinstance(level, str) else level.get("scientificName", "")
        name = re.sub(r"^(Candidatus|Ca\.)\s+", "", name or "")
        if name and name not in TOO_BROAD and name not in taken:
            return name
    return None


def _in_title_abstract(phrase):
    return f'(TITLE:"{phrase}" OR ABSTRACT:"{phrase}")'


def _clean(text):
    return " ".join(_strip_tags(html.unescape(text or "")).split())


def _year(rec):
    """The year it first appeared. Issue years can run ahead of the calendar."""
    for value in (str(rec.get("firstPublicationDate") or "")[:4], str(rec.get("pubYear", ""))):
        if value.isdigit():
            return int(value)
    return None


def _paper(rec):
    journal = (rec.get("journalInfo") or {}).get("journal", {}).get("title")
    if not journal and rec.get("source") == "PPR":
        journal = (rec.get("bookOrReportDetails") or {}).get("publisher")
    return {
        "id": rec.get("id"),
        "doi": rec.get("doi"),
        "title": _clean(rec.get("title")),
        "authors": rec.get("authorString") or "",
        "journal": journal,
        "year": _year(rec),
        "date": rec.get("firstPublicationDate") or "",
        "citations": rec.get("citedByCount"),
        "preprint": rec.get("source") == "PPR",
    }


def _tidy(records):
    """Drop name lists, and preprints whose published version is also here.

    The link between the two is often missing, so the same surnames in the same
    order under a title starting the same way counts as the same work.
    """
    def work(rec):
        names = tuple(a.get("lastName") for a in (rec.get("authorList") or {}).get("author", []))
        return names, _clean(rec.get("title")).lower().split()[:1]

    ids = {r.get("id") for r in records}
    published = [work(r) for r in records if r.get("source") != "PPR"]
    out = []
    for rec in records:
        if NAME_LIST.match(_clean(rec.get("title"))):
            continue
        links = (rec.get("commentCorrectionList") or {}).get("commentCorrection", [])
        if any(x.get("type") == "Preprint of" and x.get("id") in ids for x in links):
            continue
        if rec.get("source") == "PPR" and work(rec)[0] and work(rec) in published:
            continue
        out.append(rec)
    return out


def _first(phrase):
    """The earliest record Europe PMC can find that uses a name."""
    data = _query(f'"{phrase}"', 10, "FIRST_PDATE_D asc")
    records = data.get("resultList", {}).get("result", [])
    if not records:
        return None
    rec = records[0]
    paper = _paper(rec)
    text = _clean(f"{rec.get('title', '')} {rec.get('abstractText', '')}")
    paper["name_searched"] = phrase
    paper["name_in_title_or_abstract"] = phrase.lower() in text.lower()
    # True only when the abstract itself shows a naming; otherwise unknown.
    paper["proposes_the_name"] = (True if paper["name_in_title_or_abstract"]
                                  and NAMING.search(text) else None)
    return paper


def _affiliation(text):
    """Tidy an affiliation without adding anything to it."""
    text = _clean(text)
    text = re.sub(r"(Electronic address:\s*)?\S+@\S+", "", text)
    text = re.sub(r"(\s*,)+\s*,", ",", text)
    text = text.strip(" ,;.")
    return text if len(text) > 3 else ""


def _authors(rec):
    out = []
    for person in (rec.get("authorList") or {}).get("author", []):
        last = person.get("lastName")
        if not last:
            continue                     # collective names are not people
        given = person.get("firstName") or person.get("initials") or ""
        ident = person.get("authorId") or {}
        places = (person.get("authorAffiliationDetailsList") or {}).get("authorAffiliation", [])
        places = [_affiliation(p.get("affiliation")) for p in places]
        out.append({
            "name": f"{given} {last}".strip(),
            "plain": (last.lower(), (given.split() or [""])[0].lower()),
            "orcid": ident.get("value") if ident.get("type") == "ORCID" else None,
            "affiliations": [p for p in places if p],
        })
    return out


def _groups(records, since, limit=5):
    """Authors who recur, gathered with the colleagues they mostly publish with.

    This is co-authorship, not a staff list. A cluster may be one lab, a
    collaboration between several, or part of a larger one.
    """
    recent = [r for r in records if (_paper(r)["year"] or 0) >= since]
    people = [(r, _authors(r)) for r in recent]
    people = [(r, a) for r, a in people if len(a) <= CROWD]

    orcids = {}
    for _, authors in people:
        for a in authors:
            if a["orcid"]:
                orcids.setdefault(a["plain"], set()).add(a["orcid"])

    seen = {}
    for rec, authors in people:
        for a in authors:
            known = orcids.get(a["plain"], set())
            key = a["orcid"] or (next(iter(known)) if len(known) == 1 else a["plain"])
            entry = seen.setdefault(key, {"name": a["name"], "papers": {}})
            if len(a["name"]) > len(entry["name"]):
                entry["name"] = a["name"]
            entry["papers"][rec.get("id")] = (_paper(rec), a["affiliations"])

    regulars = sorted((e for e in seen.values() if len(e["papers"]) >= 2),
                      key=lambda e: (len(e["papers"]),
                                     max(p["date"] for p, _ in e["papers"].values())),
                      reverse=True)
    taken, groups = set(), []
    for seed in regulars:
        if seed["name"] in taken:
            continue
        core = set(seed["papers"])
        members = [e for e in regulars if e["name"] not in taken
                   and len(core & set(e["papers"])) >= 2
                   and len(core & set(e["papers"])) * 2 > len(e["papers"])]
        if seed not in members:
            members.insert(0, seed)
        taken.update(m["name"] for m in members)
        # A second cluster resting on the same papers adds nothing.
        if any(len(core & g["_ids"]) * 2 > len(core) for g in groups):
            continue
        papers = sorted((p for p, _ in seed["papers"].values()),
                        key=lambda p: p["date"], reverse=True)
        places = []
        rows = [row for m in members for row in m["papers"].values()]
        for _, affs in sorted(rows, key=lambda row: row[0]["date"], reverse=True):
            places.extend(a for a in affs if a not in places)
        groups.append({
            "_ids": core,
            "authors": [m["name"] for m in members[:8]],
            "affiliations": places[:4],
            "papers": [{k: p[k] for k in ("id", "doi", "title", "year", "date")}
                       for p in papers[:4]],
            "paper_count": len(papers),
            "latest": papers[0]["date"],
        })
    chosen = sorted(groups, key=lambda g: g["paper_count"], reverse=True)[:limit]
    for g in chosen:
        del g["_ids"]
    return sorted(chosen, key=lambda g: (g["latest"], g["paper_count"]), reverse=True)


def _key_papers(about, mentions, name, this_year, limit=5):
    """Most cited first, with room kept for new work that has had no time to be.

    Papers with the name in the title come before those that only raise it in
    the abstract, where a much cited methods paper may use it as an example.
    """
    name = name.lower()
    def rank(p):
        return (p["citations"] or 0, p["date"])

    pool = [dict(_paper(r), about=True) for r in about]
    cited = sorted((p for p in pool if p["citations"]),
                   key=lambda p: (name in p["title"].lower(), *rank(p)), reverse=True)
    fresh = sorted((p for p in pool if (p["year"] or 0) >= this_year - 1),
                   key=lambda p: p["date"], reverse=True)
    picked = [dict(p, why="most cited") for p in cited[:limit - 2]]
    for p in fresh + sorted(pool, key=lambda p: p["date"], reverse=True):
        if len(picked) < limit and p["id"] not in {q["id"] for q in picked}:
            picked.append(dict(p, why="recent"))
    if len(pool) < 3:
        others = sorted((dict(_paper(r), about=False) for r in mentions), key=rank, reverse=True)
        for p in others:
            if len(picked) < limit and p["id"] not in {q["id"] for q in picked}:
                picked.append(dict(p, why="only mentions the name, not in title or abstract"))
    return picked


def _per_year(records):
    years = [y for y in map(_year, records) if y]
    if not years:
        return {}
    return {y: years.count(y) for y in range(min(years), max(max(years), _today().year) + 1)}


def _today():
    return datetime.date.today()


def history(organism, lineage=None, limit=1000):
    """Who has written about this organism, when, and what to read.

    lineage is the higher groups, broadest first as UniProt gives them, or a
    single group name. limit caps the records read in full.
    """
    bare, species, genus = _names(organism)
    group = _group(lineage, {bare, genus})

    # The narrowest name with enough written about it carries the lists.
    scopes = []
    if species:
        scopes.append(("species", species, f'"{species}"'))
    if genus:
        scopes.append(("genus", genus, _subject(bare)))
    if not scopes:
        scopes.append(("placeholder name", bare, f'"{bare}"'))
    if group:
        scopes.append(("group", group, f'"{group}"'))

    counts = []
    for level, name, query in scopes:
        counts.append({
            "level": level, "name": name,
            "mentioned": _query(query, 1, kind="lite").get("hitCount", 0),
            "about": _query(_in_title_abstract(name), 1, kind="lite").get("hitCount", 0),
        })

    own = [i for i, c in enumerate(counts) if c["level"] != "group"]
    basis = own[-1]                      # genus, or the only name there is
    if counts[basis]["about"] < THIN and group:
        basis = len(counts) - 1
    level, name, query = scopes[basis]

    mentions, mention_total = _all(query, max(limit, 3000), kind="lite")
    about, about_total = _all(_in_title_abstract(name), limit, "FIRST_PDATE_D desc")
    if about_total > len(about):         # do not lose the old, heavily cited ones
        older = _query(_in_title_abstract(name), 25, "CITED desc")["resultList"]["result"]
        have = {r.get("id") for r in about}
        about += [r for r in older if r.get("id") not in have]
    about = _tidy(about)

    wider = []
    if len(about) < THIN:
        wider, _ = _all(query, 200, "FIRST_PDATE_D desc")
        wider = _tidy(wider)

    since = _today().year - RECENT_YEARS + 1
    groups = _groups(about, since)
    groups_from = "title or abstract"
    if not groups and wider:
        groups, groups_from = _groups(wider, since), "any mention"

    # A placeholder name belongs to no one organism, so it has no first paper.
    first = None
    for kind, candidate, _ in scopes[:basis + 1]:
        if kind not in ("species", "genus"):
            continue
        first = _first(candidate)
        if first:
            break
    earlier = _first(genus) if genus and first and first["name_searched"] != genus else None
    if first and earlier and earlier["date"] < first["date"]:
        first["genus_first"] = earlier
    if not first and level == "group" and (species or genus):
        first = _first(name)

    caveats = [
        "Europe PMC only. Full text is searched for open records, titles and abstracts for the rest.",
        "The first paper is the earliest indexed use of the name, not a checked nomenclatural record.",
        "Groups are inferred from co-authorship and names, so namesakes may be merged.",
        "Affiliations are as printed on each paper and may be out of date or missing.",
        f"{_today().year} may still be filling in, and a preprint and its paper can both be counted.",
    ]
    if about_total > limit:
        caveats.append(f"Only the newest {limit} of {about_total} papers, plus the most cited, "
                       "were read for groups and key papers.")
    if mention_total > len(mentions):
        caveats.append(f"Yearly counts cover {len(mentions)} of {mention_total} records.")

    return {
        "organism": organism,
        "first_paper": first,
        "papers_per_year": _per_year(mentions),
        "groups": groups,
        "key_papers": _key_papers(about, wider, name, _today().year),
        "basis": {"level": level, "name": name, "mentioned": mention_total,
                  "about": about_total, "groups_from": groups_from,
                  "recent_since": since},
        "counts": counts,
        "caveats": caveats,
    }


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def reading(history):
    """One short paragraph, saying so when there is little to go on."""
    organism, basis, first = history["organism"], history["basis"], history["first_paper"]
    own = [c for c in history["counts"] if c["level"] != "group"]
    exact = own[0]
    out = []
    if exact["level"] == "placeholder name":
        out.append(f"{organism} is a placeholder that many different organisms can share, "
                   "so no history can be told for one of them.")
        if history["basis"]["level"] != "group":
            return out[0]
    if not any(c["mentioned"] for c in own):
        out.append(f"Europe PMC has nothing that names {organism} or its genus.")
    else:
        out.append(f"Europe PMC finds {_plural(exact['mentioned'], 'record')} naming "
                   f"{exact['name']}, {exact['about']} of them in the title or abstract.")
        if exact["about"] < THIN:
            out.append(f"The record for the {exact['level']} itself is thin.")
    if first:
        where = f" in {first['journal']}" if first["journal"] else ""
        title = first["title"].rstrip(".").replace('"', "'")
        out.append(f"The earliest use of {first['name_searched']} it finds is from "
                   f"{first['year']}{where}: \"{title}\".")
        if not first["name_in_title_or_abstract"]:
            out.append("The name is not in that paper's title or abstract, so check it "
                       "before calling it the description.")
        if first.get("genus_first"):
            out.append(f"The genus name appears earlier, in {first['genus_first']['year']}.")

    name, level = basis["name"], basis["level"]
    if not basis["mentioned"]:
        out.append("There is nothing to build a history from.")
        return " ".join(out)
    if level != exact["level"]:
        if level == "group":
            out.append(f"What follows is about the wider group {name}, not this organism alone.")
        else:
            out.append(f"What follows covers the {level} {name} as a whole.")
    years = history["papers_per_year"]
    peak = max(years, key=lambda y: (years[y], y)) if years else None
    out.append(f"{name} has {_plural(basis['mentioned'], 'record')}, "
               f"{basis['about']} with it in the title or abstract.")
    if basis["mentioned"] >= THIN * 4 and peak:
        out.append(f"The busiest year so far is {peak}, with {years[peak]}.")
    else:
        out.append("That is too few to read a trend from.")

    groups = history["groups"]
    if groups:
        top = max(groups, key=lambda g: g["paper_count"])
        who = ", ".join(top["authors"][:3])
        verb = "writing about it" if basis["groups_from"] == "title or abstract" \
            else "mentioning it, which is weaker than working on it,"
        out.append(f"Among authors {verb} since {basis['recent_since']}, the largest recurring "
                   f"cluster is {who} ({_plural(top['paper_count'], 'paper')}).")
    else:
        out.append(f"No authors recur since {basis['recent_since']}, so no research group "
                   "can be named from this.")
    return " ".join(out)

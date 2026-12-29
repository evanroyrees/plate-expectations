"""One day's work for the agent that has adopted an organism nobody has grown."""
import argparse, json, os
from . import biotech, connector, habitat, organism, protocol, provenance, store

# Candidatus Undinarchaeum marinum: 709 proteins, pulled from the deep Atlantic
# and the Arctic, never grown. The shopping list is long and the question is sharp.
UPID = os.environ.get("LIFER_PROTEOME", "UP000604391")
PATHWAYS_PER_DAY = int(os.environ.get("LIFER_PATHWAYS_PER_DAY", "5"))


def run(conn=None, pathways_per_day=PATHWAYS_PER_DAY):
    conn = conn or store.connect()
    did = []

    facts = organism.proteome(UPID)
    before = store.previous_snapshot(conn)
    store.save_snapshot(conn, facts)
    if before and before.get("proteins") != facts.get("proteins"):
        did.append(f"the genome's protein count moved from {before['proteins']} to {facts['proteins']}")

    # A few pathways a day, cycling, so each is rechecked as annotation improves.
    order = list(organism.PATHWAYS)
    start = (store.counts(conn)["days"] * pathways_per_day) % len(order)
    todays = [order[(start + i) % len(order)] for i in range(pathways_per_day)]
    checked = organism.missing_pathways_subset(UPID, todays)
    store.remember_pathways(conn, checked)
    did.append("re-checked: " + ", ".join(f"{c['pathway']} ({c['verdict']})" for c in checked))

    known = store.known_pathways(conn)
    gaps = [row["pathway"] for row in known if row["verdict"] != "present"]

    try:
        papers = organism.host_clues(facts["organism"], facts["lineage"])
    except Exception as exc:                              # noqa: BLE001
        papers = []
        did.append(f"the literature search was unreachable today: {exc}")
    fresh = store.save_papers(conn, [
        {"id": p["id"], "title": p["title"], "year": p["year"],
         "journal": "", "doi": "", "abstract": p["abstract"]} for p in papers if p["id"]])
    if fresh:
        did.append(f"{len(fresh)} new paper(s) about it or its genus")
    try:
        company = organism.consortium_hints(facts["organism"], facts["lineage"])
    except Exception as exc:                              # noqa: BLE001
        company = []
        did.append(f"the co-culture search was unreachable today: {exc}")

    try:
        kin = organism.relatives(facts["lineage"], UPID)
    except Exception:                                     # noqa: BLE001
        kin = []
    claim, confidence, falsifier = organism.judge(facts, known, kin, papers)
    if gaps and company:
        claim += (f" {len(company)} report(s) mention co-culture or cross-feeding for this "
                  f"group, so company may matter as much as the dish.")

    # The plan is the point: where to go, what to bring back, what to put it in.
    try:
        seen = habitat.sightings(upid=UPID, organism=facts["organism"])
    except Exception:                                     # noqa: BLE001
        seen = []
    try:
        plan = protocol.build(UPID, facts, gaps, seen, company)
        store.save_plan(conn, plan)
        did.append(f"revised the plan from {len(seen)} sample records")
    except Exception as exc:                              # noqa: BLE001
        did.append(f"could not revise the plan today: {exc}")

    # Who has studied it, and since when.
    try:
        past = provenance.history(facts["organism"], facts["lineage"])
        store.save_evidence(
            conn, "provenance",
            ["Year", "Papers"],
            [[year, count] for year, count in sorted(past["papers_per_year"].items())],
            note=provenance.reading(past))
        did.append("refreshed who has studied it")
    except Exception as exc:                              # noqa: BLE001
        did.append(f"could not refresh the study history today: {exc}")

    # What it might be worth, which is why anyone would fund growing it.
    try:
        worth = biotech.potential(UPID)
        unknown = biotech.unknown_fraction(UPID)
        store.save_evidence(
            conn, "biotech",
            ["Capability", "Proteins", "Rare in relatives"],
            [[w["capability"], w["count"], "yes" if w.get("rare") else ""] for w in worth],
            note=biotech.reading(worth, unknown))
        did.append("refreshed what it might be worth")
    except Exception as exc:                              # noqa: BLE001
        did.append(f"could not refresh the biotech reading today: {exc}")

    store.save_evidence(
        conn, "organism",
        ["Pathway", "Markers looked for", "Found", "Verdict"],
        [[row["pathway"], ", ".join(row["markers"]), ", ".join(row["markers_found"]) or "none",
          row["verdict"]] for row in known],
        note=("Each pathway is judged by whether any marker enzyme appears in the genome's "
              "annotation. No evidence of a pathway is not proof that it is missing."))

    if connector.available():
        kept = connector.remember([
            {"id": f"gap:{UPID}:{p}",
             "text": (f"{facts['organism']} shows no evidence of making {p}, "
                      f"so a medium has to supply it."),
             "metadata": {"kind": "auxotrophy", "organism": facts["organism"],
                          "pathway": p, "proteome": UPID}}
            for p in gaps], conn=conn, day=store.today())
        if kept:
            did.append(f"embedded {kept} gap(s) into the shared memory through Pinecone")
        seen_before = connector.recall(
            f"which organisms cannot make the things {facts['organism']} cannot make",
            conn=conn, top_k=5)
        others = [r for r in seen_before
                  if r["metadata"].get("organism") != facts["organism"]]
        if others:
            did.append("a sibling agent has met " + ", ".join(
                sorted({r["metadata"].get("pathway", "?") for r in others})) + " before")

    entry = "\n".join([f"{facts['organism']}, {facts['proteins']} proteins."]
                      + [f"Today: {d}" for d in did]
                      + [f"Shopping list so far: {', '.join(gaps) if gaps else 'nothing'}"])
    store.write_journal(conn, entry, claim, confidence, falsifier, did)
    return {"did": did, "hypothesis": claim, "confidence": confidence,
            "falsifier": falsifier, "gaps": gaps, "company": len(company)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db")
    parser.add_argument("--pathways", type=int, default=PATHWAYS_PER_DAY)
    args = parser.parse_args()
    conn = store.connect(args.db) if args.db else store.connect()
    print(json.dumps(run(conn, args.pathways), indent=2)[:2500])

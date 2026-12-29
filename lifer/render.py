"""The plan as plain text, for a page, a file or a post."""


def as_markdown(plan, facts, claim, confidence, falsifier, gaps):
    L = []
    add = L.append
    add(f"# How to go and get {plan['organism']}\n")
    add(f"Nobody has grown this organism. What follows is assembled from public records "
        f"alone, and every line says what it rests on.\n")
    add(f"**Today's reading.** {claim}\n")
    add(f"Confidence {confidence}. **What would change it:** {falsifier}\n")

    add("## 1. Where to go\n")
    if plan["where_to_go"]:
        add("| Place | Country | What to sample | Depth | Last caught | Certainty | Record |")
        add("| --- | --- | --- | --- | --- | --- | --- |")
        for s in plan["where_to_go"]:
            add(f"| {s['where']} | {s['country'] or ''} | {s['matrix']} | "
                f"{s['depth_m'] or ''} | {s['when_found'] or ''} | {s['certainty']} | "
                f"{s['accession']} |")
    else:
        add("No sample record carries a usable location yet.")
    add(f"\n**When.** {plan['when']['advice']}, from {plan['when']['dated']} dated samples.\n")

    add("## 2. What to bring back\n")
    for line in plan["what_to_bring_back"]:
        add(f"- {line}")
    add("")

    add("## 3. The dish\n")
    for line in plan["the_dish"]:
        add(f"- {line}")
    add(f"\nOxygen markers found in the genome: "
        f"{', '.join(plan['oxygen']['markers_found']) or 'none'}.\n")

    add("## 4. Who to grow it with\n")
    for line in plan["who_to_grow_it_with"]:
        add(f"- {line}")
    add("")

    add("## 5. How you will know\n")
    for line in plan["how_you_will_know"]:
        add(f"- {line}")
    add("")

    add("## What the genome cannot make\n")
    add(", ".join(gaps) if gaps else
        "Nothing essential is missing from the annotation, which is itself a finding: the "
        "obstacle is more likely a condition than a nutrient.")
    add("\nEvery gap means no marker enzyme was found in the annotation. Uncultured genomes "
        "are thinly annotated, so that is weaker than proof of absence.\n")
    return "\n".join(L)

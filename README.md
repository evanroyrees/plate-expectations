# Plate Expectations

An agent that adopts one microbe nobody has ever grown, and works out, every
day, where you would go to find it and what you would have to put it in.

Something like a third of bacterial and archaeal life has never been cultured.
We know these organisms only from DNA pulled out of seawater, sludge and gut
contents, which is why their names carry the provisional rank *Candidatus*.
The agent's whole purpose is to get that word dropped from its organism's name.

## What it does with its day

It wakes, and it works on one organism:

1. **What it cannot make.** For fifteen biosynthesis pathways it looks for the
   marker enzymes in the genome's annotation. A pathway with no marker is a gap,
   and the gaps are the shopping list a growth medium has to supply. It cycles
   through the pathways a few a day, so each is rechecked as annotation improves.
2. **Where it has been found.** Every public sample record that carries the
   organism, with coordinates, matrix, depth and date, ranked into places you
   could actually go.
3. **Who has looked, and since when.** The literature by year, the groups that
   keep publishing, and an honest note when there is almost nothing.
4. **What it might be worth.** Enzyme families with known uses, marked when a
   capability is rare among its sampled relatives.

Then it rewrites the plan: where to go, what to bring back, what to put it in,
who to grow it with, and how you will know you have it. Each line carries its
evidence. The page states the hypothesis, the agent's own confidence, and what
would overturn it.

## What it will not do

It will not state a guess as a finding. A pathway with no marker enzyme is
reported as "no evidence of", never as "cannot make", because these genomes are
thinly annotated and a gene can be present and unnamed. The hypothesis and the
confidence are computed from the evidence, not written by a model.

## Data

All public, all keyless: UniProt, InterPro, AlphaFold, ENA (browser and portal)
and Europe PMC.

## Running it

    PYTHONPATH=. LIFER_PROTEOME=UP000020218 python3 -m lifer.organism_daily --pathways 5
    PYTHONPATH=. python3 web/plan_page.py      # the page, on PORT (8080)

`LIFER_PROTEOME` is the UniProt proteome of the organism it has adopted.

## On a Fly.io Sprite

`run_on_sprite.sh` is the daily automation. `serve.sh` is the HTTP service on
8080. The Pinecone connector, when `PINECONE_INDEX_HOST` is set, gives the agent
a memory it shares with its siblings, so a pattern one finds is a pattern the
others can ask about.

Built for Fly.io Hack-mas 2026.

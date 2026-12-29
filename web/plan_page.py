"""The page: a plan somebody could follow, revised daily."""
import html, json, os, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lifer import mapview, store                          # noqa: E402

PORT = int(os.environ.get("PORT", "8080"))

CSS = """
:root{--ink:#17150f;--paper:#f6f2e9;--rule:#d8cfbd;--accent:#1f6b4f;--warn:#8c3a1e;--muted:#6b6355}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);
 font:16px/1.65 "Iowan Old Style",Palatino,Georgia,serif}
main{max-width:48rem;margin:0 auto;padding:3.5rem 1.5rem 6rem}
h1{font-size:1.75rem;line-height:1.2;margin:0 0 .4rem;letter-spacing:-.01em}
.sub{color:var(--muted);margin:0 0 2.6rem;font-size:.95rem}
h2{font-size:.74rem;text-transform:uppercase;letter-spacing:.16em;color:var(--muted);
 margin:3rem 0 .8rem;font-weight:600}
h2 b{color:var(--accent);font-weight:600;margin-right:.5rem}
.claim{font-size:1.18rem;line-height:1.5;margin:0}
.meter{height:3px;background:var(--rule);margin:1.1rem 0 .3rem}
.meter i{display:block;height:3px;background:var(--accent)}
.small{font-size:.82rem;color:var(--muted)}
.warn{font-size:.82rem;color:var(--warn)}
ul{padding-left:1.1rem;margin:.4rem 0}
li{margin:.4rem 0}
table{border-collapse:collapse;width:100%;font-size:.85rem;margin-top:.3rem}
th{text-align:left;font-size:.68rem;letter-spacing:.1em;text-transform:uppercase;
 color:var(--muted);padding:.4rem .6rem .4rem 0;border-bottom:1px solid var(--rule)}
td{padding:.45rem .6rem .45rem 0;border-bottom:1px solid rgba(216,207,189,.5);
 vertical-align:top}
td.mono{font-variant-numeric:tabular-nums;white-space:nowrap}
.tag{font-size:.68rem;text-transform:uppercase;letter-spacing:.08em;color:var(--warn)}
.day{border-top:1px solid var(--rule);padding:1rem 0}
.day h3{margin:0 0 .3rem;font-size:.76rem;letter-spacing:.09em;color:var(--accent);
 text-transform:uppercase;font-weight:600}
.maps{display:grid;gap:1.2rem;margin:.8rem 0 1.4rem}
@media(min-width:40rem){.maps:has(figure+figure){grid-template-columns:1fr 1fr}}
figure.map{margin:0}
figure.map svg{display:block;border:1px solid var(--rule);border-radius:2px;background:#dfe7ec}
figcaption{font-size:.74rem;color:var(--muted);margin-top:.4rem;line-height:1.45}
.day pre{margin:0;font:13px/1.6 ui-monospace,Menlo,monospace;white-space:pre-wrap;color:#3a352b}
footer{margin-top:3.5rem;border-top:1px solid var(--rule);padding-top:1rem;font-size:.78rem;
 color:var(--muted)}
@media(prefers-color-scheme:dark){
 :root{--ink:#e8e2d4;--paper:#14130f;--rule:#352f24;--accent:#6fb894;--warn:#d2794f;--muted:#938a77}
 .day pre{color:#c3bcac}}
"""


def section(number, title, items):
    rows = "".join(f"<li>{html.escape(i)}</li>" for i in items)
    return f"<h2><b>{number}</b>{html.escape(title)}</h2><ul>{rows}</ul>"


def render(conn):
    plan = store.latest_plan(conn)
    entries = store.journal_entries(conn)
    latest = entries[0] if entries else None
    facts_row = conn.execute("SELECT facts FROM snapshot ORDER BY day DESC LIMIT 1").fetchone()
    facts = json.loads(facts_row["facts"]) if facts_row else {}
    esc = html.escape
    name = (plan or {}).get("organism") or facts.get("organism", "an organism nobody has grown")

    if not plan:
        body = "<p class=small>The agent has not finished its first day.</p>"
    else:
        places = "".join(
            f"<tr><td>{esc(str(s['where']))}<div class=small>{esc(s['country'] or '')}</div></td>"
            f"<td>{esc(s['matrix'])}</td>"
            f"<td class=mono>{esc(str(s['depth_m'] or ''))}</td>"
            f"<td class=mono>{esc(str(s['when_found'] or ''))}</td>"
            f"<td><span class=tag>{esc(s['certainty'])}</span>"
            f"<div class=small>{esc(s['accession'] or '')}</div></td></tr>"
            for s in plan["where_to_go"]) or \
            "<tr><td colspan=5 class=small>No sample record carries a usable place yet.</td></tr>"
        target = plan["where_to_go"][0] if plan["where_to_go"] else None
        if not (target and isinstance(target.get("lat"), float)):
            target = None
        drawn = mapview.draw(plan.get("points") or [], target=target)
        body = (
            f"<h2><b>1</b>Where to go</h2>{drawn}"
            f"<table><tr><th>Place</th><th>What to sample</th><th>Depth m</th>"
            f"<th>Last caught</th><th>Certainty</th></tr>{places}</table>"
            f"<p class=small>{esc(plan['when']['advice'])}, from "
            f"{plan['when']['dated']} dated samples.</p>"
            + section(2, "What to bring back", plan["what_to_bring_back"])
            + section(3, "The dish", plan["the_dish"])
            + f"<p class=small>Oxygen markers in the genome: "
              f"{esc(', '.join(plan['oxygen']['markers_found']) or 'none found')}.</p>"
            + section(4, "Who to grow it with", plan["who_to_grow_it_with"])
            + section(5, "How you will know", plan["how_you_will_know"]))

    extra = ""
    for kind, title in (("provenance", "Who has looked, and since when"),
                        ("biotech", "What it might be worth")):
        row = store.latest_evidence_of(conn, kind)
        if row and row["note"]:
            extra += f"<h2>{html.escape(title)}</h2><p>{html.escape(row['note'])}</p>"

    journal = "".join(
        f"<div class=day><h3>Day {len(entries) - i} · {esc(e['day'])}</h3>"
        f"<pre>{esc(e['entry'])}</pre></div>" for i, e in enumerate(entries))
    confidence = (latest["confidence"] if latest else 0) or 0

    return f"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>How to go and get {esc(name)}</title><style>{CSS}</style><main>
<h1>How to go and get<br>{esc(name)}</h1>
<p class=sub>Nobody has grown this organism. This plan is assembled from public records
alone and revised every day. Every line says what it rests on.</p>
<p class=claim>{esc(latest['hypothesis']) if latest else 'The agent has not woken yet.'}</p>
<div class=meter><i style="width:{round(confidence * 100)}%"></i></div>
<p class=small>Confidence {confidence}, the agent's own estimate and not a measurement.</p>
<p class=warn><b>What would change it:</b> {esc(latest['falsifier']) if latest else '—'}</p>
{body}
{extra}
<h2>The journal</h2>{journal}
<footer>Evidence from UniProt, InterPro, AlphaFold, ENA and Europe PMC, all public and
keyless. A gap means no marker enzyme was found in the annotation, which is weaker than
proof that the organism lacks it. Nothing here is a finding.</footer></main></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):                                      # noqa: N802
        conn = store.connect()
        if self.path.startswith("/plan.json"):
            body = json.dumps({"plan": store.latest_plan(conn),
                               "journal": [dict(r) for r in store.journal_entries(conn, 60)]},
                              indent=1).encode()
            kind = "application/json"
        else:
            body = render(conn).encode()
            kind = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

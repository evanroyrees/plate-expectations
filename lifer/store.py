"""Everything the agent remembers, in one SQLite file on the Sprite's disk."""
import json, os, sqlite3, datetime

DB_PATH = os.environ.get("LIFER_DB", "/data/lifer.sqlite")

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot (
  day TEXT PRIMARY KEY, taken_at TEXT, facts TEXT);
CREATE TABLE IF NOT EXISTS member (
  accession TEXT PRIMARY KEY, organism TEXT, name TEXT,
  embl TEXT, protein_id TEXT, state TEXT DEFAULT 'queued', seen_at TEXT);
CREATE TABLE IF NOT EXISTS neighbourhood (
  accession TEXT PRIMARY KEY, genome TEXT, read_at TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS paper (
  id TEXT PRIMARY KEY, found_at TEXT, title TEXT, year TEXT,
  journal TEXT, doi TEXT, abstract TEXT);
CREATE TABLE IF NOT EXISTS evidence (
  day TEXT, kind TEXT, columns TEXT, rows TEXT, note TEXT,
  PRIMARY KEY (day, kind));
CREATE TABLE IF NOT EXISTS plan (
  day TEXT PRIMARY KEY, written_at TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS journal (
  day TEXT PRIMARY KEY, written_at TEXT, entry TEXT, hypothesis TEXT,
  confidence REAL, falsifier TEXT, did TEXT);
"""


def connect(path=None):
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _migrate_evidence(conn)
    return conn


def _migrate_evidence(conn):
    """Early days keyed evidence by day alone, so each kind overwrote the last."""
    sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='evidence'").fetchone()
    if not sql or "PRIMARY KEY (day, kind)" in sql["sql"]:
        return
    conn.executescript("""
      ALTER TABLE evidence RENAME TO evidence_old;
      CREATE TABLE evidence (
        day TEXT, kind TEXT, columns TEXT, rows TEXT, note TEXT,
        PRIMARY KEY (day, kind));
      INSERT OR REPLACE INTO evidence SELECT * FROM evidence_old;
      DROP TABLE evidence_old;
    """)
    conn.commit()


def today():
    return datetime.date.today().isoformat()


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def save_snapshot(conn, facts):
    conn.execute("INSERT OR REPLACE INTO snapshot VALUES (?,?,?)",
                 (today(), now(), json.dumps(facts)))
    conn.commit()


def previous_snapshot(conn):
    row = conn.execute(
        "SELECT facts FROM snapshot WHERE day < ? ORDER BY day DESC LIMIT 1", (today(),)
    ).fetchone()
    return json.loads(row["facts"]) if row else None


def enqueue_members(conn, members):
    added = 0
    for m in members:
        embl, protein_id = "", ""
        for acc, props in m.get("embl", []):
            if props.get("ProteinId"):
                embl, protein_id = acc, props["ProteinId"]
                break
        if not embl:
            continue
        cur = conn.execute(
            "INSERT OR IGNORE INTO member (accession,organism,name,embl,protein_id,seen_at)"
            " VALUES (?,?,?,?,?,?)",
            (m["accession"], m["organism"], m["name"], embl, protein_id, now()))
        added += cur.rowcount
    conn.commit()
    return added


def next_queued(conn, limit):
    return conn.execute(
        "SELECT * FROM member WHERE state='queued' ORDER BY seen_at LIMIT ?", (limit,)
    ).fetchall()


def mark(conn, accession, state):
    conn.execute("UPDATE member SET state=? WHERE accession=?", (state, accession))
    conn.commit()


def save_neighbourhood(conn, accession, record):
    conn.execute("INSERT OR REPLACE INTO neighbourhood VALUES (?,?,?,?)",
                 (accession, record["genome"], now(), json.dumps(record)))
    conn.commit()


def all_neighbourhoods(conn):
    return [json.loads(r["payload"])
            for r in conn.execute("SELECT payload FROM neighbourhood")]


def save_papers(conn, papers):
    fresh = []
    for p in papers:
        cur = conn.execute(
            "INSERT OR IGNORE INTO paper VALUES (?,?,?,?,?,?,?)",
            (p["id"], now(), p["title"], p["year"], p["journal"], p["doi"], p["abstract"]))
        if cur.rowcount:
            fresh.append(p)
    conn.commit()
    return fresh


def write_journal(conn, entry, hypothesis, confidence, falsifier, did):
    conn.execute("INSERT OR REPLACE INTO journal VALUES (?,?,?,?,?,?,?)",
                 (today(), now(), entry, hypothesis, confidence, falsifier, json.dumps(did)))
    conn.commit()


def remember_pathways(conn, checked):
    conn.execute("CREATE TABLE IF NOT EXISTS pathway (pathway TEXT PRIMARY KEY,"
                 " checked_at TEXT, payload TEXT)")
    for row in checked:
        conn.execute("INSERT OR REPLACE INTO pathway VALUES (?,?,?)",
                     (row["pathway"], now(), json.dumps(row)))
    conn.commit()


def known_pathways(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS pathway (pathway TEXT PRIMARY KEY,"
                 " checked_at TEXT, payload TEXT)")
    return [json.loads(r["payload"]) for r in conn.execute("SELECT payload FROM pathway")]


def save_plan(conn, plan):
    conn.execute("INSERT OR REPLACE INTO plan VALUES (?,?,?)",
                 (today(), now(), json.dumps(plan)))
    conn.commit()


def latest_plan(conn):
    row = conn.execute("SELECT * FROM plan ORDER BY day DESC LIMIT 1").fetchone()
    return json.loads(row["payload"]) if row else None


def save_evidence(conn, kind, columns, rows, note=""):
    conn.execute("INSERT OR REPLACE INTO evidence VALUES (?,?,?,?,?)",
                 (today(), kind, json.dumps(columns), json.dumps(rows), note))
    conn.commit()


def latest_evidence(conn):
    row = conn.execute("SELECT * FROM evidence ORDER BY day DESC LIMIT 1").fetchone()
    if not row:
        return None
    return {"kind": row["kind"], "columns": json.loads(row["columns"]),
            "rows": json.loads(row["rows"]), "note": row["note"], "day": row["day"]}


def latest_evidence_of(conn, kind):
    row = conn.execute(
        "SELECT * FROM evidence WHERE kind=? ORDER BY day DESC LIMIT 1", (kind,)).fetchone()
    if not row:
        return None
    return {"kind": row["kind"], "columns": json.loads(row["columns"]),
            "rows": json.loads(row["rows"]), "note": row["note"], "day": row["day"]}


def journal_entries(conn, limit=400):
    return conn.execute(
        "SELECT * FROM journal ORDER BY day DESC LIMIT ?", (limit,)).fetchall()


def counts(conn):
    get = lambda q: conn.execute(q).fetchone()[0]
    return {
        "genomes_read": get("SELECT COUNT(*) FROM neighbourhood"),
        "members_known": get("SELECT COUNT(*) FROM member"),
        "queued": get("SELECT COUNT(*) FROM member WHERE state='queued'"),
        "papers": get("SELECT COUNT(*) FROM paper"),
        "days": get("SELECT COUNT(*) FROM journal"),
    }

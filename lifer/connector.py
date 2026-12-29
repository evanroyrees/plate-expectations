"""Pinecone, reached through the Sprites connector gateway.

The API key never reaches this machine. The gateway holds it and adds it to
the request, so the agent only ever addresses the gateway:

    http://sprite.internal/v1/gateway/<provider>/<connection_id>/<path>

Embeddings are what the connector is really for here. The vectors themselves
are kept in the agent's own SQLite file as well, so that recall still works
when only the control plane is proxied, and so the agent is not blind when it
runs on a laptop. Everything degrades to a no-op rather than failing a day's
work.
"""
import json, math, os, sqlite3, urllib.error, urllib.request

GATEWAY = os.environ.get("SPRITE_GATEWAY", "http://sprite.internal/v1/gateway")
CONNECTION_ID = os.environ.get("PINECONE_CONNECTION_ID", "")
INDEX_HOST = os.environ.get("PINECONE_INDEX_HOST", "")
NAMESPACE = os.environ.get("PINECONE_NAMESPACE", "lifer")
MODEL = os.environ.get("PINECONE_EMBED_MODEL", "multilingual-e5-large")

SCHEMA = """
CREATE TABLE IF NOT EXISTS memory (
  id TEXT PRIMARY KEY, text TEXT, metadata TEXT, vector TEXT, day TEXT);
"""


def available():
    """True when the gateway can embed for us."""
    return bool(CONNECTION_ID)


def _post(path, payload, timeout=120):
    url = f"{GATEWAY}/pinecone/{CONNECTION_ID}{path}"
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def embed(texts, input_type="passage"):
    """Ask Pinecone to turn text into vectors, through the connector."""
    if not texts or not available():
        return []
    out = _post("/embed", {"model": MODEL,
                           "parameters": {"input_type": input_type, "truncate": "END"},
                           "inputs": [{"text": t[:8000]} for t in texts]})
    rows = out.get("data") or out.get("embeddings") or []
    return [row.get("values") or row.get("embedding") for row in rows]


def _local(conn):
    conn.executescript(SCHEMA)
    return conn


def remember(items, conn=None, day=""):
    """items: [{id, text, metadata}] - what the agent learned today."""
    if not items or not available():
        return 0
    try:
        vectors = embed([i["text"] for i in items])
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError):
        return 0
    if not vectors:
        return 0

    if conn is not None:
        _local(conn)
        conn.executemany(
            "INSERT OR REPLACE INTO memory VALUES (?,?,?,?,?)",
            [(i["id"], i["text"], json.dumps(i.get("metadata", {})), json.dumps(v), day)
             for i, v in zip(items, vectors)])
        conn.commit()

    if INDEX_HOST:
        try:
            _post("/vectors/upsert", {"namespace": NAMESPACE, "vectors": [
                {"id": i["id"], "values": v, "metadata": i.get("metadata", {})}
                for i, v in zip(items, vectors)]})
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError):
            pass                                   # the local copy is the one we rely on
    return len(items)


def _cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def recall(question, conn=None, top_k=8):
    """Has this agent, or a sibling, met anything like this before?"""
    if not available() or conn is None:
        return []
    try:
        vector = embed([question], input_type="query")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError):
        return []
    if not vector:
        return []
    vector = vector[0]
    _local(conn)
    scored = []
    for row in conn.execute("SELECT id, text, metadata, vector FROM memory"):
        try:
            v = json.loads(row[3])
        except (TypeError, ValueError):
            continue
        if len(v) == len(vector):
            scored.append({"score": round(_cosine(vector, v), 4), "id": row[0],
                           "text": row[1], "metadata": json.loads(row[2] or "{}")})
    scored.sort(key=lambda r: -r["score"])
    return scored[:top_k]

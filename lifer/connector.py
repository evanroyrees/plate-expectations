"""Pinecone, reached through the Sprites connector gateway.

The key stays off this machine: the gateway holds it and adds it to the
request. Everything here degrades to a no-op when the gateway is absent,
so the agent still runs on a laptop.
"""
import json, os, urllib.request

GATEWAY = os.environ.get("SPRITE_GATEWAY", "http://sprite.internal/v1/gateway")
INDEX_HOST = os.environ.get("PINECONE_INDEX_HOST", "")
NAMESPACE = os.environ.get("PINECONE_NAMESPACE", "lifer")
MODEL = os.environ.get("PINECONE_EMBED_MODEL", "multilingual-e5-large")


def available():
    return bool(INDEX_HOST)


def _call(path, payload, host=None):
    url = f"{GATEWAY}/pinecone{path}" if host is None else f"{GATEWAY}/pinecone-data{path}"
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())


def embed(texts, input_type="passage"):
    if not texts:
        return []
    out = _call("/embed", {"model": MODEL,
                           "parameters": {"input_type": input_type, "truncate": "END"},
                           "inputs": [{"text": t[:8000]} for t in texts]})
    return [row["values"] for row in out.get("data", [])]


def remember(items):
    """items: [{id, text, metadata}] - the agent's long memory of evidence."""
    if not available() or not items:
        return 0
    vectors = embed([i["text"] for i in items])
    payload = {"namespace": NAMESPACE, "vectors": [
        {"id": i["id"], "values": v, "metadata": i.get("metadata", {})}
        for i, v in zip(items, vectors)]}
    _call("/vectors/upsert", payload, host=INDEX_HOST)
    return len(items)


def recall(question, top_k=8):
    """Has this agent seen anything like this before, in any year?"""
    if not available():
        return []
    vector = embed([question], input_type="query")[0]
    out = _call("/query", {"namespace": NAMESPACE, "vector": vector,
                           "topK": top_k, "includeMetadata": True}, host=INDEX_HOST)
    return [{"score": m["score"], "metadata": m.get("metadata", {})}
            for m in out.get("matches", [])]

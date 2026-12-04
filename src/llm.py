"""Lehmus LLM/embedding client with an on-disk sqlite cache of every call.

Two stores: 'judge' (committed; judging, meta-review, report) and
'build' (gitignored; test-set generation, prompts contain full page text).
"""
import hashlib
import json
import re
import sqlite3
import threading
import zlib

from openai import OpenAI

try:
    from src import config
except ImportError:
    import config

_lock = threading.Lock()
_clients: dict = {}
_dbs: dict = {}


def _client() -> OpenAI:
    if "c" not in _clients:
        _clients["c"] = OpenAI(base_url=config.env("LEHMUS_URL"), api_key=config.env("LEHMUS_KEY"),
                               timeout=300, max_retries=2)
    return _clients["c"]


def _db(store: str) -> sqlite3.Connection:
    if store not in _dbs:
        con = sqlite3.connect(config.LLM_CACHE / f"{store}.sqlite", check_same_thread=False)
        con.execute("CREATE TABLE IF NOT EXISTS c (k TEXT PRIMARY KEY, v TEXT)")
        _dbs[store] = con
    return _dbs[store]


def _cached(store: str, key_obj, fn):
    k = hashlib.sha256(json.dumps(key_obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    con = _db(store)
    with _lock:
        row = con.execute("SELECT v FROM c WHERE k=?", (k,)).fetchone()
    if row:
        return json.loads(row[0])
    val = fn()
    if val is None:
        raise RuntimeError("LLM call returned None; not caching")
    with _lock:
        con.execute("INSERT OR REPLACE INTO c VALUES (?,?)", (k, json.dumps(val, ensure_ascii=False)))
        con.commit()
    return val


def chat(model: str, prompt: str | list, store: str = "build", temperature: float = 0.0,
         max_tokens: int = 4096, seed: int = 0, tag: str = "") -> str:
    """`tag` lets you force a fresh sample (e.g. a retry or a stability rerun)."""
    messages = [{"role": "user", "content": prompt}] if isinstance(prompt, str) else prompt
    key = {"m": model, "msgs": messages, "t": temperature, "mt": max_tokens, "s": seed, "tag": tag}

    def run():
        s = seed + (zlib.crc32(tag.encode()) % 100000 if tag else 0)
        r = _client().chat.completions.create(model=model, messages=messages, temperature=temperature,
                                              max_tokens=max_tokens, seed=s)
        return r.choices[0].message.content or ""
    return _cached(store, key, run)


def extract_json(text: str):
    """Pull the first JSON object/array out of a model reply (handles ``` fences and prose)."""
    text = text or ""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    for start in (text.find("{"), text.find("[")):
        pass
    cands = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not cands:
        raise ValueError("no JSON in reply")
    s = min(cands)
    dec = json.JSONDecoder()
    obj, _ = dec.raw_decode(text[s:])
    return obj


def chat_json(model: str, prompt: str, store: str = "build", retries: int = 2,
              tag: str = "", temperature: float = 0.0, **kw):
    """Returns parsed JSON, or None if the model never produced valid JSON."""
    for i in range(retries + 1):
        out = chat(model, prompt, store=store, tag=f"{tag}json{i}" if i else tag,
                   temperature=temperature if i == 0 else 0.3, **kw)
        try:
            return extract_json(out)
        except ValueError:
            continue
    return None


def embed(texts: list[str], store: str = "build", model: str | None = None) -> list[list[float]]:
    model = model or config.env("EMBED_MODEL")
    out = []
    for t in texts:
        t = t[:1500]  # stay below the 512-token limit
        out.append(_cached(store, {"e": model, "t": t},
                           lambda t=t: _client().embeddings.create(model=model, input=t).data[0].embedding))
    return out

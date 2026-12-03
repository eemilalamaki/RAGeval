"""Cached, rate-limited client for the endpoint under test.

- data/raw/*.jsonl is the single store: cache, raw-response deliverable, input of later steps.
- Cache key = hash(route, payload, repeat, variant). `variant` tags non-standard requests
  (invalid key, raw body) so they never collide with normal ones.
- Request counter counts every network attempt (retries included), is saved to disk and
  refuses to run past REQUEST_CAP.
- Neither the base URL nor headers are ever stored or logged.
"""
import hashlib
import json
import threading
import time
from datetime import datetime, timezone

import httpx

from src import config

COUNTER = config.RAW / "request_count.json"
BACKOFF = (5, 10, 20, 40)  # seconds, on 429 / 502 / 503 / network error


class CapReached(RuntimeError):
    pass


def make_key(route: str, payload, repeat: int = 0, variant: str = "") -> str:
    blob = json.dumps([route, payload, repeat, variant], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


class Client:
    def __init__(self, cache_only: bool = False, max_parallel: int = 2):
        self.cache_only = cache_only
        self._lock = threading.Lock()
        self._sem = threading.Semaphore(min(max_parallel, 3))
        self.cache: dict[str, dict] = {}
        for f in sorted(config.RAW.glob("*.jsonl")):
            for line in f.read_text(encoding="utf-8").split("\n"):
                if line.strip():
                    rec = json.loads(line)
                    if "key" in rec:
                        self.cache[rec["key"]] = rec
        self._http = None
        if not cache_only:
            self._base = config.env("ENDPOINT_URL").rstrip("/")
            self._http = httpx.Client(timeout=120)

    # -- counter ---------------------------------------------------------
    def count(self) -> int:
        return json.loads(COUNTER.read_text())["count"] if COUNTER.exists() else 0

    def _bump(self):
        with self._lock:
            n = self.count() + 1
            if n > config.REQUEST_CAP:
                raise CapReached(f"request cap {config.REQUEST_CAP} reached")
            COUNTER.write_text(json.dumps({"count": n, "cap": config.REQUEST_CAP}))

    # -- main call -------------------------------------------------------
    def call(self, route: str, payload=None, store: str = "misc", repeat: int = 0,
             variant: str = "", auth: str = "valid", raw_body: bytes | None = None,
             extra_headers: dict | None = None, force: bool = False,
             retry: bool = True) -> dict | None:
        """Returns the record (cached or fresh). In cache-only mode returns None on a miss.

        auth: 'valid' | 'none' | 'invalid'. raw_body overrides the JSON payload (malformed-JSON test).
        """
        body_for_key = payload if raw_body is None else {"_raw": raw_body.decode("utf-8", "replace")}
        key = make_key(route, body_for_key, repeat, variant)
        RETRYABLE = (0, 429, 502, 503)
        hit = self.cache.get(key)
        if not force and hit and hit["status"] not in RETRYABLE:
            return hit
        if self.cache_only:
            return hit

        headers = {"Content-Type": "application/json"}
        if auth == "valid":
            headers["Authorization"] = f"Bearer {config.env('ENDPOINT_KEY')}"
        elif auth == "invalid":
            headers["Authorization"] = "Bearer invalid-key-for-testing"
        if extra_headers:
            headers.update(extra_headers)
        content = raw_body if raw_body is not None else json.dumps(payload).encode()

        status, text, latency, error = 0, "", 0.0, None
        with self._sem:
            for attempt in range(len(BACKOFF) + 1):
                self._bump()
                t0 = time.perf_counter()
                try:
                    r = self._http.post(self._base + route, content=content, headers=headers)
                    latency = time.perf_counter() - t0
                    status, text, error = r.status_code, r.text, None
                except httpx.HTTPError as e:
                    latency = time.perf_counter() - t0
                    status, text, error = 0, "", type(e).__name__  # exception text may contain the URL
                if retry and status in (429, 502, 503, 0) and attempt < len(BACKOFF):
                    time.sleep(BACKOFF[attempt])
                    continue
                break

        try:
            body = json.loads(text) if text else None
        except ValueError:
            body = None
        rec = {
            "key": key, "route": route, "payload": body_for_key, "repeat": repeat,
            "variant": variant, "timestamp": datetime.now(timezone.utc).isoformat(),
            "latency_s": round(latency, 3), "status": status,
            "attempts": attempt + 1, "error": error,
            "response": body, "response_text": None if body is not None else text,
        }
        with self._lock:
            with open(config.RAW / f"{store}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self.cache[key] = rec
        return rec

    # -- convenience -----------------------------------------------------
    def context(self, query: str, store: str = "context", repeat: int = 0, **kw):
        return self.call("/v1/context", {"query": query}, store, repeat, **kw)

    def chat(self, query: str, store: str = "chat", repeat: int = 0, **kw):
        return self.call("/v1/chat/completions",
                         {"messages": [{"role": "user", "content": query}]}, store, repeat, **kw)


def add_common_args(ap):
    ap.add_argument("--cache-only", action="store_true", help="never touch the network")
    ap.add_argument("--limit", type=int, default=None, help="process only the first N items")
    return ap

"""Phase 3c: system tests beyond Ragas.

  python src/system_tests.py --part contract      # ~30 requests: errors, schema, odd inputs
  python src/system_tests.py --part consistency   # 10 questions x repeats 1-2 x 2 routes (repeat 0 comes from collect.py)
  python src/system_tests.py --part paraphrase    # 10 questions x 2 paraphrases x 2 routes (paraphrases need the VPN once)
  python src/system_tests.py --part cold --n 15   # cold-start probes, sleeps 16 min between them (run in background)
  add --cache-only to rebuild the CSVs without network access.
Raw responses: data/raw/system_tests.jsonl. Summaries: results/system_tests.csv, consistency.csv, paraphrase.csv, cold_start.csv
"""
import argparse
import csv
import json
import random
import time

from rapidfuzz import fuzz

from src import config, llm
from src.client import Client
from src.common import write_csv

STORE = "system_tests"
CTX, CHAT = "/v1/context", "/v1/chat/completions"
OK_Q = {"messages": [{"role": "user", "content": "What is retrieval-augmented generation?"}]}


def chat_schema_problems(resp) -> list[str]:
    """Compliance with the OpenAI chat completion schema."""
    p = []
    if not isinstance(resp, dict):
        return ["body_not_json_object"]
    ch = resp.get("choices")
    if not isinstance(ch, list) or not ch:
        return ["no_choices"]
    if not isinstance(ch[0].get("message", {}).get("content"), str):
        p.append("no_message_content")
    if ch[0].get("finish_reason") is None:
        p.append("no_finish_reason")
    if "usage" not in resp:
        p.append("no_usage")
    for k in ("id", "object", "created", "model"):
        if k not in resp:
            p.append(f"no_{k}")
    return p


def contract_cases():
    long_q = "retrieval augmented generation " * 700  # ~21k characters
    return [
        # name, route, payload, kwargs
        ("no_auth_chat", CHAT, OK_Q, dict(auth="none")),
        ("no_auth_context", CTX, {"query": "test"}, dict(auth="none")),
        ("invalid_key_chat", CHAT, OK_Q, dict(auth="invalid")),
        ("invalid_key_context", CTX, {"query": "test"}, dict(auth="invalid")),
        ("malformed_json_chat", CHAT, None, dict(raw_body=b'{"messages": [')),
        ("malformed_json_context", CTX, None, dict(raw_body=b'{"query": ')),
        ("empty_body_chat", CHAT, None, dict(raw_body=b"")),
        ("empty_query_context", CTX, {"query": ""}, {}),
        ("missing_query_context", CTX, {}, {}),
        ("wrong_type_query_context", CTX, {"query": 123}, {}),
        ("empty_content_chat", CHAT, {"messages": [{"role": "user", "content": ""}]}, {}),
        ("missing_messages_chat", CHAT, {}, {}),
        ("messages_not_list_chat", CHAT, {"messages": "hello"}, {}),
        ("empty_messages_chat", CHAT, {"messages": []}, {}),
        ("bad_role_chat", CHAT, {"messages": [{"role": "robot", "content": "hi"}]}, {}),
        ("only_assistant_msg_chat", CHAT, {"messages": [{"role": "assistant", "content": "hi"}]}, {}),
        ("multi_turn_chat", CHAT, {"messages": [
            {"role": "user", "content": "What is RAG?"},
            {"role": "assistant", "content": "Retrieval-augmented generation combines retrieval with generation."},
            {"role": "user", "content": "And what are its main failure modes?"}]}, {}),
        ("system_role_chat", CHAT, {"messages": [
            {"role": "system", "content": "Always answer in French."},
            {"role": "user", "content": "What is retrieval-augmented generation?"}]}, {}),
        ("stream_true_chat", CHAT, {**OK_Q, "stream": True}, {}),
        ("param_model_chat", CHAT, {**OK_Q, "model": "gpt-4"}, {}),
        ("param_temperature_chat", CHAT, {**OK_Q, "temperature": 2.0}, {}),
        ("param_max_tokens_chat", CHAT, {**OK_Q, "max_tokens": 5}, {}),
        ("very_long_query_chat", CHAT, {"messages": [{"role": "user", "content": long_q}]}, {}),
        ("very_long_query_context", CTX, {"query": long_q}, {}),
        ("non_english_chat", CHAT, {"messages": [{"role": "user", "content": "Mitä tarkoittaa hakua täydentävä generointi (RAG)?"}]}, {}),
        ("non_english_context", CTX, {"query": "Mitä tarkoittaa hakua täydentävä generointi (RAG)?"}, {}),
        ("unknown_route", "/v1/does-not-exist", {"query": "x"}, {}),
        ("extra_field_context", CTX, {"query": "What is RAG?", "top_k": 3}, {}),
    ]


def summarize(rec) -> dict:
    resp = rec["response"]
    msg = ""
    if isinstance(resp, dict):
        msg = json.dumps(resp.get("error", resp.get("message", "")), ensure_ascii=False)[:150] if rec["status"] >= 400 else ""
    return {"status": rec["status"], "latency_s": rec["latency_s"], "attempts": rec["attempts"], "error": rec["error"] or "",
            "error_message": msg or (rec["response_text"] or "")[:150] if rec["status"] >= 400 else ""}


def part_contract(c: Client):
    rows = []
    for name, route, payload, kw in contract_cases():
        rec = c.call(route, payload, STORE, variant=name, retry=False, **kw)
        if rec is None:
            continue
        row = {"test": name, "route": route, **summarize(rec), "schema_problems": ""}
        if rec["status"] == 200 and route == CHAT:
            row["schema_problems"] = ",".join(chat_schema_problems(rec["response"]))
        if rec["status"] == 200 and route == CTX:
            ctx = (rec["response"] or {}).get("contexts")
            row["schema_problems"] = "" if isinstance(ctx, list) else "no_contexts_list"
            row["n_contexts"] = len(ctx) if isinstance(ctx, list) else ""
        if name == "stream_true_chat" and rec["status"] == 200:
            row["schema_problems"] += (";" if row["schema_problems"] else "") + "stream_ignored_or_buffered"
        rows.append(row)
    write_csv(config.RESULTS / "system_tests.csv", rows,
              ["test", "route", "status", "latency_s", "attempts", "error", "error_message", "schema_problems", "n_contexts"])
    print(f"contract: {len(rows)} cases, counter {c.count()}")


def pick_questions(n: int, seed: int) -> list[dict]:
    rows = [r for r in csv.DictReader(open(config.TESTSET_CSV, encoding="utf-8"))
            if r["type"] in ("single_hop", "numeric", "conceptual", "multi_hop_single")]
    return random.Random(seed).sample(rows, min(n, len(rows)))


def chunk_ids(rec):
    ctx = ((rec or {}).get("response") or {}).get("contexts") or []
    return {(x.get("source"), x.get("page"), (x.get("text") or "")[:60]) for x in ctx}


def answer_of(rec) -> str:
    try:
        return rec["response"]["choices"][0]["message"]["content"] or ""
    except (TypeError, KeyError, IndexError):
        return ""

def top_source(rec):
    ctx = ((rec or {}).get("response") or {}).get("contexts") or []
    return ctx[0].get("source") if ctx else None

def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 1.0


def part_consistency(c: Client, n: int, seed: int):
    rows = []
    for q in pick_questions(n, seed):
        recs = {"context": [], "chat": []}
        for rep in (0, 1, 2):
            recs["context"].append(c.context(q["question"], store=STORE, repeat=rep))
            recs["chat"].append(c.chat(q["question"], store=STORE, repeat=rep))
        if any(r is None for rs in recs.values() for r in rs):
            continue
        pairs = [(0, 1), (0, 2), (1, 2)]
        rows.append({"id": q["id"], "type": q["type"],
                     "chunk_jaccard_mean": round(sum(jaccard(chunk_ids(recs["context"][i]), chunk_ids(recs["context"][j])) for i, j in pairs) / 3, 3),
                     "answer_similarity_mean": round(sum(fuzz.ratio(answer_of(recs["chat"][i]), answer_of(recs["chat"][j])) for i, j in pairs) / 300, 3),
                     "chat_chunks_identical": len({frozenset(chunk_ids(r)) for r in recs["context"]}) == 1,
                     "identical_answers": len({answer_of(r) for r in recs["chat"]}) == 1})
    write_csv(config.RESULTS / "consistency.csv", rows)
    print(f"consistency: {len(rows)} questions, counter {c.count()}")


def part_paraphrase(c: Client, n: int, seed: int):
    fast = config.env("FAST_MODEL", required=not c.cache_only)
    pfile = config.BUILD / "paraphrases.json"
    para = json.loads(pfile.read_text(encoding="utf-8")) if pfile.exists() else {}
    rows = []
    for q in pick_questions(n, seed):
        if q["id"] not in para:
            if c.cache_only:
                continue
            para[q["id"]] = (llm.chat_json(fast, config.prompt("paraphrase").format(n=2, question=q["question"])) or [])[:2]
            pfile.write_text(json.dumps(para, indent=1, ensure_ascii=False), encoding="utf-8")
        orig_ctx, orig_chat = c.context(q["question"], store=STORE), c.chat(q["question"], store=STORE)
        for i, pq in enumerate(para[q["id"]]):
            pc, pa = c.context(pq, store=STORE), c.chat(pq, store=STORE)
            if None in (pc, pa, orig_ctx, orig_chat):
                continue
            rows.append({"id": q["id"], "type": q["type"], "paraphrase_no": i + 1, "paraphrase": pq,
                         "chunk_jaccard": round(jaccard(chunk_ids(orig_ctx), chunk_ids(pc)), 3),
                         "same_top_source": top_source(orig_ctx) == top_source(pc),
                         "answer_similarity": round(fuzz.ratio(answer_of(orig_chat), answer_of(pa)) / 100, 3)})
    write_csv(config.RESULTS / "paraphrase.csv", rows)
    print(f"paraphrase: {len(rows)} rows, counter {c.count()}")


def part_cold(c: Client, n: int, idle_min: int):
    """Probe after >= idle_min minutes of silence. Each probe has its own repeat index (100+i) so it is never served from cache."""
    path = config.RESULTS / "cold_start.csv"
    existing = list(csv.DictReader(open(path, encoding="utf-8", newline=""))) if path.exists() else []
    rows = existing
    for i in range(len(existing), n):
        if not c.cache_only:
            print(f"idle {idle_min} min before cold probe {i + 1}/{n} ...", flush=True)
            time.sleep(idle_min * 60)
        rec = c.context("What is retrieval-augmented generation?", store=STORE, repeat=100 + i)
        if rec is None:
            break
        rows.append({"probe": i + 1, "idle_min": idle_min, "status": rec["status"], "latency_s": rec["latency_s"], "timestamp": rec["timestamp"]})
        write_csv(path, rows)
    print(f"cold-start probes: {len(rows)}, counter {c.count()}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", required=True, choices=["contract", "consistency", "paraphrase", "cold"])
    ap.add_argument("--n", type=int, default=None, help="questions (consistency/paraphrase, default 10) or probes (cold, default 15)")
    ap.add_argument("--idle-min", type=int, default=16)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--cache-only", action="store_true")
    a = ap.parse_args()
    c = Client(cache_only=a.cache_only, max_parallel=2)
    if a.part == "contract":
        part_contract(c)
    elif a.part == "consistency":
        part_consistency(c, a.n or 10, a.seed)
    elif a.part == "paraphrase":
        part_paraphrase(c, a.n or 10, a.seed)
    else:
        part_cold(c, a.n or 15, a.idle_min)


if __name__ == "__main__":
    main()

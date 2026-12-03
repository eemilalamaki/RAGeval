"""Phase 3b: probe EVERY document once via /v1/context, then re-probe misses with a body sentence.

  python src/coverage.py [--limit N] [--cache-only]
Query 1: title + the first ~300 chars of the abstract. Query 2 (only for misses): a distinctive body sentence.
Outputs: data/raw/coverage.jsonl, results/coverage.csv, results/missing_documents.csv
A hit proves the document is AT LEAST PARTLY indexed.
"""
import argparse
import random
import re

from src import config
from src.client import Client, add_common_args
from src.common import file_num, load_documents, pages_by_file, write_csv


def abstract_query(title: str, pages: list[dict]) -> str:
    t = pages[0]["text"] if pages else ""
    m = re.search(r"abstract\W*(.{200,})", t, flags=re.I | re.S)
    body = m.group(1) if m else t
    body = re.sub(r"\s+", " ", body)[:300]
    return f"{title}. {body}".strip()


def body_sentence(pages: list[dict], rng: random.Random) -> str | None:
    mid = [p for p in pages[1:-2] if len(p["text"]) > 800] or [p for p in pages if len(p["text"]) > 800]
    cands = []
    for p in mid:
        for s in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", p["text"])):
            if 80 <= len(s) <= 250 and sum(c.isalpha() for c in s) / len(s) > 0.8 and "http" not in s:
                cands.append(s)
    return rng.choice(cands) if cands else None


def rank_of(rec, fname: str):
    ctx = ((rec or {}).get("response") or {}).get("contexts") or []
    for i, ch in enumerate(ctx, 1):
        if ch.get("source") == fname:
            return i, len(ctx)
    return None, len(ctx)


def main():
    ap = add_common_args(argparse.ArgumentParser())
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    titles = {d["Num"]: d["Title"] for d in load_documents()}
    pbf = pages_by_file()
    files = sorted(pbf)[: a.limit]
    c = Client(cache_only=a.cache_only, max_parallel=2)
    rows, missing = [], []
    for f in files:
        pages = pbf[f]
        has_text = sum(len(p["text"].strip()) for p in pages) > 500
        title = titles.get(file_num(f), f)
        q1 = abstract_query(title, pages) if has_text else title
        rec = c.context(q1, store="coverage")
        r1, k = rank_of(rec, f)
        r2, q2_used = None, False
        if r1 is None and rec is not None and has_text:
            q2 = body_sentence(pages, rng)
            if q2:
                q2_used = True
                r2, k = rank_of(c.context(q2, store="coverage"), f)
        row = {"file": f, "title": title, "has_text": has_text, "k": k, "rank_abstract": r1 or "",
               "reprobe_used": q2_used, "rank_body": r2 or "",
               "hit": r1 is not None or r2 is not None, "status": (rec or {}).get("status", "not_cached")}
        rows.append(row)
        if not row["hit"]:
            missing.append({**row, "group": "no_text_cannot_reprobe" if not has_text else "missed_both_probes"})
    write_csv(config.RESULTS / "coverage.csv", rows)
    write_csv(config.RESULTS / "missing_documents.csv", missing,
              ["file", "title", "group", "has_text", "rank_abstract", "rank_body", "status"])
    n_hit = sum(r["hit"] for r in rows)
    mrr = sum(1 / int(r["rank_abstract"] or r["rank_body"]) for r in rows if r["hit"]) / max(len(rows), 1)
    print(f"{n_hit}/{len(rows)} documents retrieved, MRR {mrr:.3f}, {len(missing)} missing; counter {c.count()}")


if __name__ == "__main__":
    main()

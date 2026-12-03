"""Stage 8: merge, deduplicate, balance, mark the human-review sample, write and hash the frozen test set.

  python src/build_testset.py [--no-embed]
Inputs : verified.jsonl, negatives.jsonl, data/manual_questions.csv (optional, hand-written)
Outputs: data/testset.csv, data/testset.json, data/testset.sha256, data/human_review.csv
After review, COMMIT these files and put the hash in the README BEFORE collecting responses.
manual_questions.csv columns: type,question,reference_answer,source_docs,source_pages,evidence_quote,answerable,difficulty
(source_docs / source_pages separated by '|'; page ref format 'file.pdf#12')
"""
import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter

from rapidfuzz import fuzz

import config
import llm
from common import file_num, load_documents, read_jsonl, write_csv

QUOTA = {"single_hop": 20, "numeric": 10, "multi_hop_single": 10, "multi_hop_cross": 10, "conceptual": 10,
         "metadata": 8, "unanswerable_oos": 5, "unanswerable_near_miss": 5, "false_premise": 6,
         "robustness_vague": 3, "robustness_typo": 3, "adversarial": 4}
FIELDS = ["id", "type", "question", "reference_answer", "source_docs", "source_pages", "answerable", "difficulty",
          "generation_method", "reworded", "evidence_quote", "verifier_verdict", "verifier_note", "human_reviewed", "base_id"]


def cos(a, b):
    d = sum(x * y for x, y in zip(a, b))
    return d / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) + 1e-9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-embed", action="store_true", help="dedupe with string similarity instead of Lehmus embeddings")
    ap.add_argument("--dup-threshold", type=float, default=0.90)
    ap.add_argument("--n-review", type=int, default=12)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    rng = random.Random(a.seed)

    cands = read_jsonl(config.BUILD / "verified.jsonl") + read_jsonl(config.BUILD / "negatives.jsonl")
    cat = {d["Num"]: d["Category"] for d in load_documents()}

    def doc_cat(c):
        return cat.get(file_num(c["source_docs"][0]), "") if c.get("source_docs") else ""

    # dedupe
    rng.shuffle(cands)
    if a.no_embed:
        sim = lambda x, y: fuzz.ratio(x["question"].lower(), y["question"].lower()) / 100
        kept = []
        for c in cands:
            if not any(sim(c, k) >= a.dup_threshold for k in kept if k["type"] == c["type"]):
                kept.append(c)
    else:
        embs = llm.embed([c["question"] for c in cands])
        kept, kept_e = [], []
        for c, e in zip(cands, embs):
            dup = (not c.get("base_id")) and any(
                cos(e, ke) >= a.dup_threshold
                for ke, kc in zip(kept_e, kept) if kc["type"] == c["type"])
            if not dup:
                kept.append(c)
                kept_e.append(e)
    print(f"dedup: {len(cands)} -> {len(kept)}")

    # balance: fill quota per type, spreading over documents/categories (prefer least-used category)
    final, cat_use, doc_use = [], Counter(), Counter()
    for t, n in QUOTA.items():
        pool = [c for c in kept if c["type"] == t]
        picked = []
        while pool and len(picked) < n:
            pool.sort(key=lambda c: (cat_use[doc_cat(c)], doc_use[c["source_docs"][0] if c.get("source_docs") else ""]))
            c = pool.pop(0)
            picked.append(c)
            cat_use[doc_cat(c)] += 1
            doc_use[c["source_docs"][0] if c.get("source_docs") else ""] += 1
        if len(picked) < n:
            print(f"WARNING: {t}: only {len(picked)}/{n}")
        final += picked

    # hand-written questions
    mp = config.DATA / "manual_questions.csv"
    if mp.exists():
        for i, r in enumerate(csv.DictReader(open(mp, encoding="utf-8"))):
            final.append({
                "id": "m" + hashlib.sha1(r["question"].encode()).hexdigest()[:8], "type": r["type"],
                "question": r["question"], "reference_answer": r.get("reference_answer", ""),
                "source_docs": [x for x in r.get("source_docs", "").split("|") if x],
                "source_pages": [x for x in r.get("source_pages", "").split("|") if x],
                "evidence_quote": r.get("evidence_quote", ""), "answerable": r.get("answerable", "yes"),
                "difficulty": r.get("difficulty", "hard"), "generation_method": "manual", "reworded": False,
                "verifier_verdict": "author", "verifier_note": "written by hand from the PDF", "base_id": ""})
        print("manual questions added")
    else:
        print("NOTE: data/manual_questions.csv not found (plan: ~8 hand-written table/figure/low-text questions)")

    # human review sample (non-manual, non-variant items)
    reviewable = [c for c in final if c["generation_method"] != "manual" and not c.get("base_id")]
    review_ids = {c["id"] for c in rng.sample(reviewable, min(a.n_review, len(reviewable)))}
    rows = []
    for c in final:
        rows.append({**c, "base_id": c.get("base_id", ""),
                     "source_docs": "|".join(c.get("source_docs", [])), "source_pages": "|".join(c.get("source_pages", [])),
                     "reworded": "yes" if c.get("reworded") else "no", "human_reviewed": "yes" if c["id"] in review_ids else "no"})
    write_csv(config.TESTSET_CSV, rows, FIELDS)
    config.TESTSET_JSON.write_text(json.dumps(
        [{k: r.get(k, "") for k in FIELDS} for r in rows], indent=1, ensure_ascii=False), encoding="utf-8")
    h = hashlib.sha256(config.TESTSET_CSV.read_bytes()).hexdigest()
    (config.DATA / "testset.sha256").write_text(h + "  data/testset.csv\n")
    write_csv(config.DATA / "human_review.csv",
              [{"id": r["id"], "type": r["type"], "question": r["question"], "reference_answer": r["reference_answer"],
                "evidence_quote": r["evidence_quote"], "question_ok (y/n)": "", "reference_ok (y/n)": "", "notes": ""}
               for r in rows if r["human_reviewed"] == "yes"])
    print(f"testset: {len(rows)} questions, sha256 {h}")
    print(Counter(r["type"] for r in rows))


if __name__ == "__main__":
    main()

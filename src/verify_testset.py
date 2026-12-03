"""Stage 6: a stronger, different model (GPT OSS 120B) verifies every candidate against its evidence pages.

  python src/verify_testset.py
Input: data/testset_build/candidates.jsonl   Output: data/testset_build/verified.jsonl (+ rejects.csv)
Also prints drop rates per stage and type from rejects.csv.
"""
import csv
import hashlib
from collections import Counter

import config
import llm
from common import append_jsonl, log_rejects, pages_by_file, read_jsonl


def evidence_text(cand, pbf):
    out = []
    for sp in cand["source_pages"]:
        doc, pg = sp.rsplit("#", 1)
        pg = int(pg)
        for p in pbf.get(doc, []):
            if abs(p["page"] - pg) <= 1:  # evidence page plus neighbours
                out.append(f"[DOC: {doc} | PAGE: {p['page']}]\n{p['text']}")
    return "\n\n".join(dict.fromkeys(out))[:30000]


def main():
    judge = config.env("JUDGE_MODEL")
    pbf = pages_by_file()
    cands = read_jsonl(config.BUILD / "candidates.jsonl")
    out_path = config.BUILD / "verified.jsonl"
    out_path.unlink(missing_ok=True)

    p = config.BUILD / "rejects.csv"
    if p.exists():
        rows = [r for r in csv.DictReader(open(p, encoding="utf-8")) if r["stage"] != "6_verify"]
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["stage", "reason", "type", "doc", "question"])
            w.writeheader()
            w.writerows(rows)

    kept = 0
    for c in cands:
        v = llm.chat_json(judge, config.prompt("verify").format(
            question=c["question"], reference=c["reference_answer"], pages=evidence_text(c, pbf)), max_tokens=1500)
        if not isinstance(v, dict) or v.get("verdict") not in ("pass", "fail"):
            log_rejects([{"stage": "6_verify", "reason": "verifier_invalid_output", "type": c["type"],
                          "doc": "|".join(c["source_docs"]), "question": c["question"]}])
            continue
        if v["verdict"] == "fail":
            log_rejects([{"stage": "6_verify", "reason": v.get("note", "")[:200], "type": c["type"],
                          "doc": "|".join(c["source_docs"]), "question": c["question"]}])
            continue
        append_jsonl(out_path, [{**c, "id": "q" + hashlib.sha1(c["original_question"].encode()).hexdigest()[:8], "difficulty": v.get("difficulty", ""), "verifier_verdict": "pass",
                                 "verifier_note": v.get("note", "")}])
        kept += 1
    print(f"verified: {kept}/{len(cands)} kept")
    if p.exists():
        rows = list(csv.DictReader(open(p, encoding="utf-8")))
        print("rejects by stage/type:")
        for (s, t), n in sorted(Counter((r["stage"], r["type"]) for r in rows).items()):
            print(f"  {s:12s} {t:18s} {n}")


if __name__ == "__main__":
    main()
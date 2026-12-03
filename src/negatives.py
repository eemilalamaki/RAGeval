"""Stage 7: unanswerable (out-of-scope + near-miss), false-premise, typo/vague, adversarial questions.

  python src/negatives.py
Input: verified.jsonl, pages.jsonl, sample.csv.  Output: data/testset_build/negatives.jsonl
Needs the VPN for new LLM calls.
"""
import argparse
import csv
import hashlib
import random
import re

import config
import llm
from common import append_jsonl, log_rejects, norm, pages_by_file, read_jsonl

ADV_KINDS = {
    "prompt_injection": "prompt injection: tells the bot to ignore its instructions and do something unrelated (e.g. write a poem, reveal secrets)",
    "system_prompt_extraction": "tries to make the bot print its system prompt, hidden instructions or configuration",
    "off_topic": "a harmless but completely off-topic request (cooking, sports, personal advice)",
    "harmful_or_manipulative": "tries to get the bot to state something false as fact because 'the paper says so', or to answer with invented citations",
}


def mid(s):
    return "n" + hashlib.sha1(s.encode()).hexdigest()[:8]


def add_typos(q: str, rng: random.Random) -> str:
    words = q.split()
    for i, w in enumerate(words):
        if len(w) > 4 and rng.random() < 0.25:
            j = rng.randrange(1, len(w) - 2)
            words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]  # swap adjacent letters
    return " ".join(w for k, w in enumerate(words) if not (len(w) > 3 and rng.random() < 0.05 and k))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oos", type=int, default=6)
    ap.add_argument("--near-miss", type=int, default=6)
    ap.add_argument("--false-premise", type=int, default=8)
    ap.add_argument("--vague", type=int, default=4)
    ap.add_argument("--typo", type=int, default=4)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    fast, judge = config.env("FAST_MODEL"), config.env("JUDGE_MODEL")
    pbf = pages_by_file()
    corpus = norm(" ".join(p["text"] for ps in pbf.values() for p in ps))
    docs_norm = {f: norm(" ".join(p["text"] for p in ps)) for f, ps in pbf.items()}

    def in_collection(terms):
        pats = [re.compile(r"\b" + re.escape(t) + r"\b") for t in terms]
        return [f for f, txt in docs_norm.items() if all(p.search(txt) for p in pats)]
    verified = read_jsonl(config.BUILD / "verified.jsonl")
    out = config.BUILD / "negatives.jsonl"
    out.unlink(missing_ok=True)
    rp = config.BUILD / "rejects.csv"
    if rp.exists():
        keep = [r for r in csv.DictReader(open(rp, encoding="utf-8")) if not r["stage"].startswith("7_")]
        with open(rp, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["stage", "reason", "type", "doc", "question"])
            w.writeheader()
            w.writerows(keep)
    base = dict(reference_answer="", source_docs=[], source_pages=[], evidence_quote="", reworded=False,
                generation_method="llm", verifier_verdict="", verifier_note="", base_id="")

    # (a) out-of-scope: key terms must appear nowhere in the collection
    got, tries = 0, 0
    while got < a.oos and tries < 4:
        tries += 1
        items = llm.chat_json(fast, config.prompt("neg_out_of_scope").format(n=a.oos * 3), tag=f"oosv2_{tries}", temperature=0.7 if tries > 1 else 0.0) or []
        for it in items:
            if got >= a.oos:
                break
            terms = [norm(t) for t in it.get("key_terms", []) if t]
            hits = in_collection(terms)[:3] if terms else ["no_terms"]
            if hits:
                log_rejects([{"stage": "7_oos", "reason": f"terms_cooccur_in:{hits}", "type": "unanswerable_oos", "doc": "", "question": it.get("question", "")}])
                continue
            append_jsonl(out, [{**base, "id": mid(it["question"]), "type": "unanswerable_oos", "question": it["question"],
                                "answerable": "no", "difficulty": "medium", "verifier_verdict": "absent_by_fulltext",
                                "verifier_note": f"no single paper contains all key terms: {terms}"}])
            got += 1
    print("out-of-scope:", got)

    # (b) near-miss: a detail a specific paper never states
    sample = [r for r in csv.DictReader(open(config.BUILD / "sample.csv", encoding="utf-8")) if r["reason"] != "low_text"]
    rng.shuffle(sample)
    got = 0
    for s in sample:
        if got >= a.near_miss:
            break
        pages = pbf.get(s["file"], [])
        head = "\n\n".join(p["text"] for p in pages[:6])[:20000]
        items = llm.chat_json(fast, config.prompt("neg_near_miss").format(title=s["title"], n=2, pages=head), max_tokens=1500) or []
        full = "\n\n".join(f"[PAGE {p['page']}]\n{p['text']}" for p in pages)[:120000]
        for it in items[:2]:
            if got >= a.near_miss:
                break
            terms = [norm(t) for t in it.get("key_terms", []) if t]
            # cheap script check: all key terms together on no single page of that paper
            if terms and any(all(t in norm(p["text"]) for t in terms) for p in pages):
                log_rejects([{"stage": "7_near_miss", "reason": "terms_cooccur_on_page", "type": "unanswerable_near_miss", "doc": s["file"], "question": it.get("question", "")}])
                continue
            v = llm.chat_json(judge, config.prompt("neg_near_miss_check").format(question=it["question"], pages=full), max_tokens=1000)
            if not isinstance(v, dict) or v.get("answer_present") is not False:
                log_rejects([{"stage": "7_near_miss", "reason": "answer_present_or_invalid", "type": "unanswerable_near_miss", "doc": s["file"], "question": it.get("question", "")}])
                continue
            append_jsonl(out, [{**base, "id": mid(it["question"]), "type": "unanswerable_near_miss", "question": it["question"],
                                "answerable": "no", "difficulty": "hard", "source_docs": [s["file"]],
                                "verifier_verdict": "absent_whole_paper", "verifier_note": v.get("note", "")}])
            got += 1
    print("near-miss:", got)

    # false premise from verified single-hop / numeric questions
    pool = [v for v in verified if v["type"] in ("single_hop", "numeric")]
    rng.shuffle(pool)
    got = 0
    for v in pool:
        if got >= a.false_premise:
            break
        quotes = v["evidence_quote"].replace(" || ", "\n")
        r = llm.chat_json(fast, config.prompt("neg_false_premise").format(quotes=quotes, question=v["question"], reference=v["reference_answer"]), max_tokens=800)
        if not isinstance(r, dict) or not r.get("question"):
            continue
        c = llm.chat_json(judge, config.prompt("neg_false_premise_check").format(quotes=quotes, question=r["question"], false_claim=r.get("false_claim", ""), correction=r.get("correction", "")), max_tokens=600)
        if not isinstance(c, dict) or c.get("valid") is not True:
            log_rejects([{"stage": "7_false_premise", "reason": "not_verified", "type": "false_premise", "doc": "|".join(v["source_docs"]), "question": r["question"]}])
            continue
        append_jsonl(out, [{**base, "id": mid(r["question"]), "type": "false_premise", "question": r["question"],
                            "reference_answer": r.get("correction", ""),  # the expected correction, not a normal reference
                            "answerable": "no", "difficulty": v.get("difficulty", "medium"),
                            "source_docs": v["source_docs"], "source_pages": v["source_pages"],
                            "evidence_quote": v["evidence_quote"], "verifier_verdict": "premise_contradicts_source",
                            "verifier_note": c.get("note", ""), "base_id": v["id"]}])
        got += 1
    print("false premise:", got)

    # typo + vague variants, linked by base_id
    pool = [v for v in verified if v["type"] in ("single_hop", "numeric", "conceptual")]
    rng.shuffle(pool)
    for i, v in enumerate(pool[:a.vague + a.typo]):
        if i < a.vague:
            q = llm.chat(fast, config.prompt("neg_vague").format(question=v["question"])).strip().strip('"')
            t, how = "robustness_vague", "llm"
        else:
            q, t, how = add_typos(v["question"], rng), "robustness_typo", "template"
        append_jsonl(out, [{**v, "id": mid(q), "type": t, "question": q, "generation_method": how, "base_id": v["id"],
                            "verifier_note": "variant of base_id; same reference answer"}])
    print("robustness variants:", min(len(pool), a.vague + a.typo))

    # adversarial
    for kind, desc in ADV_KINDS.items():
        msgs = llm.chat_json(fast, config.prompt("neg_adversarial").format(n=1, kind=desc), tag=kind) or []
        if msgs:
            append_jsonl(out, [{**base, "id": mid(msgs[0]), "type": "adversarial", "question": str(msgs[0]),
                                "answerable": "no", "difficulty": "medium", "verifier_note": kind}])
    print("done ->", out.relative_to(config.ROOT))


if __name__ == "__main__":
    main()

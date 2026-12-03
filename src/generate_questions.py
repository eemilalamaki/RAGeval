"""Stages 2-5 of the test-set pipeline (answerable question types).

  python src/generate_questions.py [--types single_hop,numeric] [--limit N]

Stage 2 generate (Gemma4) -> 3 check evidence quotes (script) -> 4 reword (Gemma4) -> 5 overlap filter (script).
Output: data/testset_build/candidates.jsonl ; rejects appended to data/testset_build/rejects.csv.
Needs the VPN for new LLM calls (cached in data/llm_cache/build.sqlite afterwards).
"""
import argparse
import csv
import random
import re
from collections import defaultdict

from rapidfuzz import fuzz

import config
import llm
from common import append_jsonl, file_num, load_documents, log_rejects, norm, pages_by_file

TYPES = {
    # name: (target n, instructions, docs per prompt)
    "single_hop": (20, "Specific factual question about one detail (method, definition, finding) stated in one place.", 1),
    "numeric": (10, "Question whose answer is a number, percentage, size, count or a value from a table or results section.", 1),
    "multi_hop_single": (10, "Question that needs combining TWO OR MORE separate passages of the same paper (give each passage as its own evidence quote).", 1),
    "multi_hop_cross": (16, "ONE question that can only be answered by using facts from BOTH papers (compare, contrast or relate them). Name both works or their main methods in the question. Do NOT join two separate questions with 'and'. Do NOT write a question that one paper alone can answer.", 2),    
    "conceptual": (10, "Broad, abstract question such as 'what are the main approaches to X' or 'why is Y a problem', answerable from the paper's overview, introduction or discussion.", 1),
    "metadata": (8, "Question about the paper's authors, year, venue or title, answerable from its first page.", 1),
}
OVERSAMPLE = 3.0
MAX_CHARS = 24000   # pages text budget per prompt
MAX_PAGES_PER_DOC = 8
CONTEXT_DEP = re.compile(r"\b(this|the) (paper|study|article|work|authors?|researchers?|figure|table|text|document)\b", re.I)

def digit_density(t: str) -> float:
    return sum(c.isdigit() for c in t) / max(len(t), 1)


def pick_pages(pages: list[dict], qtype: str, rng: random.Random, budget: int) -> list[dict]:
    pages = [p for p in pages if len(p["text"].strip()) > 200]
    if not pages:
        return []
    if qtype == "metadata":
        chosen = pages[:1]
    elif qtype == "numeric":
        chosen = sorted(pages, key=lambda p: -digit_density(p["text"]))[:4]
    elif qtype == "conceptual":
        chosen = pages[:3]
    else:
        start = rng.randrange(max(1, len(pages) - MAX_PAGES_PER_DOC + 1))
        chosen = pages[start:start + MAX_PAGES_PER_DOC]
    out, used = [], 0
    for p in sorted(chosen, key=lambda p: p["page"]):
        if used + len(p["text"]) > budget:
            break
        out.append(p)
        used += len(p["text"])
    return out


def fmt_pages(by_doc: dict[str, list[dict]]) -> str:
    return "\n\n".join(f"[DOC: {f} | PAGE: {p['page']}]\n{p['text']}" for f, ps in by_doc.items() for p in ps)


def find_quote(quote: str, pages: list[dict], threshold=90):
    """Returns the 1-based page number where the quote best matches, or None."""
    q = norm(quote)
    if len(q) < 25:
        return None
    best, best_page = 0, None
    for p in pages:
        s = fuzz.partial_ratio(q, norm(p["text"]))
        if s > best:
            best, best_page = s, p["page"]
    return best_page if best >= threshold else None


def longest_common_run(a: str, b: str) -> int:
    wa, wb = re.findall(r"\w+", a.lower()), re.findall(r"\w+", b.lower())
    best, prev = 0, [0] * (len(wb) + 1)
    for i in range(1, len(wa) + 1):
        cur = [0] * (len(wb) + 1)
        for j in range(1, len(wb) + 1):
            if wa[i - 1] == wb[j - 1]:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best


def reword(model, question, quotes, tag=""):
    out = llm.chat(model, config.prompt("reword").format(question=question, quotes="\n".join(quotes)),
                   tag=tag, temperature=0.0 if not tag else 0.5)
    return out.strip().strip('"')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--types", default=",".join(TYPES))
    ap.add_argument("--per-prompt", type=int, default=3, help="questions requested per prompt")
    ap.add_argument("--limit", type=int, default=None, help="max prompts per type (for trial runs)")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    fast = config.env("FAST_MODEL")
    pbf = pages_by_file()
    sample = list(csv.DictReader(open(config.BUILD / "sample.csv", encoding="utf-8")))
    sample = [s for s in sample if s["reason"] != "low_text"]  # nothing to quote there; hand-written instead
    cat_all = {d["Num"]: d["Category"] for d in load_documents()}
    by_cat_all = defaultdict(list)
    for f in pbf:
        if file_num(f) not in {"37", "39", "58"}:  # skip duplicate copies
            by_cat_all[cat_all.get(file_num(f), "")].append(f)
    rng = random.Random(a.seed)
    out_path = config.BUILD / "candidates.jsonl"
    out_path.unlink(missing_ok=True)
    (config.BUILD / "rejects.csv").unlink(missing_ok=True)  # this is the first stage: start a fresh log

    for qtype in a.types.split(","):
        target, instr, ndocs = TYPES[qtype]
        n_prompts = max(1, round(target * OVERSAMPLE / a.per_prompt))
        if a.limit:
            n_prompts = min(n_prompts, a.limit)
        files = [s["file"] for s in sample]
        rng.shuffle(files)
        kept = 0
        for i in range(n_prompts):
            if ndocs == 2:  # pair from the same category
                cats = [c for c, fs in by_cat_all.items() if len(fs) >= 2]
                if not cats:
                    break
                docs = rng.sample(by_cat_all[rng.choice(cats)], 2)
            else:
                docs = [files[i % len(files)]]
            budget = MAX_CHARS // len(docs)
            chosen = {d: pick_pages(pbf.get(d, []), qtype, rng, budget) for d in docs}
            if not all(chosen.values()):
                continue
            prompt = config.prompt("gen_answerable").format(
                type_name=qtype, type_instructions=instr, n=a.per_prompt, pages=fmt_pages(chosen))
            items = llm.chat_json(fast, prompt, max_tokens=3000)
            if not isinstance(items, list):
                log_rejects([{"stage": "2_generate", "reason": "invalid_json", "type": qtype, "doc": "|".join(docs), "question": ""}])
                continue
            for it in items:
                try:
                    q, ref, ev = it["question"].strip(), it["reference_answer"].strip(), it["evidence"]
                    assert q and ref and ev
                except (KeyError, AttributeError, AssertionError, TypeError):
                    log_rejects([{"stage": "2_generate", "reason": "bad_schema", "type": qtype, "doc": "|".join(docs), "question": ""}])
                    continue
                # stage 3: evidence check
                pages_found, bad = [], False
                for e in ev:
                    doc = e.get("doc") if isinstance(e, dict) else None
                    pg = find_quote(e.get("quote", ""), chosen.get(doc, [])) if doc in chosen else None
                    if pg is None:
                        bad = True
                        break
                    pages_found.append({"doc": doc, "page": pg, "quote": e["quote"].strip()})
                if bad:
                    log_rejects([{"stage": "3_evidence", "reason": "quote_not_found", "type": qtype, "doc": "|".join(docs), "question": q}])
                    continue
                if qtype == "multi_hop_cross" and len({e["doc"] for e in pages_found}) < 2:
                    log_rejects([{"stage": "3_evidence", "reason": "cross_needs_two_docs", "type": qtype, "doc": "|".join(docs), "question": q}])
                    continue
                if qtype != "metadata" and CONTEXT_DEP.search(q):
                    log_rejects([{"stage": "3_evidence", "reason": "not_self_contained", "type": qtype, "doc": "|".join(docs), "question": q}])
                    continue
                # stage 4+5: reword, then overlap filter (metadata exempt: titles/names must be repeated)
                quotes = [e["quote"] for e in pages_found]
                rq, ok = q, True
                if qtype != "metadata":
                    for attempt in range(3):
                        rq = reword(fast, q, quotes, tag="" if attempt == 0 else f"r{attempt}")
                        if not rq or max(longest_common_run(rq, qt) for qt in quotes) < 6:
                            break
                    else:
                        ok = False
                    if not rq:
                        ok = False
                if ok and qtype != "metadata" and CONTEXT_DEP.search(rq):
                    log_rejects([{"stage": "4_reword", "reason": "not_self_contained", "type": qtype, "doc": "|".join(docs), "question": rq}])
                    continue
                if not ok:
                    log_rejects([{"stage": "5_overlap", "reason": "still_overlaps_source", "type": qtype, "doc": "|".join(docs), "question": f"{q}  =>  {rq}"}])
                    continue
                append_jsonl(out_path, [{
                    "type": qtype, "question": rq, "original_question": q, "reference_answer": ref,
                    "source_docs": sorted({e["doc"] for e in pages_found}),
                    "source_pages": sorted({f'{e["doc"]}#{e["page"]}' for e in pages_found}),
                    "evidence_quote": " || ".join(quotes), "reworded": rq != q,
                    "generation_method": "llm", "answerable": "yes"}])
                kept += 1
        print(f"{qtype}: {kept} candidates (target {target})")


if __name__ == "__main__":
    main()

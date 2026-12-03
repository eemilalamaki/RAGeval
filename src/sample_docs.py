"""Step 9: extract text per page of ALL PDFs, compare the file list with the sheet,
list low-text documents, and sample ~30 documents stratified by category.

Outputs:
  data/testset_build/pages.jsonl        (gitignored)
  data/testset_build/sample.csv         sampled documents
  results/low_text_documents.csv
  results/papers_vs_sheet.csv           missing / extra / duplicate numbers, file sizes
"""
import argparse
import json
import random
from collections import Counter, defaultdict

import fitz  # PyMuPDF

import config
from common import file_num, load_documents, write_csv

LOW_TEXT_CHARS_PER_PAGE = 300
DUPLICATE_COPIES = {"37", "39", "58"}

def extract_all() -> list[dict]:
    files = sorted(p for p in config.PAPERS.rglob("*") if p.suffix.lower() == ".pdf")
    if not files:
        raise SystemExit("no PDFs in papers/: run src/fetch_data.py --papers")
    stats = []
    with open(config.PAGES_JSONL, "w", encoding="utf-8") as out:
        for f in files:
            try:
                doc = fitz.open(f)
            except Exception as e:  # unreadable PDF is itself a finding
                stats.append({"file": f.name, "pages": 0, "chars": 0, "size_kb": f.stat().st_size // 1024,
                              "error": type(e).__name__})
                continue
            chars = 0
            for i, page in enumerate(doc, 1):
                t = page.get_text()
                chars += len(t.strip())
                out.write(json.dumps({"file": f.name, "page": i, "text": t}, ensure_ascii=False) + "\n")
            stats.append({"file": f.name, "pages": len(doc), "chars": chars,
                          "size_kb": f.stat().st_size // 1024, "error": ""})
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-sample", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    docs = load_documents()
    by_num = {d["Num"]: d for d in docs}

    stats = extract_all()
    write_csv(config.RESULTS / "file_stats.csv", stats)

    # low-text documents
    low = [s for s in stats if s["pages"] == 0 or s["chars"] / max(s["pages"], 1) < LOW_TEXT_CHARS_PER_PAGE]
    write_csv(config.RESULTS / "low_text_documents.csv",
              [{**s, "chars_per_page": round(s["chars"] / max(s["pages"], 1)),
                "title": by_num.get(file_num(s["file"]), {}).get("Title", "")} for s in low],
              ["file", "title", "pages", "chars", "chars_per_page", "size_kb", "error"])

    # sheet vs files
    nums_files = Counter(file_num(s["file"]) for s in stats)
    rows = []
    for d in docs:
        n = nums_files.get(d["Num"], 0)
        if n != 1:
            rows.append({"kind": "missing_file" if n == 0 else "multiple_files", "num": d["Num"],
                         "detail": d["Title"], "url": d["URL"]})
    for s in stats:
        if file_num(s["file"]) not in by_num:
            rows.append({"kind": "extra_file", "num": file_num(s["file"]) or "", "detail": s["file"], "url": ""})
    for num, c in Counter(d["Num"] for d in docs).items():
        if c > 1:
            rows.append({"kind": "duplicate_num_in_sheet", "num": num, "detail": f"{c} rows", "url": ""})
    write_csv(config.RESULTS / "papers_vs_sheet.csv", rows, ["kind", "num", "detail", "url"])

    # sample stratified by category + largest + low-text files
    rng = random.Random(a.seed)
    cats = defaultdict(list)
    for s in stats:
        if s["file"] in {l["file"] for l in low}:
            continue
        if file_num(s["file"]) in DUPLICATE_COPIES:
            continue
        d = by_num.get(file_num(s["file"]))
        cats[d["Category"] if d else "unknown"].append(s)
    chosen, order = {}, sorted(cats)
    # round-robin over categories so small ones are represented
    while len(chosen) < a.n_sample and any(cats[c] for c in order):
        for c in order:
            if cats[c] and len(chosen) < a.n_sample:
                s = cats[c].pop(rng.randrange(len(cats[c])))
                chosen[s["file"]] = {**s, "reason": "category"}
    for s in [s for s in sorted(stats, key=lambda s: -s["size_kb"])
              if file_num(s["file"]) not in DUPLICATE_COPIES][:3]:
        chosen.setdefault(s["file"], {**s, "reason": "largest"})
    for s in low:
        chosen.setdefault(s["file"], {**s, "reason": "low_text"})
    out = [{**v, "num": file_num(k), "category": by_num.get(file_num(k), {}).get("Category", ""),
            "title": by_num.get(file_num(k), {}).get("Title", "")} for k, v in chosen.items()]
    write_csv(config.BUILD / "sample.csv", out)
    print(f"{len(stats)} PDFs, {len(low)} low-text, {len(rows)} sheet/file mismatches, {len(out)} sampled")


if __name__ == "__main__":
    main()

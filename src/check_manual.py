import csv
from pathlib import Path

from rapidfuzz import fuzz

from common import norm, pages_by_file

path = Path(__file__).resolve().parent.parent / "data" / "manual_questions.csv"
pbf = pages_by_file()

with open(path, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        doc, pg = r["source_pages"].split("|")[0].rsplit("#", 1)
        if doc not in pbf:
            print("MISSING DOC:", doc)
            continue
        q = norm(r["evidence_quote"])
        score, page = max((fuzz.partial_ratio(q, norm(p["text"])), p["page"]) for p in pbf[doc])
        flag = "ok" if str(page) == pg and score >= 85 else "CHECK"
        print(f"{flag:5} claimed p{pg:>3} | best p{page:>3} | score {score:3.0f} | {r['question'][:55]}")
import re
from rapidfuzz import fuzz
import config
from common import load_documents, file_num

def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()

docs = load_documents()
bad = []
for p in sorted(config.PAPERS.rglob("*.pdf")):
    n = file_num(p.name)
    title = norm(re.sub(r"^\s*\d+\s*-\s*", "", p.stem))
    best = max(docs, key=lambda d: fuzz.ratio(title, norm(d["Title"])))
    score = fuzz.ratio(title, norm(best["Title"]))
    if best["Num"] != n:
        bad.append((n, best["Num"], round(score), p.name[:60]))
print("files whose best-matching sheet row has a different Num:", len(bad))
for b in bad[:12]:
    print(b)
print("lowest-confidence matches:", sorted(bad, key=lambda x: x[2])[:5])
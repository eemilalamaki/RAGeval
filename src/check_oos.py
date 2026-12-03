import ast
import config
from common import norm, pages_by_file, read_jsonl
import re

docs = {f: norm(" ".join(p["text"] for p in ps)) for f, ps in pages_by_file().items()}
for x in read_jsonl(config.BUILD / "negatives.jsonl"):
    if x["type"] != "unanswerable_oos":
        continue
    terms = ast.literal_eval(x["verifier_note"].split(": ", 1)[1])
    counts = {t: sum(bool(re.search(r"\b" + re.escape(t) + r"\b", d)) for d in docs.values()) for t in terms}
    words = {w: sum(bool(re.search(r"\b" + re.escape(w) + r"\b", d)) for d in docs.values())
             for t in terms for w in t.split() if len(w) > 5}
    print(x["question"][:70], counts, words)
import json
import re

import pandas as pd

from src.analyze import load

d = load()
t = pd.read_csv("data/testset.csv").set_index("id")
ctx = {}
for line in open("data/raw/context.jsonl", encoding="utf-8"):
    r = json.loads(line)
    if r["repeat"] == 0 and r["variant"] == "" and r["status"] == 200:
        ctx[r["payload"]["query"]] = r["response"]["contexts"]

norm = lambda s: re.sub(r"\W+", "", str(s).lower())
for i in d[(d.page_recall == 0) & (d.label == "correct")].id:
    q = t.loc[i, "question"]
    ev = norm(t.loc[i, "evidence_quote"])[:60]
    hits = [c["source"][:40] for c in ctx.get(q, []) if ev and ev in norm(c["text"])]
    print(i, t.loc[i, "type"], "quote_in_context" if hits else "NOT_in_context", hits[:2])
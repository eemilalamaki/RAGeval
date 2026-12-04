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


def gold(sp):
    out = set()
    for part in str(sp).split("|"):
        doc, _, pg = part.rpartition("#")
        for x in re.findall(r"\d+", pg):
            out.add((doc.split(" - ")[0].strip(), int(x)))
    return out


rows = []
for i in d.id:
    q = t.loc[i, "question"]
    g = gold(t.loc[i, "source_pages"])
    got = {(c["source"].split(" - ")[0].strip(), c["page"]) for c in ctx.get(q, [])}
    row = {"id": i, "type": t.loc[i, "type"]}
    # s is added to the GOLD page: s-1 means retrieved page = gold page - 1 (chunk labelled with start page)
    for s in (-1, 0, 1):
        row[f"s{s}"] = sum((doc, p + s) in got for doc, p in g) / len(g) if g else None
    row["tol"] = sum(any((doc, p + s) in got for s in (-1, 0, 1)) for doc, p in g) / len(g) if g else None
    rows.append(row)
o = pd.DataFrame(rows)
print(o[["s-1", "s0", "s1"]].mean().round(3).to_string())
fixed = o[(o["s-1"] > o["s0"])]
print("rows where shift -1 raises page recall:", len(fixed))
print(fixed.groupby("type").size().to_string())
o.to_csv("results/page_offset_check.csv", index=False)

print(fixed.id.tolist())
m = o.merge(d[["id", "label"]], on="id")
for col in ("s0", "tol"):
    b = pd.cut(m[col], [-0.01, 0, 0.99, 1], labels=["none", "some", "all"])
    print(col)
    print(pd.crosstab(b, m.label, margins=True))
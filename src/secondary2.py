import json
import re

import pandas as pd

from src.analyze import load

d = load()
t = pd.read_csv("data/testset.csv").set_index("id")
ctx, chat = {}, {}
for line in open("data/raw/context.jsonl", encoding="utf-8"):
    r = json.loads(line)
    if r["repeat"] == 0 and r["variant"] == "" and r["status"] == 200:
        ctx[r["payload"]["query"]] = r["response"]["contexts"]
for line in open("data/raw/chat.jsonl", encoding="utf-8"):
    r = json.loads(line)
    if r["repeat"] == 0 and r["variant"] == "" and r["status"] == 200:
        chat[r["payload"]["messages"][0]["content"]] = r["response"].get("contexts", [])

norm = lambda s: re.sub(r"\W+", "", str(s).lower())
for i in d[(d.page_recall == 0) & (d.label == "correct")].id:
    q = t.loc[i, "question"]
    ev = norm(t.loc[i, "evidence_quote"])[:60]
    a = {c["text"] for c in ctx.get(q, [])}
    b = {c["text"] for c in chat.get(q, [])}
    jac = round(len(a & b) / len(a | b), 2) if a | b else None
    pages = [(c["source"][:10], c["page"]) for c in ctx.get(q, []) if ev and ev in norm(c["text"])]
    print(i, "| gold:", str(t.loc[i, "source_pages"])[:70], "| quote at:", pages[:2], "| chat-vs-context jaccard:", jac)
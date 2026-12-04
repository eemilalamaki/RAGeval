import argparse
import re

import pandas as pd

from src import config
from src.evaluate_ragas import load_chat, truthy

DUP = {37: 17, 39: 28, 58: 43}


def did(s):
    m = re.match(r"\s*(\d+)\s*-", str(s))
    if not m:
        return None
    n = int(m.group(1))
    return DUP.get(n, n)


def gold_pairs(pages):
    out = set()
    for p in str(pages).split("|"):
        if "#" in p:
            d, pg = p.rsplit("#", 1)
            try:
                out.add((did(d), int(pg)))
            except ValueError:
                pass
    return out


def page_of(c, off):
    try:
        return int(float(c["page"])) + off
    except (KeyError, TypeError, ValueError):
        return None


def score(T, chat, off):
    rows = []
    for _, q in T.iterrows():
        r = chat.get(q.question)
        if r is None:
            continue
        ch = r["contexts"]
        docs = [did(c["source"]) for c in ch]
        pairs = [(did(c["source"]), page_of(c, off)) for c in ch]
        gd = {did(x) for x in str(q.source_docs).split("|")}
        gp = gold_pairs(q.source_pages)
        rank = next((i + 1 for i, d in enumerate(docs) if d in gd), None)
        concept = q.type == "conceptual"
        rows.append({
            "id": q.id, "type": q.type, "n_chunks": len(ch),
            "distinct_texts": len({c["text"] for c in ch}),
            "doc_recall": len(gd & set(docs)) / len(gd),
            "page_recall": len(gp & set(pairs)) / len(gp) if gp else float("nan"),
            "doc_precision": float("nan") if concept or not ch else sum(d in gd for d in docs) / len(ch),
            "page_precision": float("nan") if concept or not ch or not gp else sum(p in gp for p in pairs) / len(ch),
            "doc_mrr": 1 / rank if rank else 0.0,
        })
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--page-offset", type=int, default=0)
    ap.add_argument("--out", default=str(config.RESULTS / "id_metrics.csv"))
    a = ap.parse_args()
    T = pd.read_csv("data/testset.csv")
    T = T[T.answerable.map(truthy)]
    chat = load_chat()
    # off is added to the RETRIEVED page: off +1 here equals s-1 in pagecheck.py
    for off in (-1, 0, 1):
        print("page offset", off, "mean page_recall", round(score(T, chat, off).page_recall.mean(), 3))
    df = score(T, chat, a.page_offset)
    df.to_csv(a.out, index=False)
    g = df.groupby("type")[["doc_recall", "page_recall", "doc_precision", "page_precision", "doc_mrr"]].mean().round(2)
    g["n"] = df.groupby("type").size()
    print(g.to_string())
    print("overall doc_recall", round(df.doc_recall.mean(), 3), "n", len(df))


if __name__ == "__main__":
    main()
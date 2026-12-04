"""Step 23, latency: median, p90 and max per route, by question type and answer length;
cold-start probes separate.   python -m src.latency"""
import json

import numpy as np
import pandas as pd

from src import config

ROUTES = {"/v1/context": "context", "/v1/chat/completions": "chat"}


def question_of(rec):
    p = rec.get("payload") or {}
    if "query" in p:
        return str(p["query"]).strip()
    try:
        return str(p["messages"][0]["content"]).strip()
    except (KeyError, IndexError, TypeError):
        return None


def words_of(rec):
    try:
        return len(rec["response"]["choices"][0]["message"]["content"].split())
    except (KeyError, IndexError, TypeError, AttributeError):
        return np.nan


def load():
    ts = pd.read_csv(config.ROOT / "data" / "testset.csv", usecols=["id", "type", "question"])
    info = {q.strip(): (i, t) for i, t, q in zip(ts.id, ts.type, ts.question)}
    rows = []
    for name in ("context", "chat"):
        for line in (config.RAW / f"{name}.jsonl").read_text(encoding="utf-8").split("\n"):
            if not line.strip():
                continue
            r = json.loads(line)
            q = question_of(r)
            if r.get("route") not in ROUTES or r.get("repeat", 0) != 0 or r.get("variant") or q not in info:
                continue
            rows.append({"route": ROUTES[r["route"]], "id": info[q][0], "type": info[q][1],
                         "status": r["status"], "latency_s": r["latency_s"],
                         "timestamp": r["timestamp"], "words": words_of(r)})
    d = pd.DataFrame(rows).sort_values("timestamp")
    return d.drop_duplicates(["route", "id"], keep="first")


def summ(x):
    x = np.asarray(x, float)
    return {"n": len(x), "median_s": np.median(x), "p90_s": np.percentile(x, 90), "max_s": x.max(),
            "small_n": len(x) < 5}


def main():
    d = load()
    print("first calls per route:", d.groupby("route").size().to_dict())
    print("non-200:", d[d.status != 200].groupby("route").size().to_dict())
    ok = d[d.status == 200].copy()
    out = []
    for route, g in ok.groupby("route"):
        out.append({"route": route, "level": "all", "group": "ALL", **summ(g.latency_s)})
        for t, h in g.groupby("type"):
            out.append({"route": route, "level": "type", "group": t, **summ(h.latency_s)})
    c = ok[(ok.route == "chat") & ok.words.notna()].copy()
    c["len_bin"] = pd.qcut(c.words, 3, labels=["short", "medium", "long"], duplicates="drop")
    for b, h in c.groupby("len_bin", observed=True):
        out.append({"route": "chat", "level": "answer_length",
                    "group": f"{b} ({int(h.words.min())}-{int(h.words.max())} words)", **summ(h.latency_s)})
    piv = ok.pivot(index="id", columns="route", values="latency_s").dropna()
    if len(piv):
        out.append({"route": "chat minus context (paired)", "level": "all", "group": "ALL",
                    **summ(piv["chat"] - piv["context"])})
    cold = pd.read_csv(config.RESULTS / "cold_start.csv")
    out.append({"route": "context cold probes", "level": "cold", "group": "after 16 min idle",
                **summ(cold[cold.status == 200].latency_s)})
    res = pd.DataFrame(out).round(2)
    res.to_csv(config.RESULTS / "latency.csv", index=False)
    print(res.to_string(index=False))
    p95 = np.percentile(ok[ok.route == "context"].latency_s, 95)
    print(f"warm context p95 = {p95:.2f} s; cold probes above it: {int((cold.latency_s > p95).sum())} of {len(cold)}")
    print("Spearman(answer words, chat latency):", round(c.words.corr(c.latency_s, method="spearman"), 2))


if __name__ == "__main__":
    main()
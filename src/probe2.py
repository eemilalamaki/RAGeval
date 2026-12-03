import json
from src.client import Client

QUERIES = [
    "What is WOLF?",
    "Who wrote the WOLF paper and in which year was it published?",
    "What precision and recall does WOLF report for lie detection?",
    "Compare how two papers in the collection evaluate LLM agents.",
    "What approaches exist for evaluating RAG systems?",
    "What is the capital of Australia?",
    "wolf benchmark decepton detecton",
    "Mikä on WOLF-vertailuarvo?",
]


def ckey(c):
    return (c["source"], c["page"], c["text"][:80])


c = Client()
s0 = None
for q in QUERIES:
    ctx = c.context(q, store="explore")
    cha = c.chat(q, store="explore")
    if s0 is None:
        s0 = cha["response"].get("sources")
        print("sources[0] =", json.dumps(s0[0] if s0 else None, ensure_ascii=False)[:300])
    a = {ckey(x) for x in ctx["response"]["contexts"]}
    b = {ckey(x) for x in cha["response"]["contexts"]}
    ans = cha["response"]["choices"][0]["message"]["content"]
    print("-" * 60)
    print("Q:", q)
    print("status ctx/chat:", ctx["status"], cha["status"])
    print("k ctx/chat:", len(a), len(b), "| shared chunks:", len(a & b))
    print("latency ctx/chat:", ctx["latency_s"], cha["latency_s"])
    print("answer chars:", len(ans))
    print("ANSWER:", ans[:300].replace("\n", " "))
print("requests used:", c.count())
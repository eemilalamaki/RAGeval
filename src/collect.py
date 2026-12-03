"""Phase 3a: send every test question to /v1/context and /v1/chat/completions, sequentially.

  python src/collect.py [--limit N] [--cache-only] [--routes context,chat]
Responses go to data/raw/context.jsonl and data/raw/chat.jsonl. These first calls are the latency sample.
"""
import argparse
import csv

from src import config
from src.client import Client, add_common_args


def main():
    ap = add_common_args(argparse.ArgumentParser())
    ap.add_argument("--routes", default="context,chat")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(config.TESTSET_CSV, encoding="utf-8")))[: a.limit]
    c = Client(cache_only=a.cache_only, max_parallel=1)  # sequential: clean latency numbers
    done = fresh = 0
    for r in rows:
        for route in a.routes.split(","):
            before = c.count()
            rec = getattr(c, route)(r["question"])
            done += rec is not None
            fresh += c.count() > before
        if fresh and fresh % 20 == 0:
            print(f"  {fresh} network calls so far (counter {c.count()})")
    print(f"{done} responses available, {fresh} network attempts this run, counter {c.count()}/{config.REQUEST_CAP}")


if __name__ == "__main__":
    main()

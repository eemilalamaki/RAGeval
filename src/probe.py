import json
from src.client import Client


def shape(x, depth=0):
    pad = "  " * depth
    if isinstance(x, dict):
        for k, v in x.items():
            print(f"{pad}{k}: {type(v).__name__}")
            if depth < 3:
                shape(v, depth + 1)
    elif isinstance(x, list) and x:
        print(f"{pad}[list of {len(x)}] first item:")
        shape(x[0], depth + 1)


c = Client()
rec = c.chat("What is WOLF?", store="explore")
print("record keys:", list(rec.keys()))
print("--- shape of the full record ---")
shape(rec)
print("--- raw JSON (first 3000 chars) ---")
print(json.dumps(rec, indent=1, default=str)[:3000])
print("requests used:", c.count())
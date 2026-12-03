import sys
from common import pages_by_file


def density(t):
    return sum(c.isdigit() for c in t) / max(len(t), 1)


pbf = pages_by_file()
f = next(k for k in pbf if k.startswith(sys.argv[1]))
print(f)
if len(sys.argv) > 2:
    for p in pbf[f]:
        if p["page"] == int(sys.argv[2]):
            print(p["text"])
else:
    top = sorted(pbf[f], key=lambda p: -density(p["text"]))[:6]
    for p in sorted(top, key=lambda p: p["page"]):
        print(p["page"], round(density(p["text"]), 3), p["text"][:100].replace("\n", " "))
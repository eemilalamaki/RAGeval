import hashlib
from rapidfuzz import fuzz
import config
from common import file_num, pages_by_file

pairs = [("17", "37"), ("28", "39"), ("43", "58")]
by_num = {file_num(p.name): p for p in config.PAPERS.rglob("*.pdf")}
pbf = pages_by_file()
for a, b in pairs:
    fa, fb = by_num[a], by_num[b]
    same_bytes = hashlib.sha256(fa.read_bytes()).hexdigest() == hashlib.sha256(fb.read_bytes()).hexdigest()
    ta = " ".join(p["text"] for p in pbf[fa.name])[:20000]
    tb = " ".join(p["text"] for p in pbf[fb.name])[:20000]
    print(a, b, "| identical bytes:", same_bytes, "| text similarity:", round(fuzz.ratio(ta, tb)),
          "| pages:", len(pbf[fa.name]), len(pbf[fb.name]), "|", fa.name, "/", fb.name)
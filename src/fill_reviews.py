import csv

f = "data/human_review.csv"
rows = list(csv.DictReader(open(f, encoding="utf-8-sig", newline="")))
cols = list(rows[0].keys())

R = {
    "q41c7b89a": ("y", "y", "checked against PDF p3; paper not named but scenario identifies it"),
    "q3ea01ef1": ("y", "y", "Voyager skill retrieval, 309 samples, appendix p42"),
    "qd315348f": ("y", "y", "CC0 1.0 Deed; type label numeric is a stretch"),
    "qce1e12a9": ("y", "y", "minor: paper and poll not named, slightly ambiguous"),
    "q929378dd": ("y", "y", "minor: labelled multi_hop_single but both parts are one passage on p30"),
    "q18ec33a5": ("y", "y", "minor: PDF artifact in question (abh¯ava), leaks 'result count'; p6 only an example sentence"),
    "q27ea8d68": ("y", "y", "minor: reference supported on p1-2; evidence quote covers only the first half (human-fixed search), outer-loop claim is in the abstract"),
    "q59d1ee8d": ("y", "y", "DS agent vs DE agent match page 2"),
    "q38bf5a69": ("y", "y", "PNAS 2025 vol 122 no 47 matches page 1"),
    "q427b0ee0": ("n", "y", "ambiguous: 'primary authors' but reference lists all 28 authors"),
    "n1979c32e": ("y", "y", "no paper contains 'pytorch 2.5' or 'nightly'; empty reference correct"),
    "nd6f91f51": ("y", "y", "Vercel in 6 papers, none gives live outage status; no 'us-east' anywhere; empty reference correct"),
}

for r in rows:
    r[cols[5]], r[cols[6]], r[cols[7]] = R[r["id"]]

with open(f, "w", encoding="utf-8", newline="") as o:
    w = csv.DictWriter(o, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)
print(len(rows), "rows filled")
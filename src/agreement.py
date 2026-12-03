import pandas as pd


def kappa(a, b):
    labs = sorted(set(a) | set(b))
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((sum(x == l for x in a) / n) * (sum(y == l for y in b) / n) for l in labs)
    return po, ((po - pe) / (1 - pe) if pe < 1 else float("nan"))


files = {"main": "results/rubric_scores.csv", "gemma": "results/rubric_gemma.csv", "rep2": "results/rubric_rep2.csv"}
d = {k: pd.read_csv(v).set_index("id") for k, v in files.items()}
main = d["main"]
ans = main[main.kind == "correctness"].index
neg = main[main.kind != "correctness"].index
rows = []
for name, y in [("stability main vs rerun", "rep2"), ("agreement main vs gemma", "gemma")]:
    for part, ids, collapse in [("answerable 4-way", ans, False), ("answerable correct-or-not", ans, True), ("negatives ok-or-not", neg, False)]:
        a = main.loc[ids, "label"]
        b = d[y].loc[ids, "label"]
        if collapse:
            a, b = (a == "correct"), (b == "correct")
        po, k = kappa(a.tolist(), b.tolist())
        rows.append({"comparison": name, "part": part, "n": len(ids), "agree": round(po, 3), "kappa": round(k, 3)})
out = pd.DataFrame(rows)
print(out.to_string(index=False))
out.to_csv("results/judge_agreement.csv", index=False)
print(pd.crosstab(main.loc[ans, "label"], d["gemma"].loc[ans, "label"], rownames=["main"], colnames=["gemma"]))
diff = [i for i in ans if main.loc[i, "label"] != d["rep2"].loc[i, "label"]]
print("rows that changed on rerun:", diff)
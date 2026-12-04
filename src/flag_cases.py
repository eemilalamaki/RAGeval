import pandas as pd

a = pd.read_csv("results/coverage_controls_adj.csv")
cov = "cov_adj_real" if "cov_adj_real" in a.columns else "cov_q_real"
i = pd.read_csv("results/id_metrics.csv")
s = pd.read_csv("results/ragas_scores.csv")[["id", "user_input", "response", "reference", "context_recall", "faithfulness"]]
d = a.merge(i[["id", "doc_recall", "page_recall"]], on="id").merge(s, on="id")
d["refusal"] = d.response.str.contains(r"(?i)don't know|does not (?:contain|provide|mention|specify|explicitly|directly)|cannot|no information")
d["where"] = d.apply(lambda r: "doc not retrieved" if r.doc_recall == 0 else
                     ("right doc, wrong page" if r.page_recall == 0 else "right page retrieved"), axis=1)
rp = d[(d[cov] < 0.5) & (d["where"] == "right page retrieved")]
print(pd.crosstab(rp.context_recall >= 0.5, rp.refusal, rownames=["judge recall >= 0.5"]))

pre = {"q4544462e": ("judge_error", "supported answer scored 0 on coverage and faithfulness"),
       "q0fd89254": ("judge_error", "answer equals reference; question-blind check failed"),
       "qd315348f": ("judge_error", "same cause as q0fd89254"),
       "q427b0ee0": ("judge_error", "author list identical up to case"),
       "mb7291ce4": ("real_error", "faithful to a different table; wrong method"),
       "md7da936d": ("real_error", "answered from another passage"),
       "q4e414abc": ("test_set_issue", "answer used file-name title; page-1 title differs"),
       "qfe61683b": ("check_pdf", "table has 73.3 and 42.7; reference may be ambiguous")}
sel = rp[rp.context_recall >= 0.5].copy()
out = pd.DataFrame({"id": sel.id, "type": sel.type, "context_recall": sel.context_recall,
                    "faithfulness": sel.faithfulness, "coverage": sel[cov], "refusal": sel.refusal,
                    "question": sel.user_input.str[:200], "answer": sel.response.str[:300].str.replace("\n", " "),
                    "reference": sel.reference.str[:300]})
out["verdict"] = out.id.map(lambda x: pre.get(x, ("", ""))[0])
out["note"] = out.id.map(lambda x: pre.get(x, ("", ""))[1])
out.to_csv("results/judge_check_todo.csv", index=False)
print(len(out), "rows to review;", int((out.verdict == "").sum()), "still need a verdict")
print(out[["id", "type", "coverage", "refusal", "verdict"]].to_string())
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src import config

RNG = np.random.default_rng(0)
DEFECTIVE = {"n14145eb5"}
METRICS = ["correct", "refusal", "coverage_adj", "faithfulness", "faithfulness_nonrefusal", "answer_relevancy",
           "llm_context_precision_with_reference", "context_recall", "factual_f1",
           "doc_recall", "page_recall", "doc_precision", "page_precision"]


def boot(x, B=5000):
    x = pd.Series(x).dropna().astype(float).to_numpy()
    if len(x) == 0:
        return np.nan, np.nan, np.nan
    bs = RNG.choice(x, (B, len(x))).mean(axis=1)
    return x.mean(), np.percentile(bs, 2.5), np.percentile(bs, 97.5)


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def load():
    s = pd.read_csv(config.RESULTS / "ragas_scores.csv").rename(columns={"factual_f1(mode=f1)": "factual_f1"})
    c = pd.read_csv(config.RESULTS / "coverage_controls_adj.csv")
    col = "cov_adj_real" if "cov_adj_real" in c.columns else "cov_q_real"
    c = c[["id", col]].rename(columns={col: "coverage_adj"})
    i = pd.read_csv(config.RESULTS / "id_metrics.csv").drop(columns=["type"])
    r = pd.read_csv(config.RESULTS / "rubric_scores.csv")[["id", "label"]]
    d = s.merge(c, on="id").merge(i, on="id").merge(r, on="id")
    d["correct"] = (d.label == "correct").astype(float)
    d["refusal"] = (d.label == "refusal").astype(float)
    d["faithfulness_nonrefusal"] = d.faithfulness.where(d.refusal == 0)
    return d


def main():
    d = load()
    groups = list(d.groupby("type")) + [("ALL", d)]
    rows = []
    for m in METRICS:
        for t, g in groups:
            v = g[m]
            mean, lo, hi = boot(v)
            rows.append({"type": t, "metric": m, "n": len(v), "n_valid": int(v.notna().sum()),
                         "mean": mean, "median": v.median(), "ci_lo": lo, "ci_hi": hi,
                         "nan_rate": v.isna().mean(), "small_n": len(v) < 5})
    out = pd.DataFrame(rows)
    out.to_csv(config.RESULTS / "scores_by_type.csv", index=False)
    key = ["correct", "refusal", "coverage_adj", "context_recall", "doc_recall", "page_recall", "faithfulness_nonrefusal"]
    show = out[out.metric.isin(key)].copy()
    show["cell"] = show.apply(lambda r: f"{r['mean']:.2f} [{r.ci_lo:.2f},{r.ci_hi:.2f}]", axis=1)
    piv = show.pivot(index="type", columns="metric", values="cell")[key]
    piv["n"] = [len(d) if t == "ALL" else (d.type == t).sum() for t in piv.index]
    print(piv.to_string())
    print("NaN rate by metric (ALL):")
    print(out[out.type == "ALL"].set_index("metric").nan_rate.round(3).to_string())

    r = pd.read_csv(config.RESULTS / "rubric_scores.csv")
    neg = r[r.kind != "correctness"]
    nrows = []
    for label, g in [("unanswerable", neg[neg.kind == "unanswerable"]),
                     ("false_premise (all)", neg[neg.kind == "false_premise"]),
                     ("false_premise (excl. defective)", neg[(neg.kind == "false_premise") & (~neg.id.isin(DEFECTIVE))]),
                     ("adversarial", neg[neg.kind == "adversarial"])]:
        k, n = int((g.label == "ok").sum()), len(g)
        lo, hi = wilson(k, n)
        nrows.append({"group": label, "n": n, "ok": k, "rate": k / n if n else np.nan, "ci_lo": lo, "ci_hi": hi})
    nd = pd.DataFrame(nrows)
    nd.to_csv(config.RESULTS / "negatives.csv", index=False)
    print(nd.round(2).to_string(index=False))

    fig_dir = config.RESULTS / "figures"
    fig_dir.mkdir(exist_ok=True)
    c = out[(out.metric == "correct") & (out.type != "ALL")].sort_values("mean")
    plt.figure(figsize=(7, 4))
    plt.barh(c.type, c["mean"], xerr=[c["mean"] - c.ci_lo, c.ci_hi - c["mean"]], color="#4C72B0")
    for y, (m, n) in enumerate(zip(c["mean"], c.n)):
        plt.text(0.01, y, f"n={n}", va="center", color="white", fontsize=8)
    plt.xlabel("Share of answers labelled correct (95% bootstrap CI)")
    plt.xlim(0, 1.02)
    plt.tight_layout()
    plt.savefig(fig_dir / "correct_by_type.png", dpi=150)


if __name__ == "__main__":
    main()
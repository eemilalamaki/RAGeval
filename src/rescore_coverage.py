import argparse
import asyncio

import numpy as np
import pandas as pd
from langchain_community.cache import SQLiteCache
from langchain_core.globals import set_llm_cache
from ragas.metrics import FactualCorrectness

from src import config
from src.evaluate_ragas import make_llm


async def score(rows, env, with_q=True):
    m = FactualCorrectness(mode="f1")
    m.llm = make_llm(env)
    sem = asyncio.Semaphore(4)

    async def one(q, ans, ref):
        async with sem:
            try:
                claims = await m.decompose_claims(ref, None)
                if not claims:
                    return float("nan")
                v_q = await m.verify_claims(premise=f"Question: {q}", hypothesis_list=claims, callbacks=None)
                v_a = await m.verify_claims(premise=f"Question: {q}\nAnswer: {ans}", hypothesis_list=claims, callbacks=None)
                keep = [not bool(x) for x in v_q]
                if sum(keep) == 0:
                    return float("nan")
                return sum(1 for k, a in zip(keep, v_a) if k and bool(a)) / sum(keep)
            except Exception:
                return float("nan")
    return await asyncio.gather(*[one(*r) for r in rows])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge-env", default="JUDGE_MODEL")
    ap.add_argument("--src", default=str(config.RESULTS / "ragas_scores.csv"))
    ap.add_argument("--out", default=str(config.RESULTS / "coverage_controls.csv"))
    a = ap.parse_args()
    set_llm_cache(SQLiteCache(database_path=str(config.LLM_CACHE / f"ragas_{a.judge_env.lower()}.sqlite")))

    df = pd.read_csv(a.src)
    q, ans, ref = df.user_input.tolist(), df.response.tolist(), df.reference.tolist()
    conds = {
        "cov_q_real": list(zip(q, ans, ref)),
        "cov_q_positive": list(zip(q, ref, ref)),
        "cov_q_shuffled": list(zip(q, np.roll(ans, 1).tolist(), ref)),
    }
    out = df[["id", "type", "ref_claim_coverage"]].rename(columns={"ref_claim_coverage": "cov_old"})
    for name, rows in conds.items():
        out[name] = asyncio.run(score(rows, a.judge_env))
        print(name, "mean", round(out[name].mean(), 3), "NaN", int(out[name].isna().sum()))
    print("cov_old mean", round(out.cov_old.mean(), 3))
    print("positive control below 0.8:", int((out.cov_q_positive < 0.8).sum()), "of", len(out))
    out.to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
import argparse
import asyncio
import json
from pathlib import Path

import pandas as pd
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_community.cache import SQLiteCache
from langchain_core.globals import set_llm_cache
from ragas import evaluate, EvaluationDataset
from ragas.dataset_schema import SingleTurnSample
from ragas.llms import LangchainLLMWrapper
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.metrics import (Faithfulness, ResponseRelevancy, LLMContextRecall,
                           LLMContextPrecisionWithReference, FactualCorrectness)
from ragas.run_config import RunConfig
from src import config


def truthy(v):
    return str(v).strip().lower() in ("true", "yes", "1")


def load_chat():
    out = {}
    for l in open(config.RAW / "chat.jsonl", encoding="utf-8").read().split("\n"):
        if l.strip():
            r = json.loads(l)
            if r["status"] == 200 and r["variant"] == "":
                out[r["payload"]["messages"][0]["content"]] = r["response"]
    return out


def make_llm(env_name):
    return LangchainLLMWrapper(ChatOpenAI(model=config.env(env_name), base_url=config.env("LEHMUS_URL"),
                                          api_key=config.env("LEHMUS_KEY"), temperature=0, timeout=300))


def make_emb():
    return LangchainEmbeddingsWrapper(OpenAIEmbeddings(model=config.env("EMBED_MODEL"),
                                      base_url=config.env("LEHMUS_URL"), api_key=config.env("LEHMUS_KEY"),
                                      check_embedding_ctx_length=False))


async def coverage(samples, env_name):
    """Fraction of reference claims that the answer supports (stable direction only)."""
    m = FactualCorrectness(mode="f1")
    m.llm = make_llm(env_name)
    sem = asyncio.Semaphore(4)

    async def one(s):
        async with sem:
            try:
                claims = await m.decompose_claims(s.reference, None)
                if not claims:
                    return float("nan")
                v = await m.verify_claims(premise=s.response, hypothesis_list=claims, callbacks=None)
                return float(sum(map(bool, v)) / len(claims))
            except Exception:
                return float("nan")
    return await asyncio.gather(*[one(s) for s in samples])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge-env", default="JUDGE_MODEL")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", default=str(config.RESULTS / "ragas_scores.csv"))
    a = ap.parse_args()
    out = Path(a.out)

    set_llm_cache(SQLiteCache(database_path=str(config.LLM_CACHE / f"ragas_{a.judge_env.lower()}.sqlite")))

    T = json.load(open("data/testset.json", encoding="utf-8"))
    T = T["questions"] if isinstance(T, dict) else T
    T = [q for q in T if truthy(q["answerable"]) and q["type"] != "adversarial"]
    done = set(pd.read_csv(out)["id"]) if out.exists() else set()
    chat = load_chat()
    rows = [q for q in T if q["id"] not in done and q["question"] in chat][: a.limit]
    if not rows:
        print("nothing to score")
        return

    samples = []
    for q in rows:
        r = chat[q["question"]]
        samples.append(SingleTurnSample(
            user_input=q["question"], response=r["choices"][0]["message"]["content"],
            retrieved_contexts=[c["text"] for c in r["contexts"]], reference=q["reference_answer"]))

    metrics = [Faithfulness(), ResponseRelevancy(), LLMContextPrecisionWithReference(),
               LLMContextRecall(), FactualCorrectness(mode="f1", name="factual_f1")]
    res = evaluate(EvaluationDataset(samples=samples), metrics=metrics, llm=make_llm(a.judge_env),
                   embeddings=make_emb(), run_config=RunConfig(max_workers=4, timeout=300, max_retries=3),
                   raise_exceptions=False)
    df = res.to_pandas()
    df.insert(0, "id", [q["id"] for q in rows])
    df.insert(1, "type", [q["type"] for q in rows])
    df["ref_claim_coverage"] = asyncio.run(coverage(samples, a.judge_env))

    df.to_csv(out, mode="a", header=not out.exists(), index=False)
    cols = [c for c in df.columns if c not in ("id", "type", "user_input", "response",
                                                "retrieved_contexts", "reference")]
    print(df[cols].describe().T[["count", "mean"]])
    print(df[["id"] + [c for c in cols if "factual" in c or "coverage" in c]])


if __name__ == "__main__":
    main()
import json, sys
from langchain_openai import ChatOpenAI
from ragas import evaluate, EvaluationDataset
from ragas.dataset_schema import SingleTurnSample
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import FactualCorrectness
from ragas.run_config import RunConfig
from src import config
from src.evaluate_ragas import load_chat

qid = sys.argv[1]
T = json.load(open("data/testset.json", encoding="utf-8"))
T = T["questions"] if isinstance(T, dict) else T
q = next(x for x in T if x["id"] == qid)
r = load_chat()[q["question"]]
ans = r["choices"][0]["message"]["content"]
print("REFERENCE:", q["reference_answer"]); print("ANSWER:", ans)
s = SingleTurnSample(user_input=q["question"], response=ans,
                     retrieved_contexts=[c["text"] for c in r["contexts"]], reference=q["reference_answer"])
def make_llm():
    return LangchainLLMWrapper(ChatOpenAI(model=config.env("JUDGE_MODEL"), base_url=config.env("LEHMUS_URL"),
                                          api_key=config.env("LEHMUS_KEY"), temperature=0, timeout=300))

for mode in ("precision", "recall", "f1"):
    res = evaluate(EvaluationDataset(samples=[s]), metrics=[FactualCorrectness(mode=mode)], llm=make_llm(),
                   run_config=RunConfig(max_workers=1, timeout=300), raise_exceptions=True, show_progress=False)
    print(mode, res.to_pandas().filter(like="factual").to_dict("records"))
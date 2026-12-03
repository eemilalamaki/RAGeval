import asyncio, json, sys
from langchain_openai import ChatOpenAI
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import FactualCorrectness
from src import config
from src.evaluate_ragas import load_chat

qid, env = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "JUDGE_MODEL")
T = json.load(open("data/testset.json", encoding="utf-8"))
T = T["questions"] if isinstance(T, dict) else T
q = next(x for x in T if x["id"] == qid)
ans = load_chat()[q["question"]]["choices"][0]["message"]["content"]
ref = q["reference_answer"]

async def main():
    m = FactualCorrectness(mode="f1")
    m.llm = LangchainLLMWrapper(ChatOpenAI(model=config.env(env), base_url=config.env("LEHMUS_URL"),
                                           api_key=config.env("LEHMUS_KEY"), temperature=0, timeout=300))
    for i in range(3):
        ca = await m.decompose_claims(ans, None)
        cr = await m.decompose_claims(ref, None)
        va = await m.verify_claims(premise=ref, hypothesis_list=ca, callbacks=None)
        vr = await m.verify_claims(premise=ans, hypothesis_list=cr, callbacks=None)
        print(f"--- run {i}\nANSWER CLAIMS vs reference:", list(zip(ca, map(bool, va))))
        print("REFERENCE CLAIMS vs answer:", list(zip(cr, map(bool, vr))))

asyncio.run(main())
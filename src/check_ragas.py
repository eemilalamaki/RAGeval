import inspect, warnings
warnings.filterwarnings("ignore")
import ragas
print("ragas version:", ragas.__version__)

from ragas.llms.base import LangchainLLMWrapper
print("LLM wrapper:", inspect.signature(LangchainLLMWrapper.__init__))

from ragas.embeddings.base import LangchainEmbeddingsWrapper
print("Embeddings wrapper:", inspect.signature(LangchainEmbeddingsWrapper.__init__))

from ragas.metrics import ResponseRelevancy
src = inspect.getsource(ResponseRelevancy)
for i, line in enumerate(src.splitlines(), 1):
    if "embed" in line.lower():
        print(i, line)
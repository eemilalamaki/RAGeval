"""Step 24: rule-based diagnosis of answerable questions not labelled correct.   python -m src.diagnose
indexing   = a gold paper is in UNINDEXED (missed both coverage probes, nothing retrieved for its questions)
retrieval  = gold paper not retrieved, or neither a gold page nor half of the reference was retrieved
generation = the evidence was retrieved but the answer is not correct (wrong, partial or refused)
"""
import pandas as pd

from src import config
from src.analyze import load
from src.id_metrics import did

UNINDEXED = {82, 122}


def main():
    d = load()
    t = pd.read_csv(config.ROOT / "data" / "testset.csv")[["id", "source_docs"]]
    d = d.merge(t, on="id", how="left")
    d["gold_unindexed"] = d.source_docs.map(lambda s: any(did(x) in UNINDEXED for x in str(s).split("|")))
    d["retrieved_ok"] = (d.doc_recall.fillna(0) == 1) & ((d.page_recall.fillna(0) > 0) | (d.context_recall.fillna(0) >= 0.5))
    bad = d[d.label != "correct"].copy()
    bad["diagnosis"] = "generation"
    bad.loc[~bad.retrieved_ok, "diagnosis"] = "retrieval"
    bad.loc[bad.gold_unindexed, "diagnosis"] = "indexing"
    cols = ["id", "type", "label", "diagnosis", "doc_recall", "page_recall", "context_recall", "user_input", "response"]
    bad[cols].to_csv(config.RESULTS / "diagnosis.csv", index=False)
    print(f"{len(bad)} of {len(d)} answerable questions not labelled correct")
    print(pd.crosstab(bad.type, bad.diagnosis, margins=True).to_string())


if __name__ == "__main__":
    main()
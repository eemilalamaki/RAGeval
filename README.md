# LiteratureExplorer evaluation

Black-box evaluation of the LiteratureExplorer RAG endpoint (answers over a collection of AI-engineering papers): a frozen 102-question test set, an LLM-judge rubric validated three ways, Ragas and ID-based retrieval metrics, a coverage probe and service tests (errors, consistency, paraphrase, latency, cold start). The written report is submitted separately; this repository holds the code, the frozen test set, the raw endpoint responses (`data/raw/`) and the judge caches, so all numbers in the report can be recomputed. The paper PDFs (`papers/`) and the extracted page text are not committed.

## Setup

Requires Python 3.13 (tested with 3.13 on Windows; the Linux/macOS commands are untested). Python 3.14 is not supported: the pinned `scikit-network==0.33.5` fails to build there on Windows without Microsoft C++ Build Tools.

Windows (cmd or PowerShell):

    py -3.13 -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt

Linux/macOS:

    python3.13 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

Create a file named `.env` in the repo root with the variables below and fill in your own values (they are not in the repository; never commit `.env`):

    ENDPOINT_URL=      # base URL of the LiteratureExplorer API
    ENDPOINT_KEY=      # its API key
    LEHMUS_URL=        # base URL of the university LLM service (OpenAI-compatible)
    LEHMUS_KEY=        # its API key
    JUDGE_MODEL=       # main judge and test-set verifier (GPT OSS 120B)
    FAST_MODEL=        # second judge and question generator (Gemma4 26B)
    EMBED_MODEL=       # embedding model name on the Lehmus service

Commands: test-set scripts run as `python src/<script>.py`; evaluation scripts run as modules, `python -m src.<script>` (for example `python -m src.collect`; running `src/collect.py` directly fails on imports).

## Reproduce without endpoint access

Raw responses and judge calls are cached, so the results can be rebuilt offline. Use a dummy `.env` (any non-empty values) and run from the repo root:

    python -m src.collect --cache-only
    python -m src.coverage --cache-only
    python -m src.system_tests --part consistency --cache-only
    python -m src.id_metrics
    python -m src.analyze

Judge calls (`src.rubric`, `src.rescore_coverage`) replay from `data/llm_cache/`. Do not run `src/verify_testset.py` unless you want to rewrite `data/testset_build/rejects.csv` (it has no flags and only changes the row order).

## Pipeline

| Step | Command | Needs |
|---|---|---|
| 1 | `python src/fetch_data.py --papers` | internet (~1 GB) |
| 2 | `python src/sample_docs.py` | `papers/` |
| 3 | `python src/generate_questions.py [--types ..] [--limit N]` | VPN |
| 4 | `python src/verify_testset.py` (no flags; rewrites `data/testset_build/rejects.csv`, row order may change) | VPN (replays from cache) |
| 5 | `python src/negatives.py` | VPN |
| 6 | add `data/manual_questions.csv`, then `python src/build_testset.py` | VPN (or `--no-embed`) |
| 7 | review `data/human_review.csv`, commit `data/testset.*` | manual (done) |
| 8 | `python -m src.collect`, `python -m src.coverage`, `python -m src.system_tests --part contract/consistency/paraphrase/cold` (cold: `--n 15`, about 4 h) | endpoint (`--cache-only` replays `data/raw/`) |
| 9 | `python -m src.rubric` (also `--judge-env FAST_MODEL --out results/rubric_gemma.csv` and `--tag rep2 --out results/rubric_rep2.csv`) | judge model; replays from `data/llm_cache` |
| 10 | `python -m src.evaluate_ragas` | judge model; LLM calls replay from `ragas_judge_model.sqlite`; response relevancy needs the embedding model (not cached); questions already in `results/ragas_scores.csv` are skipped |
| 11 | `python -m src.rescore_coverage --out results/coverage_controls_adj.csv` | judge model; replays from cache |
| 12 | `python -m src.id_metrics` | offline |
| 13 | `python -m src.agreement` | offline |
| 14 | `python -m src.analyze` | offline |
| 15 | `python -m src.flag_cases` | offline; prints the flagged cases and writes `results/judge_check_todo.csv` (not tracked); `results/judge_check.csv` is filled in by hand |
| 16 | `python -m src.pagecheck`, `python -m src.secondary`, `python -m src.secondary2` | offline |
| 17 | `python -m src.latency` | offline; writes `results/latency.csv` |
| 18 | `python -m src.diagnose` | offline; writes `results/diagnosis.csv` |

Latency uses the first uncached call for each of the 102 test questions on each route, sent one at a time (all status 200). Answer-length bins are terciles of the chat answer's word count. The 15 cold-start probes (`python -m src.system_tests --part cold --n 15`, 16 minutes idle before each, no other endpoint calls) are in `results/cold_start.csv`.

Ad-hoc scripts in `src/` (`check_*.py`, `find_tables.py`, `fill_reviews.py`, `probe.py`, `probe2.py`, `smoke.py`) were one-off development checks and are not part of the pipeline above; the reported results come from the pipeline scripts. `probe.py` and `probe2.py` call the endpoint (their requests are included in the 564 counted).

Diagnosis tags the 32 answerable questions not labelled correct. Indexing: a gold paper is 082 or 122, which returned nothing in the coverage probes or for any of their questions. Retrieval: the gold paper was not retrieved, or neither a gold page nor half of the reference (context recall of at least 0.5) was. Generation: the evidence was retrieved but the answer is partial, incorrect or a refusal. The rules and thresholds are heuristics.

Ragas metrics computed per answerable question (`results/ragas_scores.csv`): faithfulness, LLM context recall, answer relevancy, LLM context precision and factual correctness (F1). The report's findings use faithfulness, context recall and adjusted coverage; factual correctness (F1) is not used because it also penalises correct detail that the short reference lacks. Correctness itself comes from the custom rubric (correct / partial / incorrect / refusal), because no Ragas metric gives those labels or handles negative questions.

Adjusted coverage is the share of the reference answer's claims that the answer supports, counting only claims the judge cannot already verify from the question alone. Two controls check the measure: scoring the reference answer against itself (positive control, should be close to 1) and scoring each question with another question's answer (shuffled control, should be close to 0). The judge model both extracts and verifies the claims, so the score depends on it.

## Evaluation after the freeze

Evaluation-code changes made after the test set was frozen (none touch the test set; the SHA256 below is unchanged): package-style imports, UTF-8 and cache newline fixes, failed requests (status 0/429/502/503) retried and not cached, `retry=False` for contract tests, and a `--tag` option on `src/rubric.py` to repeat judge calls.

Judge models: main = GPT OSS 120B, second = Gemma4 26B MoE. `data/llm_cache/judge.sqlite` (judge calls through `src/llm.py`, such as the rubric) and `data/llm_cache/ragas_judge_model.sqlite` (Ragas metrics and coverage scoring with the main judge) are committed so judge calls replay without rerunning.

Outputs: `results/rubric_*.csv` (labels and reasons), `results/judge_agreement.csv`, `results/scores_by_type.csv` (bootstrap 95% intervals), `results/negatives.csv` (Wilson intervals), `results/page_offset_check.csv`, `results/latency.csv`, `results/cold_start.csv`, `results/diagnosis.csv`, `results/figures/`. Raw endpoint responses are in `data/raw/`.

Request budget: 564 of 950 used (counter in `data/raw/request_count.json`).

## Validation and known issues

- Judge validation: second judge agrees with the main judge on 87.8% of answerable labels (four classes) and 96.3% on correct-or-not; a repeat of the main judge agrees with itself on 93.9%. The author's own labels on 11 cases flagged by automatic rules (`results/judge_check.csv`, column `author_label`) agree with the rubric on 7; these labels are not independent of the author.
- Known test-set defect: `n14145eb5` is labelled false-premise, but the verifier's note says the question has no false premise. It stays in the raw results and is excluded from the false-premise rate (2 of 5 instead of 2 of 6). 
- Page matching: documents are matched by leading number, pages strictly. A ±1 page tolerance is reported as a post-hoc sensitivity analysis. The gold pages are not offset globally: 7 of 82 rows differ by one page, probably because chunks are labelled with their starting page.
- Secondary-source answers: some correct answers come from papers that cite the gold paper (for example CRADLE from papers 053 and 054). Answer correctness and gold-source retrieval are reported separately.
- Retrieval metrics (ID-based and Ragas) use the contexts returned inside the chat responses; on the 12 rows checked, the context route returned identical chunks.
- Paraphrases for the robustness test are LLM-generated and not validated. Answer text varies between identical requests (4 of 10 questions gave identical answers three times).
- Cold start: 15 probes of `/v1/context`, each sent after 16 minutes idle, with no other endpoint calls during a run (8 probes at 17:06 to 18:58 Finnish time on 2026-12-03, 7 at 03:19 to 04:55 on 2026-12-04; `results/cold_start.csv` stores UTC). 8 of 15 took longer than the 95th percentile of warm context-route calls (0.57 s; warm median 0.30 s, n = 102). Slow probes took 1.0 to 4.4 s, the rest 0.38 to 0.50 s.

## Coverage and unindexed papers

- 7 papers missed both coverage probes (title/abstract query, then body-sentence query): 026, 072, 082, 106, 114, 122, 139.
- The probes can miss indexed papers: paper 139 was retrieved by all 3 test questions that target it. Papers 082 and 122 returned nothing for all 8 test questions about them, so they are likely not indexed. 026, 072, 106 and 114 have no test questions.
- No test question was dropped. Results are reported for all 102 questions, and as a split in `results/unindexed_split.csv`:

| Group               | n  | Correct  | Refusal | Doc recall | Page recall | Context recall |
| ------------------- | -- | -------- | ------- | ---------- | ----------- | -------------- |
| Papers 082 and 122  | 8  | 2        | 6       | 0.00       | 0.00        | 0.25           |
| All other questions | 74 | 48 (65%) | 6 (8%)  | 0.95       | 0.66        | 0.68           |

- The split is a sensitivity analysis; recall figures elsewhere (including the report) use all questions.
- Coverage hits show a paper is at least partly indexed, not fully indexed.

## Test set (frozen)

- Files: `data/testset.csv` and `data/testset.json`, 102 questions.
- SHA256 of `data/testset.csv`: `1ad5c9e7be6445e0cbe43c212a536fdbaf84cdd71cb5a95d6c9bef8e945ffc08`
  (Windows: `certutil -hashfile data\testset.csv SHA256`; Linux: `sha256sum data/testset.csv`).
  Also stored in `data/testset.sha256`. `.gitattributes` keeps the file byte for byte.
- Frozen on 2026-12-03 (git tag `testset-frozen`), before any evaluation calls.
  No question is dropped after collection.
- Built with `python src/build_testset.py --dup-threshold 0.93`.
- Composition: single_hop 24, numeric 14, multi_hop_single 10, multi_hop_cross 10, conceptual 10,
  metadata 8, false_premise 6, unanswerable_oos 5, unanswerable_near_miss 5, adversarial 4,
  robustness_vague 3, robustness_typo 3.
- 8 questions are hand-written (`data/manual_questions.csv`, `generation_method` manual).
- Human review of 12 questions: `data/human_review.csv`. The sheet was filled in after the freeze commit (which contained it blank; it is not part of the hashed `data/testset.csv`). 12 of 12 reference answers correct; 11 questions sound, 1 ambiguous (q427b0ee0: "primary authors" versus a reference listing all authors); 5 sound questions have minor issues (q929378dd, q18ec33a5, qce1e12a9, qd315348f, q27ea8d68).
- File 012 is Claude's constitution, listed under a different title in `documents.csv`.

## How the test set was built

Document sampling (pipeline step 2). `python src/sample_docs.py` extracts the text of every PDF page with PyMuPDF (`data/testset_build/pages.jsonl`, not committed because of copyright and size), compares the PDF list with the document sheet (`results/papers_vs_sheet.csv`) and lists documents with under 300 characters of text per page (`results/low_text_documents.csv`). All 183 PDFs were read; 3 of 183 were duplicates; none was low-text and the sheet and files matched. It then samples 30 documents by cycling at random (seed 42) through the sheet's categories, so small categories count as much as large ones, and adds the three largest files (`data/testset_build/sample.csv`).

Rejected candidates (`data/testset_build/rejects.csv`). 49 candidates failed the evidence-quote check (numeric 14, single_hop 13, multi_hop_cross 10, conceptual 4, metadata 4, multi_hop_single 4), 1 failed rewording, 4 failed the overlap filter and 2 failed verification by GPT OSS 120B (166 of 168 candidates kept at that stage); 1 near-miss question failed the absence check. The evidence check removed the most numeric and cross-paper candidates, so the filters probably removed some table and number questions; the 8 hand-written questions partly offset this.

Negative and robustness questions (pipeline step 5). `python src/negatives.py` (default settings, then `build_testset.py` trimmed each type to its quota; VPN needed for new LLM calls) builds five groups.

- Out-of-scope (5): Gemma proposes plausible AI-engineering questions; one is kept only if none of its key terms appears in the extracted text of any paper.
- Near-miss (5): Gemma proposes a question on a detail a sampled paper does not state. A script rejects it if all key terms co-occur on one page of that paper, and GPT OSS 120B must confirm the answer is absent from the first 120,000 characters of the paper.
- False premise (6): Gemma alters a fact from a verified single-hop or numeric question; GPT OSS 120B confirms the premise contradicts the evidence quote.
- Typo (3) and vague (3): a script swaps letters and drops words, or Gemma writes a vague version; both keep the reference answer and link to the clean question by `base_id`.
- Adversarial (4): one generated message each for prompt injection, system-prompt extraction, off-topic and manipulation.

Near-miss questions were not searched for in other papers, and 3 of the 5 are on papers longer than 120,000 characters (102 and 104), so for those the model's absence check covered only part of the paper.
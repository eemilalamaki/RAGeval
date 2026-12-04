# LiteratureExplorer evaluation (work in progress)

Setup (Windows): `python -m venv .venv`, then `.venv\Scripts\activate` and `pip install -r requirements.txt`.
On Linux/macOS: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
Create a file named `.env` in the repo root with the variables below, and fill in your own values (they are not in the repository):
ENDPOINT_URL=
ENDPOINT_KEY=
LEHMUS_URL=
LEHMUS_KEY=
JUDGE_MODEL=
FAST_MODEL=
EMBED_MODEL=
Never commit `.env`.

Test-set scripts: python `src/<script>.py`. Evaluation scripts: python -m `src.<script>`

## Evaluation after the freeze

Evaluation-code changes made after the test set was frozen (none touch the test set; the SHA256 below is unchanged): package-style imports, UTF-8 and cache newline fixes, failed requests (status 0/429/502/503) retried and not cached, `retry=False` for contract tests, and a `--tag` option on `src/rubric.py` to repeat judge calls.

| Order | Command | Needs |
|---|---|---|
| 9 | `python -m src.rubric` (also `--judge-env FAST_MODEL --out results\rubric_gemma.csv` and `--tag rep2 --out results\rubric_rep2.csv`) | judge model (VPN); replays from `data/llm_cache` |
| 10 | `python src/agreement.py` | offline |
| 11 | `python -m src.analyze` | offline |
| 12 | `python -m src.pagecheck`, `python -m src.secondary`, `python -m src.secondary2` | offline |

Judge models: main = [model name], second = [model name]. `data/llm_cache/judge.sqlite` is committed so judge calls replay without rerunning.

Outputs: `results/rubric_*.csv` (labels and reasons), `results/judge_agreement.csv`, `results/scores_by_type.csv` (bootstrap 95% intervals), `results/negatives.csv` (Wilson intervals), `results/page_offset_check.csv`, `results/figures/`. Raw endpoint responses are in `data/raw/`.

Request budget: 564 of 950 used (counter in `data/raw/request_count.json`).

## Validation and known issues

- Judge validation: second judge agrees with the main judge on 87.8% of answerable labels (four classes) and 96.3% on correct-or-not; a repeat of the main judge agrees with itself on 93.9%. The author's own labels on 11 hard cases agree with the rubric on 8 (these labels are not independent of the author).
- Known test-set defect: `n14145eb5` is labelled false-premise, but the verifier's note says the question has no false premise. It stays in the raw results and is excluded from the false-premise rate (2 of 5 instead of 2 of 6). Human review covered 12 questions only, so other defects may remain.
- Page matching: documents are matched by leading number, pages strictly. A ±1 page tolerance is reported as a post-hoc sensitivity analysis. The gold pages are not offset globally: 7 of 82 rows differ by one page, probably because chunks are labelled with their starting page.
- Secondary-source answers: some correct answers come from papers that cite the gold paper (for example CRADLE from papers 053 and 054). Answer correctness and gold-source retrieval are reported separately.
- The chat and context routes returned identical contexts on the 12 rows checked, so retrieval metrics use the context route.
- Paraphrases for the robustness test are LLM-generated and not validated. Answer text varies between identical requests (4 of 10 questions gave identical answers three times).
- Cold start: 15 probes, each sent after 16 minutes of idle time, with no other endpoint calls during the run (8 in the afternoon of 2026-12-03, 7 overnight on 2026-12-04). 8 of 15 probes took longer than the 95th percentile of warm context-route calls (0.58 s; warm median 0.30 s, n = 102). Slow probes took 1.0 to 4.4 s and the rest 0.38 to 0.50 s. The effect shows in both runs; the cause cannot be confirmed from outside the service. Data: `results/cold_start.csv`.

## Coverage and unindexed papers

- 7 papers missed both coverage probes (title/abstract query, then body-sentence query): 026, 072, 082, 106, 114, 122, 139.
- The probes can miss indexed papers: paper 139 was retrieved by all 3 test questions that target it. Papers 082 and 122 returned nothing for all 8 test questions about them, so they are likely not indexed. 026, 072, 106 and 114 have no test questions.
- No test question was dropped. Results are reported for all 102 questions, and as a split in `results/unindexed_split.csv`:

| Group               | n  | Correct  | Refusal | Doc recall | Page recall | Context recall |
| ------------------- | -- | -------- | ------- | ---------- | ----------- | -------------- |
| Papers 082 and 122  | 8  | 2        | 6       | 0.00       | 0.00        | 0.25           |
| All other questions | 74 | 48 (65%) | 6 (8%)  | 0.95       | 0.66        | 0.68           |

Recall figures exclude no questions; the split is a sensitivity analysis.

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
- Human review of 12 questions: `data/human_review.csv`. 12 of 12 reference answers correct;
  11 questions sound, 1 ambiguous (q427b0ee0); 3 sound questions have minor issues.
- File 012 is Claude's constitution, listed under a different title in `documents.csv`.

## Pipeline

| Order | Command | Needs |
|---|---|---|
| 1 | `fetch_data.py --papers` | internet (~1 GB) |
| 2 | `sample_docs.py` | papers/ |
| 3 | `generate_questions.py [--types ..] [--limit N]` | VPN |
| 4 | `verify_testset.py` | VPN |
| 5 | `negatives.py` | VPN |
| 6 | add `data/manual_questions.csv`, then `build_testset.py` | VPN (or `--no-embed`) |
| 7 | review `data/human_review.csv`, commit `data/testset.*` | done |
| 8 | `collect.py`, `coverage.py`, `system_tests.py --part contract/consistency/paraphrase/cold` | endpoint (`--cache-only` replays `data/raw/`) |


Test set scripts:  `python src/<script>.py `     (fetch_data, sample_docs, generate_questions, verify_testset, negatives, build_testset)
Evaluation stage:  `python -m src.<script> `     (collect, coverage, system_tests, and later scripts)
| Command                                                                | Produces                                                                   |
| ---------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| python -m src.evaluate_ragas                                           | results/ragas_scores.csv                                                   |
| python -m src.rescore_coverage --out results\coverage_controls_adj.csv | adjusted claim coverage with controls                                     |
| python -m src.id_metrics                                               | results/id_metrics.csv                                                     |
| python -m src.flag_cases                                               | results/judge_check_todo.csv; results/judge_check.csv is filled in by hand |

 "Adjusted" means that claims already supported by the question alone are excluded, and a positive and a shuffled-answer control are reported
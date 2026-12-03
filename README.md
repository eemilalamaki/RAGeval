# LiteratureExplorer evaluation (work in progress)

Setup (Windows): `python -m venv .venv`, then `.venv\Scripts\activate` and `pip install -r requirements.txt`.
On Linux/macOS: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
Copy `.env.example` to `.env` and fill it in. Never commit `.env` or `assignment-2.md`.
Run scripts from the repo root as `python src/<script>.py`.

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

Not yet implemented: Ragas evaluation, judge validation, flagging, analysis, report drafting (see PLAN.md).

Test set scripts:  python src/<script>.py      (fetch_data, sample_docs, generate_questions, verify_testset, negatives, build_testset)
Evaluation stage:  python -m src.<script>      (collect, coverage, system_tests, and later scripts)

## Next steps

1. Review `client.py` and `collect.py`, then run `collect.py --limit 3`.
2. Collect all 102 questions on both routes, then `coverage.py` and `system_tests.py`.
3. Implement the Ragas, judge-validation, analysis and report scripts once the response format is known.
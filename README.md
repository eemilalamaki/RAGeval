# LiteratureExplorer evaluation (work in progress)

Setup: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`, copy `.env.example` to `.env` and fill it in.
Never commit `.env` or `assignment-2.md`. Run everything as `.venv/bin/python src/<script>.py`.

| Order | Command | Needs |
|---|---|---|
| 1 | `fetch_data.py --papers` | internet (~1 GB) |
| 2 | `sample_docs.py` | papers/ |
| 3 | `generate_questions.py [--types ..] [--limit N]` | VPN |
| 4 | `verify_testset.py` | VPN |
| 5 | `negatives.py` | VPN |
| 6 | add `data/manual_questions.csv` (hand-written), then `build_testset.py` | VPN (or `--no-embed`) |
| 7 | review `data/human_review.csv`, commit `data/testset.*`, record `data/testset.sha256` | |
| 8 | `collect.py`, `coverage.py`, `system_tests.py --part contract/consistency/paraphrase/cold` | endpoint (`--cache-only` replays `data/raw/`) |

Not yet implemented: Ragas evaluation, judge validation, flagging, analysis, report drafting (see PLAN.md).

## Next steps

1. `.venv/bin/python src/fetch_data.py --papers`, then `src/sample_docs.py`.
2. Connect the university VPN and smoke-test a Lehmus call.
3. Trial run with `--limit 2`: `generate_questions.py`, `verify_testset.py`, `negatives.py`. Fix any bugs, then run in full.
4. Write `data/manual_questions.csv` (about 8 hand-written table, figure and low-text questions).
5. `build_testset.py`, review `data/human_review.csv`, commit `data/testset.*` and record the hash here.
6. First endpoint probe (does chat return its contexts?), then `collect.py`, `coverage.py` and `system_tests.py`.
7. Implement the Ragas, judge-validation, analysis and report scripts once the response format is known.

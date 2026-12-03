"""Loads settings from .env. Never print URLs or keys."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA = ROOT / "data"
RAW = DATA / "raw"
BUILD = DATA / "testset_build"
LLM_CACHE = DATA / "llm_cache"
RESULTS = ROOT / "results"
PROMPTS = ROOT / "prompts"
PAPERS = ROOT / "papers"
TESTSET_CSV = DATA / "testset.csv"
TESTSET_JSON = DATA / "testset.json"
DOCUMENTS_CSV = DATA / "documents.csv"
PAGES_JSONL = BUILD / "pages.jsonl"

for _d in (RAW, BUILD, LLM_CACHE, RESULTS):
    _d.mkdir(parents=True, exist_ok=True)

DOCS_SHEET_ID = "1D5OBPuy1aj7od7OCEr76brFXTEWnvQQrU2Ylq8nagcY"
PAPERS_ZIP_URL = "https://literatureexplorer-sourcefiles.s3.eu-north-1.amazonaws.com/papers.zip"

REQUEST_CAP = 950  # hard cap on endpoint requests (assignment: ~1000)


def env(name: str, required: bool = True) -> str:
    v = os.environ.get(name, "")
    if required and not v:
        raise SystemExit(f"Missing {name} in .env (see .env.example)")
    return v


def prompt(name): return (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")

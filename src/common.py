"""Shared helpers: documents list, page text, file<->sheet mapping."""
import csv
import json
import re

try:
    from src import config
except ImportError:
    import config


def load_documents() -> list[dict]:
    """Rows of data/documents.csv (Num, Title, URL, Category); skips the sheet's title line.
    Num = 1-based row position, which matches the file numbers. The sheet's own number is in SheetNum."""
    lines = config.DOCUMENTS_CSV.read_text(encoding="utf-8").splitlines()
    i = next(i for i, l in enumerate(lines) if l.startswith("Num,"))
    rows = list(csv.DictReader(lines[i:]))
    for pos, d in enumerate(rows, 1):
        d["SheetNum"] = d["Num"]
        d["Num"] = str(pos)
    return rows


def file_num(name: str) -> str | None:
    m = re.match(r"\s*(\d+)\s*-", name)
    return str(int(m.group(1))) if m else None


def load_pages() -> list[dict]:
    """[{file, page, text}] from pages.jsonl (page numbers are 1-based)."""
    if not config.PAGES_JSONL.exists():
        raise SystemExit("data/testset_build/pages.jsonl missing: run src/sample_docs.py first")
    text = config.PAGES_JSONL.read_text(encoding="utf-8")
    return [json.loads(l) for l in text.split("\n") if l.strip()]


def pages_by_file(pages=None) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for p in pages or load_pages():
        out.setdefault(p["file"], []).append(p)
    return out


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("­", "").replace("-\n", "")).strip().lower()


def write_csv(path, rows: list[dict], fields: list[str] | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0].keys()) if rows else [])
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def read_jsonl(path) -> list[dict]:
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    return [json.loads(l) for l in text.split("\n") if l.strip()]

def append_jsonl(path, rows: list[dict]):
    with open(path, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def log_rejects(rows: list[dict]):
    """rows: stage, reason, type, doc, question. Appended to data/testset_build/rejects.csv."""
    p = config.BUILD / "rejects.csv"
    new = not p.exists()
    with open(p, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["stage", "reason", "type", "doc", "question"], extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)

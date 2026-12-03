"""Step 8 (free): download the document list and, optionally, papers.zip (~1 GB) and unpack it to papers/.

  python src/fetch_data.py            # documents.csv only
  python src/fetch_data.py --papers   # also papers.zip -> papers/
"""
import argparse
import zipfile

import httpx

import config


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", action="store_true")
    a = ap.parse_args()
    url = f"https://docs.google.com/spreadsheets/d/{config.DOCS_SHEET_ID}/export?format=csv"
    r = httpx.get(url, follow_redirects=True, timeout=60)
    r.raise_for_status()
    config.DOCUMENTS_CSV.write_bytes(r.content)
    print("wrote", config.DOCUMENTS_CSV.relative_to(config.ROOT))
    if a.papers:
        z = config.PAPERS.parent / "papers.zip"
        if not z.exists():
            with httpx.stream("GET", config.PAPERS_ZIP_URL, timeout=None, follow_redirects=True) as s:
                s.raise_for_status()
                with open(z, "wb") as f:
                    for chunk in s.iter_bytes(1 << 20):
                        f.write(chunk)
        config.PAPERS.mkdir(exist_ok=True)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(config.PAPERS)
        print("extracted to papers/ (delete papers.zip yourself if you wish; both are gitignored)")


if __name__ == "__main__":
    main()

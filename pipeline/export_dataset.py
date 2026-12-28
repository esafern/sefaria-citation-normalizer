#!/usr/bin/env python3
"""Export the verified web-mined citation pairs as a Hugging Face dataset folder.

Reads pipeline/web_pairs_raw/web_pairs_full.json, or the file named by `--src PATH` (made by
`web_pairs.py verify 1000000 --out <that file>`); the Hebrew part from
pipeline/web_pairs_raw/web_pairs_he.json, or `--src-he PATH`; and writes, into `--out DIR` if
given (a fresh folder, so an earlier build stays):

  dist/hf-dataset/README.md          the dataset card (from docs/DATASET.md)
  dist/hf-dataset/data/test.jsonl    one pair per line

Upload (needs a Hugging Face account and `pip install huggingface_hub`):
  hf auth login
  hf upload <user>/<dataset-name> dist/hf-dataset . --repo-type dataset

The fields are renamed for outside readers; nothing about this tool's own answers is
included, so the set stays a neutral benchmark.
"""
import collections
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.environ.get("DATASET_SRC") or os.path.join(ROOT, "pipeline", "web_pairs_raw", "web_pairs_full.json")
SRC_HE = os.path.join(ROOT, "pipeline", "web_pairs_raw", "web_pairs_he.json")   # web_pairs.py verify_he
# hewiki_templates.py verify: Hebrew Wikipedia's citation templates (labels from the template, not a link)
SRC_HE_TPL = os.path.join(ROOT, "pipeline", "web_pairs_raw", "hewiki_templates_verified.json")
# Sefaria's category path per book, from its developer database dump (sefaria_pairs.py index)
CATEGORIES = os.path.join(ROOT, "pipeline", "sefaria_dump", "index_categories.json")
OUT = os.path.join(ROOT, "dist", "hf-dataset")
CARD = os.path.join(ROOT, "docs", "DATASET.md")

SOURCE_NAMES = {
    "miyodeya": "mi_yodeya_dump_2024_04",
    "miyodeya_2024on": "mi_yodeya_api_2024_on",
    "wikipedia_en": "wikipedia_en",
    "se_hermeneutics": "stackexchange_hermeneutics",
    "se_history": "stackexchange_history",
    "se_christianity": "stackexchange_christianity",
    "wikipedia_he": "wikipedia_he",
    "miyodeya_comments": "mi_yodeya_comments",
    "se_hermeneutics_comments": "stackexchange_hermeneutics_comments",
    "se_history_comments": "stackexchange_history_comments",
    "se_christianity_comments": "stackexchange_christianity_comments",
    "wikiquote_en": "wikiquote_en",
    "wiktionary_en": "wiktionary_en",
    "hewiki_templates": "wikipedia_he_templates",
}


def book_of(ref, titles):
    """The book (index) a canonical Sefaria ref belongs to: the longest title that starts it
    ("Kaf HaChayim on Shulchan Arukh, Orach Chayim 4:23" -> that commentary, not the Shulchan
    Arukh)."""
    parts = re.split(r"(?<=[\w')])(?=[ ,])", ref)
    for k in range(len(parts), 0, -1):
        t = "".join(parts[:k]).strip()
        if t in titles:
            return t
    return None


def rows_of(pairs, cats):
    for p in pairs:
        if p["source"].startswith("cc_"):
            raise SystemExit(f"a Common Crawl pair ({p['source']}) reached the export: its license isn't CC BY-SA")
        book = book_of(p["sefaria_ref"], cats) if cats else None
        yield {
            "citation": p["raw"],
            "sefaria_ref": p["sefaria_ref"],
            "sefaria_url": p["href"],
            "resolves_as_written": p["clean"],
            "categories": cats.get(book, []) if cats else [],
            "source": SOURCE_NAMES.get(p["source"], p["source"]),
            "source_url": p["where"],
        }


def main():
    pairs = json.load(open(SRC))["pairs"]
    cats = json.load(open(CATEGORIES, encoding="utf-8")) if os.path.exists(CATEGORIES) else {}
    if not cats:
        print(f"warning: no {CATEGORIES}; `categories` left empty (run sefaria_pairs.py index)")
    os.makedirs(os.path.join(OUT, "data"), exist_ok=True)
    n = collections.Counter()
    no_book = 0
    with open(os.path.join(OUT, "data", "test.jsonl"), "w", encoding="utf-8") as f:
        for p, row in zip(pairs, rows_of(pairs, cats)):
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            n[row["source"]] += 1
            n["_mangled" if not p["clean"] else "_clean"] += 1
            no_book += cats and not row["categories"]
    if os.path.exists(SRC_HE):
        he = json.load(open(SRC_HE, encoding="utf-8"))["pairs"]
        with open(os.path.join(OUT, "data", "test_he.jsonl"), "w", encoding="utf-8") as f:
            for row in rows_of(he, cats):
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"hebrew: {len(he)} pairs -> data/test_he.jsonl")
    if os.path.exists(SRC_HE_TPL):
        tpl = json.load(open(SRC_HE_TPL, encoding="utf-8"))["pairs"]
        with open(os.path.join(OUT, "data", "test_he_templates.jsonl"), "w", encoding="utf-8") as f:
            for row in rows_of(tpl, cats):
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"hebrew templates: {len(tpl)} pairs -> data/test_he_templates.jsonl")
    if cats:
        print(f"categories: {no_book} rows whose book wasn't found in the index")
    card = open(CARD, encoding="utf-8").read()
    # the card in the repo has a front-matter block for Hugging Face between the two markers
    m = re.search(r"<!-- HF-CARD-START -->\n(.*?)<!-- HF-CARD-END -->", card, re.S)
    open(os.path.join(OUT, "README.md"), "w", encoding="utf-8").write(m.group(1) if m else card)
    total = sum(v for k, v in n.items() if not k.startswith("_"))
    print(f"wrote {total} pairs ({n['_mangled']} mangled, {n['_clean']} resolve as written) -> {OUT}")
    for k, v in sorted(n.items()):
        if not k.startswith("_"):
            print(f"  {k}: {v}")


if __name__ == "__main__":
    def _arg(name):
        i = sys.argv.index(name)
        if i + 1 >= len(sys.argv):
            sys.exit(f"{name} needs a path")
        return os.path.abspath(sys.argv[i + 1])
    if "--src" in sys.argv:            # instead of DATASET_SRC=... before the command
        SRC = _arg("--src")
    if "--src-he" in sys.argv:         # dataset v4: the Hebrew part with its fixes (2026-12-29)
        SRC_HE = _arg("--src-he")
        if not os.path.exists(SRC_HE):
            sys.exit(f"no {SRC_HE}")
    if "--out" in sys.argv:            # a fresh folder: v3's build in dist/hf-dataset stays
        OUT = _arg("--out")
        if os.path.exists(os.path.join(OUT, "data")):
            sys.exit(f"{OUT} already holds a build; name a fresh folder")
    main()

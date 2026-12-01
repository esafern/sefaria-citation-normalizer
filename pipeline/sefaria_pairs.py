#!/usr/bin/env python3
"""Labeled citations from Sefaria's own data: Jastrow's dictionary and Sefaria's linker output.

Source: Sefaria's developer database dump, public and refreshed daily (2.7 GB; the file their
own standalone Docker image downloads):
  https://storage.googleapis.com/sefaria-mongo-backup/dump_small.tar.gz
Unpack only what this needs into pipeline/sefaria_dump/ (gitignored):
  tar xzf dump_small.tar.gz ./dump/sefaria/lexicon_entry.bson ./dump/sefaria/marked_up_text_chunks.bson
Reading BSON needs pymongo's `bson` (development only, never a citenorm dependency):
  python3 -m venv /tmp/dumpvenv && /tmp/dumpvenv/bin/pip install pymongo
  /tmp/dumpvenv/bin/python pipeline/sefaria_pairs.py extract

Two sources, both "text as printed -> the reference Sefaria links it to":
  jastrow  links inside Jastrow's dictionary entries (lexicon_entry): 1903 academic shorthand,
           'Y. Sabb. III, 6a' -> Jerusalem Talmud Shabbat 3:3:10, 'Koh. R. to VII, 11'.
  linker   English citation spans Sefaria's linker resolved in its own library
           (marked_up_text_chunks): 'Shmuel II 19:36' -> II Samuel 19:36, with the citing ref.
The labels are Sefaria's readings, partly machine-made: a disagreement is a candidate mislink,
ours or theirs, for a person to judge. They're not writer-chosen like the web pairs.

Subcommands:
  extract       dump -> pipeline/sefaria_dump/{jastrow,linker}_pairs.json   (offline, bson needed)
  extract_hebrew  dump -> pipeline/sefaria_dump/hebrew_{dict,linker}_pairs.json (offline, bson needed)
  index         dump -> pipeline/sefaria_dump/index_categories.json: each book's title -> its
                   Sefaria category path (for the dataset's `categories` column; needs index.bson:
                   tar xzf dump_small.tar.gz ./dump/sefaria/index.bson)
  sample N      -> pipeline/sefaria_dump/sample.json: N distinct texts, half from each source,
                   only ones worth testing (has a number, not 'Ib.', not already canonical)
  rescore       score sample_scored.json again, no network (labels put in each book's main title)
  eval          resolve the sample (networked; cached, and Sefaria's answers memoized) and score
                   it like the web pairs -> sample_scored.json, the disagreements printed
"""
import collections
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DUMP = os.path.join(HERE, "sefaria_dump")
BSON_DIR = os.path.join(DUMP, "dump", "sefaria")
_LINK = re.compile(r'<a[^>]*data-ref="([^"]*)"[^>]*>(.*?)</a>', re.S)
_SUPER = str.maketrans("\u1d43\u1d47\u1d9c\u1d48", "abcd")       # Jastrow's superscript a-d


def _bson_docs(name):
    import bson                                              # pymongo's; see the docstring
    with open(os.path.join(BSON_DIR, name), "rb") as f:
        yield from bson.decode_file_iter(f)


def _clean(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t)).strip()


def extract():
    jastrow = []
    for d in _bson_docs("lexicon_entry.bson"):
        if d.get("parent_lexicon") != "Jastrow Dictionary":
            continue
        t = json.dumps(d.get("content", {}), ensure_ascii=False).replace('\\"', '"')
        for ref, txt in _LINK.findall(t):
            if not ref.startswith("Jastrow"):
                jastrow.append({"raw": _clean(txt), "sefaria_ref": ref, "where": d.get("headword")})
    linker = []
    for d in _bson_docs("marked_up_text_chunks.bson"):
        if d.get("language") != "en":
            continue
        for s in d.get("spans", []):
            if s.get("type") == "citation" and s.get("ref"):
                linker.append({"raw": _clean(s.get("text") or ""), "sefaria_ref": s["ref"],
                               "where": d.get("ref"), "version": d.get("versionTitle")})
    for name, rows in (("jastrow", jastrow), ("linker", linker)):
        with open(os.path.join(DUMP, f"{name}_pairs.json"), "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False)
        print(f"{name}: {len(rows)} pairs, {len({r['raw'] for r in rows})} distinct texts")


HEBREW_DICTS = ("Sefer HaShorashim", "Animadversions by Elias Levita on Sefer HaShorashim", "Krupnik Dictionary")
# a dictionary's links to its own entries (or another dictionary's) are cross-references, not citations
_DICT_REFS = ("A Dictionary of the Talmud", "Ben Yehuda Dictionary", "Kovetz Yesodot", "Jastrow", "Klein",
              "BDB", "Sefer HaShorashim,", "Krupnik")


def extract_hebrew():
    """Hebrew-script citations with Sefaria's links: Radak's Sefer HaShorashim (and Levita's notes)
    and Krupnik's Dictionary of the Talmud (lexicon_entry), and the Hebrew spans of Sefaria's linker
    on its own library (marked_up_text_chunks). For testing only, like the Jastrow pairs."""
    he = re.compile(r"[\u05d0-\u05ea]")
    dicts = []
    for d in _bson_docs("lexicon_entry.bson"):
        if d.get("parent_lexicon") not in HEBREW_DICTS:
            continue
        t = json.dumps(d.get("content", {}), ensure_ascii=False).replace('\\"', '"')
        for ref, txt in _LINK.findall(t):
            txt = _clean(txt)
            if he.search(txt) and not ref.startswith(_DICT_REFS) and re.search(r"\d", ref):
                dicts.append({"raw": txt, "sefaria_ref": ref, "where": d.get("headword"),
                              "source": "dict_" + d["parent_lexicon"].split()[0].lower()})
    linker = []
    for d in _bson_docs("marked_up_text_chunks.bson"):
        if d.get("language") != "he":
            continue
        for sp in d.get("spans", []):
            if sp.get("type") == "citation" and sp.get("ref"):
                linker.append({"raw": _clean(sp.get("text") or ""), "sefaria_ref": sp["ref"],
                               "where": d.get("ref"), "version": d.get("versionTitle"), "source": "linker_he"})
    for name, rows in (("hebrew_dict", dicts), ("hebrew_linker", linker)):
        with open(os.path.join(DUMP, f"{name}_pairs.json"), "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False)
        print(f"{name}: {len(rows)} pairs, {len({r['raw'] for r in rows})} distinct texts")


def index_categories():
    out, alt = {}, {}
    for d in _bson_docs("index.bson"):
        prim = d.get("title")
        if prim and d.get("categories"):
            out[prim] = d["categories"]
        for t in (d.get("schema") or {}).get("titles", []) or []:
            if t.get("lang") == "en" and t.get("text"):
                alt.setdefault(t["text"], prim)
        if prim:
            alt.setdefault(prim, prim)
    for name, obj in (("index_categories.json", out), ("index_titles.json", alt)):
        with open(os.path.join(DUMP, name), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
    print(f"{len(out)} books, {len(alt)} English titles -> {DUMP}")


def canonical_ref(ref, titles):
    """Sefaria's labels sometimes use another of a book's titles ("Tosefta Kilaim 3:12",
    "Bereishit Rabbah 96:5"); put the book's main title in front, as /api/name would."""
    parts = re.split(r"(?<=[\w')])(?=[ ,])", ref)
    for k in range(len(parts), 0, -1):
        t = "".join(parts[:k]).strip()
        if t in titles:
            return titles[t] + ref[len("".join(parts[:k])):]
    return ref


def _titles():
    path = os.path.join(DUMP, "index_titles.json")
    if not os.path.exists(path):
        raise SystemExit("no index_titles.json: run sefaria_pairs.py index (needs index.bson)")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _score(rows):
    """Score rows that already have our answer ('ours'); labels put in their main title."""
    sys.path[:0] = [ROOT, HERE]
    from benchmark import classify
    from web_pairs import _layer_noise
    titles = _titles()
    tally = collections.defaultdict(collections.Counter)
    for r in rows:
        if "ours" not in r:
            tally[r["source"]]["unavailable"] += 1
            continue
        label = canonical_ref(r["sefaria_ref"], titles)
        k = classify(r["ours"], label)
        if k == "WRONG" and _layer_noise(r["raw"], r["ours"], label):
            k = "label_noise"
        r["label"], r["outcome"] = label, k
        tally[r["source"]][k] += 1
    return tally


def report(rows, tally):
    for src, c in tally.items():
        print(f"{src:8} n={sum(c.values())}: " + ", ".join(
            f"{k} {c[k]}" for k in ("correct", "coarser", "finer", "label_noise", "WRONG", "unresolved",
                                    "unavailable")))
    for r in rows:
        if r.get("outcome") == "WRONG":
            print(f"  WRONG [{r['source']}] {r['raw']!r} -> {r['ours']}  (Sefaria: {r['label']})")


def rescore():
    """Score sample_scored.json again without asking Sefaria (labels, scoring rules changed)."""
    path = os.path.join(DUMP, "sample_scored.json")
    with open(path, encoding="utf-8") as f:
        rows = json.load(f)
    tally = _score(rows)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    report(rows, tally)


def worth_testing(raw, ref):
    """A citation worth resolving: has a number, starts with a word, isn't 'Ib.'/'ibid' (needs
    the previous citation), and isn't already Sefaria's own form of the reference."""
    r = raw.translate(_SUPER)
    if not re.search(r"\d|\b[IVXL]+\b", r) or re.match(r"^\s*(?:ib\.?|ibid\.?)\b", r, re.I):
        return False
    if not re.match(r"^[A-Za-z\u1e00-\u1eff]", r):    # 'IV), 5': a fragment, its work said earlier
        return False
    title = re.split(r"\s\d", ref)[0]
    return not r.startswith(title)


def worth_testing_he(raw, ref):
    """A Hebrew citation worth resolving: Hebrew letters and a number (a digit, or Hebrew letters
    with a geresh/gershayim), not "שם" (ibid: the work is named earlier), at least two words."""
    r = raw.replace("\u05f4", '"').replace("\u05f3", "'")
    if not re.search(r"[\u05d0-\u05ea]", r) or len(r.split()) < 2:
        return False
    if re.match(r"^\s*(?:ו?שם|ibid)\b", r):
        return False
    return bool(re.search(r"\d|[\u05d0-\u05ea]['\"]", r))


def sample(n, seed=20261129, names=("jastrow", "linker"), out_name="sample.json", test=None):
    test = test or worth_testing
    out = []
    for name in names:
        with open(os.path.join(DUMP, f"{name}_pairs.json"), encoding="utf-8") as f:
            rows = json.load(f)
        first = {}
        for r in rows:                                     # one row per distinct text
            if r["raw"] not in first and test(r["raw"], r["sefaria_ref"]):
                first[r["raw"]] = dict(r, source=r.get("source") or name)
        pool = sorted(first.values(), key=lambda r: r["raw"])
        random.Random(seed).shuffle(pool)
        out += pool[: n // 2]
        print(f"{name}: {len(first)} distinct texts worth testing; sampled {min(n // 2, len(pool))}")
    with open(os.path.join(DUMP, out_name), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


def evaluate():
    sys.path[:0] = [ROOT, HERE]
    os.environ.setdefault("CITENORM_API_MEMO", os.path.join(HERE, "web_pairs_raw", "api_memo.json"))
    from citenorm import code_fingerprint
    from citenorm.resolve import resolve, Cache, ResolverUnavailable, save_api_memo
    name = os.environ.get("SEFARIA_SAMPLE", "sample")         # sample, or sample_he
    with open(os.path.join(DUMP, f"{name}.json"), encoding="utf-8") as f:
        rows = json.load(f)
    cache = Cache(os.path.join(DUMP, f"resolve_cache_{name}.{code_fingerprint()}.json"))
    for i, r in enumerate(rows, 1):
        try:
            r["ours"] = resolve(r["raw"].translate(_SUPER), cache=cache, polite=0.3)
        except ResolverUnavailable:
            continue
        if i % 25 == 0:
            cache.save()
            save_api_memo()
            print(f"  {i}/{len(rows)}", flush=True)
    cache.save()
    save_api_memo()
    tally = _score(rows)
    with open(os.path.join(DUMP, f"{name}_scored.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    report(rows, tally)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "extract":
        extract()
    elif cmd == "extract_hebrew":
        extract_hebrew()
    elif cmd == "rescore":
        rescore()
    elif cmd == "index":
        index_categories()
    elif cmd == "sample_he":
        sample(int(sys.argv[2]) if len(sys.argv) > 2 else 2000, names=("hebrew_dict", "hebrew_linker"),
               out_name="sample_he.json", test=worth_testing_he)
    elif cmd == "sample":
        sample(int(sys.argv[2]) if len(sys.argv) > 2 else 2000)
    elif cmd == "eval":
        evaluate()
    else:
        print(__doc__)

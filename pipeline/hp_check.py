#!/usr/bin/env python3
"""Check our Halachipedia links against the references Sefaria's linker found on the same page.

Halachipedia runs Sefaria's linker plugin, and Sefaria's developer database dump records the
references it found on each page (webpages collection; sefaria_dump/hp_page_refs.json, built from
it for the 250 cached pages). That's a page-level label: not which footnote cites what, but which
references the page contains. So when we link a footnote's citation by a guess-prone route - a
Sefaria suggestion, the title list, or a convention - and our reference isn't among the page's,
it's a likely mislink (ours, or a miss of the linker's): a row for the review sheet.
Since 2026-12-07 the page references are today's linker on the page's footnotes
(hp_labels/page_refs_live.json, pipeline/hp_live.py) where we hold the page, else the records.

Inputs (read only): the cached page texts (pipeline/hp_cache, in the main clone), the citation
strings Sefaria's linker couldn't resolve (hp_failures.json), the page references.

  python3 pipeline/hp_check.py [N]      # networked; N citations sampled (default 600)
      -> pipeline/hp_check/results.json, flagged.json (rows for mislink_review.py)
"""
import collections
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "hp_check")
PAGE_REFS = os.path.join(HERE, "sefaria_dump", "hp_page_refs.json")
SEED = 20261130


def _cache_dir():
    for d in (os.path.join(HERE, "hp_cache"),
              os.path.expanduser("~/work/sefaria-citation-normalizer/pipeline/hp_cache")):
        if os.path.isdir(d):
            return d
    raise SystemExit("no hp_cache (the cached Halachipedia pages)")


def citations():
    """(raw, page key, footnote) for each unresolved citation string found in a footnote."""
    from hp_live import PageRefs                    # live answers where held, else the records
    refs = PageRefs(PAGE_REFS)
    fails = {s.strip() for s in json.load(open(os.path.join(HERE, "hp_failures.json"), encoding="utf-8"))
             if isinstance(s, str) and len(s.strip()) > 3}
    out, seen = [], set()
    d = _cache_dir()
    for fn in sorted(os.listdir(d)):
        key = fn[3:-5]
        if key not in refs:
            continue
        text = json.load(open(os.path.join(d, fn), encoding="utf-8"))
        for note in re.findall(r"<ref[^>]*>(.*?)</ref>", text, re.S):
            for s in fails:
                if s in note and s not in seen:
                    seen.add(s)
                    out.append((s, key, note))
    return out, refs


def _agrees(url, page_refs):
    from benchmark import classify
    return any(classify(url, r) in ("correct", "coarser", "finer") for r in page_refs)


def main(n=600):
    sys.path[:0] = [ROOT, HERE]
    os.makedirs(OUT, exist_ok=True)
    os.environ.setdefault("CITENORM_API_MEMO", os.path.join(OUT, "api_memo.json"))
    from citenorm.resolve import explain, _convention_used, save_api_memo
    cites, refs = citations()
    cites.sort()
    random.Random(SEED).shuffle(cites)
    cites = cites[:n]
    results, tally, unavailable = [], collections.Counter(), []
    for i, (raw, key, note) in enumerate(cites, 1):
        r = explain(raw, polite=0.3)
        url = r.get("url")
        if r.get("outcome") == "unavailable":
            tally["unavailable"] += 1
            unavailable.append({"raw": raw, "page": key,
                                "why": next((x["text"] for x in r["steps"] if x["step"] == "error"), "")})
            continue
        if not url:
            tally["unlinked"] += 1
            continue
        via = next((s.get("via") for s in r["steps"] if s["step"] == "matched"), None)
        conv = _convention_used(raw, url)
        risky = via in ("suggestion", "title list") or bool(conv)
        agrees = _agrees(url, refs[key])
        tally[("risky" if risky else "safe") + (" agrees" if agrees else " not on page")] += 1
        at = note.find(raw)
        results.append({"raw": raw, "page": key, "ours": url, "via": via, "convention": conv,
                        "agrees": agrees, "page_refs": refs[key], "refs_source": refs.source(key),
                        "context": f"https://halachipedia.com/index.php?title={key} - footnote: "
                                   + re.sub(r"\s+", " ", note[max(0, at - 120):at + len(raw) + 120]).strip()})
        if i % 50 == 0:
            save_api_memo()
            print(f"  {i}/{len(cites)} {dict(tally)}", flush=True)
    save_api_memo()
    flagged = [r for r in results if not r["agrees"] and (r["via"] in ("suggestion", "title list") or r["convention"])]
    json.dump(results, open(os.path.join(OUT, "results.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(flagged, open(os.path.join(OUT, "flagged.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(unavailable, open(os.path.join(OUT, "unavailable.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(cites)} citations: {dict(tally)}; {len(flagged)} flagged for review -> {OUT}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 600)

#!/usr/bin/env python3
"""Which works are most cited in English halachic text but lack a real English
translation on Sefaria? Count linked detections per index title, then sample each
title's text and measure English coverage (versions-existence is too noisy — even
Hebrew-only works carry stub/community 'en' versions)."""
import glob, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from collections import Counter

if __name__ != "__main__":
    # importing it ran the script and rewrote data/english_gap.json (2026-12-24, found checking an import)
    raise ImportError("pipeline/eng_gap.py is a script: run it, don't import it")
from jsonio import dump_atomic
from findrefs import HEADERS

HERE = os.path.dirname(__file__)
UA = {"User-Agent": HEADERS["User-Agent"]}      # citenorm's (audit 2026-12-24, finding 9)
_LOC = re.compile(r"[\s,]+\d+[ab]?(?:[:.\-]\d+[ab]?)*$")


def index_title(ref):
    prev = None
    while ref != prev:
        prev, ref = ref, _LOC.sub("", ref).strip()
    return ref


def flatten(x):
    if isinstance(x, str):
        return [x]
    out = []
    for e in (x or []):
        out += flatten(e)
    return out


def coverage(title, cache):
    if title in cache:
        return cache[title]
    try:
        d = json.loads(urllib.request.urlopen(urllib.request.Request(
            "https://www.sefaria.org/api/texts/" + urllib.parse.quote(title) + "?context=0",
            headers=UA), timeout=15).read())
        he = [s for s in flatten(d.get("he")) if s.strip()]
        en = [s for s in flatten(d.get("text")) if s.strip()]
        cov = len(en) / max(len(he), 1)
    except urllib.error.HTTPError as e:
        if e.code >= 500:
            raise SystemExit(f"Sefaria answered {e.code} for {title!r}; rerun later")
        cov = -1  # Sefaria answered: not a base text
    except Exception as e:
        # no answer is not "not a base text": stop, cache nothing for it (the finding 4 mistake,
        # audit 2026-12-15, here too)
        dump_atomic(cache, cache_path)
        raise SystemExit(f"Sefaria did not answer for {title!r} ({e}); answers so far are cached: rerun later")
    cache[title] = cov
    time.sleep(0.3)
    return cov


# count linked detections per index title
freq = Counter()
for f in glob.glob(os.path.join(HERE, "hp_cache", "fr_*.json")):
    for r in json.load(open(f)):
        if r.get("refs"):
            for ref in r["refs"]:
                freq[index_title(ref)] += 1
if not freq:
    sys.exit(f"no find-refs answers in {os.path.join(HERE, 'hp_cache')}: nothing to count; "
             f"data/english_gap.json left as it is")

cache_path = os.path.join(HERE, "eng_cov_cache.json")
cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
rows = []
for title, n in freq.most_common(160):
    if n < 4 or not re.search(r"[A-Za-z]{3}", title):
        continue
    cov = coverage(title, cache)
    rows.append((title, n, cov))
    if len(rows) % 25 == 0:
        dump_atomic(cache, cache_path)
dump_atomic(cache, cache_path)

gap = sorted([(t, n, c) for t, n, c in rows if 0 <= c < 0.4], key=lambda x: -x[1])
dump_atomic([{"work": t, "citations": n, "en_coverage": round(c, 2)} for t, n, c in gap],
            os.path.join(HERE, "..", "data", "english_gap.json"), indent=1)
print(f"checked {len(rows)} present index-titles; {len(gap)} with <40% English coverage")
print("\nMOST-CITED works lacking (near-)full English translation:")
for t, n, c in gap[:30]:
    print(f"  {n:5}  {int(c*100):3}% en  {t}")

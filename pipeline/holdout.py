#!/usr/bin/env python3
"""The held-out set: citations the resolver is never developed on.

Development uses the 19,227 web pairs (pipeline/web_pairs.py) and the first Jastrow/linker
sample (pipeline/sefaria_pairs.py). Fixes made by looking at those are measured on those, so
their numbers are optimistic. This set is scored only at milestones, and reported next to the
development numbers (docs/EVALUATION.md). The rule: don't look at its failures while developing.
If one is fixed anyway, its row moves to development and a fresh held-out sample is drawn.

Two parts:
  web     pairs mined after 2026-11-24 (Mi Yodeya, English Wikipedia), the Stack Exchange
          comments (Mi Yodeya and three other sites), and English Wikiquote and Wiktionary, whose
          text isn't in the development set;
          labeled by their writers, like the web pairs.
  sefaria a second Jastrow + linker sample (another seed, none of the first sample's texts);
          labeled by Sefaria (see sefaria_pairs.py).

  python3 pipeline/holdout.py build            # offline: draws both parts -> pipeline/holdout/
  python3 pipeline/holdout.py verify           # networked: the web part's labels checked live
  python3 pipeline/holdout.py eval [--show]    # networked: scores both; --show lists the
                                               # failures (then they're no longer held out)
"""
import collections
import glob
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "holdout")
RAW = os.path.join(HERE, "web_pairs_raw")
DUMP = os.path.join(HERE, "sefaria_dump")
SEED = 20261130
# never developed on: pairs mined after 2026-11-24, and the Stack Exchange comments (first mined
# 2026-11-30, straight into this set)
SINCE_FILES = ("*from_2026*_pairs.jsonl", "wikipedia_en_2026*_pairs.jsonl", "*comments_pairs.jsonl",
               "wikiquote_*_pairs.jsonl", "wiktionary_*_pairs.jsonl")


def build(n_sefaria=1000):
    sys.path[:0] = [HERE]
    from web_pairs import href_to_tref, consistent
    from sefaria_pairs import worth_testing
    os.makedirs(OUT, exist_ok=True)
    dev = json.load(open(os.path.join(RAW, "web_pairs_full.json"), encoding="utf-8"))["pairs"]
    dev_raw = {r["raw"] for r in dev}
    seen, web = set(), []
    for pat in SINCE_FILES:
        for fn in sorted(glob.glob(os.path.join(RAW, pat))):
            for line in open(fn, encoding="utf-8"):
                r = json.loads(line)
                r["tref"] = href_to_tref(r["href"])
                k = (r["raw"], r["tref"])
                if (r["tref"] and k not in seen and r["raw"] not in dev_raw
                        and re.search(r"[A-Za-z]", r["raw"]) and consistent(r["raw"], r["tref"])):
                    seen.add(k)
                    web.append(r)
    with open(os.path.join(OUT, "web_raw.json"), "w", encoding="utf-8") as f:
        json.dump(web, f, ensure_ascii=False, indent=1)
    first = {r["raw"] for r in json.load(open(os.path.join(DUMP, "sample.json"), encoding="utf-8"))}
    out = []
    for name in ("jastrow", "linker"):
        rows = json.load(open(os.path.join(DUMP, f"{name}_pairs.json"), encoding="utf-8"))
        pick = {}
        for r in rows:
            if r["raw"] not in pick and r["raw"] not in first and worth_testing(r["raw"], r["sefaria_ref"]):
                pick[r["raw"]] = dict(r, source=name)
        pool = sorted(pick.values(), key=lambda r: r["raw"])
        random.Random(SEED).shuffle(pool)
        out += pool[:n_sefaria]
    with open(os.path.join(OUT, "sefaria_sample.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"held out: {len(web)} web pairs, {len(out)} Jastrow/linker citations -> {OUT}")


def verify():
    # web.json was rebuilt on 2026-12-28 (pipeline/remine.py holdout): labels from the commentary
    # a link opens (label_from). Verifying again from web_raw.json would put the old labels back.
    old = os.path.join(OUT, "web.json")
    if os.path.exists(old) and "--force" not in sys.argv and any(
            "label_from" in r for r in json.load(open(old, encoding="utf-8"))):
        sys.exit("holdout/web.json holds labels from remine.py holdout, which verify would undo; "
                 "--force to verify anyway")
    sys.path[:0] = [HERE]
    from web_pairs import _name
    from jsonio import dump_atomic
    cache_path = os.path.join(OUT, "name_cache.json")
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    rows = json.load(open(os.path.join(OUT, "web_raw.json"), encoding="utf-8"))
    out = []
    for r in rows:
        # saved to this run's own cache file (it went to web_pairs' name cache, over its answers)
        gold = _name(r["tref"], cache, cache_path)
        if gold:
            r["sefaria_ref"], r["clean"] = gold, bool(_name(r["raw"], cache, cache_path))
            out.append(r)
    dump_atomic(cache, cache_path)
    dump_atomic(out, os.path.join(OUT, "web.json"), indent=1)
    print(f"web: {len(rows)} pairs, {len(out)} with a live label -> holdout/web.json")


def evaluate(show=False):
    sys.path[:0] = [ROOT, HERE]
    os.environ.setdefault("CITENORM_API_MEMO", os.path.join(OUT, "api_memo.json"))
    from benchmark import classify
    from citenorm import code_fingerprint
    from citenorm.resolve import resolve, Cache, ResolverUnavailable, save_api_memo
    from web_pairs import _layer_noise
    from sefaria_pairs import _score, _SUPER
    cache = Cache(os.path.join(OUT, f"resolve_cache.{code_fingerprint()}.json"))

    def answer(raw):
        try:
            return resolve(raw.translate(_SUPER), cache=cache, polite=0.3)
        except ResolverUnavailable:
            return "unavailable"

    web = json.load(open(os.path.join(OUT, "web.json"), encoding="utf-8"))
    tally = collections.defaultdict(collections.Counter)
    sef = json.load(open(os.path.join(OUT, "sefaria_sample.json"), encoding="utf-8"))
    # answers are saved every 50 and on any exit, so a stopped run keeps what it asked
    # (audit 2026-12-15, finding 8)
    try:
        for i, r in enumerate(web, 1):
            url = answer(r["raw"])
            kind = "web_clean" if r["clean"] else "web_mangled"
            if i % 50 == 0:
                cache.save()
                save_api_memo()
            if url == "unavailable":
                tally[kind]["unavailable"] += 1
                continue
            k = classify(url, r["sefaria_ref"])
            if k == "WRONG" and _layer_noise(r["raw"], url, r["sefaria_ref"]):
                k = "label_noise"
            r["ours"], r["outcome"] = url, k
            tally[kind][k] += 1
        for i, r in enumerate(sef, 1):
            url = answer(r["raw"])
            if url != "unavailable":
                r["ours"] = url
            if i % 50 == 0:
                cache.save()
                save_api_memo()
                print(f"  {i}/{len(sef)}", flush=True)
    finally:
        cache.save()
        save_api_memo()
    for src, c in _score(sef).items():
        tally[src].update(c)
    stamp = {"code_fingerprint": code_fingerprint(), "counts": {k: dict(v) for k, v in tally.items()}}
    with open(os.path.join(OUT, f"scores.{code_fingerprint()}.json"), "w", encoding="utf-8") as f:
        json.dump(stamp, f, indent=1)
    for kind, c in tally.items():
        print(f"{kind:12} n={sum(c.values())}: " + ", ".join(
            f"{k} {c[k]}" for k in ("correct", "coarser", "finer", "label_noise", "WRONG", "unresolved",
                                    "unavailable")))
    if show:
        print("\nfailures shown: these rows are no longer held out once worked on")
        for r in web + sef:
            if r.get("outcome") == "WRONG":
                print(f"  WRONG [{r.get('source')}] {r['raw']!r} -> {r.get('ours')}  "
                      f"(label: {r.get('label', r.get('sefaria_ref'))})")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        build()
    elif cmd == "verify":
        verify()
    elif cmd == "eval":
        evaluate(show="--show" in sys.argv)
    else:
        print(__doc__)

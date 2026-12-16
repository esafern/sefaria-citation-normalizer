#!/usr/bin/env python3
"""Run the deterministic resolver over a set of mined citations. Everything that
resolves (rules propose -> Sefaria verifies) becomes an auto-verified pair with
no labeling. What's left is the knowledge tier for hand-labeling.

  python3 pipeline/auto_resolve.py        the source-sheet trawl (v3_candidates.json)
  python3 pipeline/auto_resolve.py hp     Halachipedia's failures (hp_failures.json)

The two sets were two copies of this script (hp_resolve.py, merged here 2026-12-16; audit
2026-12-15, finding 15); each keeps its own files, workers and pacing.

Polite: low concurrency, per-call delay, cached. Uses the lightweight /api/name
(not the ML find-refs), but still paced to be a light guest.
"""
import json, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import threading

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
from citenorm import rules
from citenorm.resolve import _sefaria_up
from jsonio import dump_atomic

# input, name cache, resolved, unresolved, workers, seconds per /api/name call, progress every
SETS = {
    "v3": ("v3_candidates.json", "name_cache.json", "auto_resolved.json", "unresolved_for_labeling.json",
           3, 0.15, 100),
    "hp": ("hp_failures.json", "hp_name_cache.json", "hp_auto_resolved.json", "hp_unresolved.json",
           2, 0.2, 200),
}
which = sys.argv[1] if len(sys.argv) > 1 else "v3"
if which not in SETS:
    sys.exit(f"usage: auto_resolve.py [{'|'.join(SETS)}]")
IN, CACHE, OUT_RESOLVED, OUT_UNRESOLVED, WORKERS, DELAY, EVERY = SETS[which]

BASE = "https://www.sefaria.org"
cands = json.load(open(os.path.join(HERE, IN), encoding="utf-8"))
already = {d["raw"] for d in json.load(open(os.path.join(HERE, "..", "data", "citation_dataset.json"), encoding="utf-8"))}
todo = [c for c in cands if c not in already]

cache_path = os.path.join(HERE, CACHE)
cache = json.load(open(cache_path, encoding="utf-8")) if os.path.exists(cache_path) else {}
_lock = threading.Lock()
UNAVAILABLE = object()


def name(q):
    if q in cache:
        return cache[q]
    try:
        d = json.loads(urllib.request.urlopen(BASE + "/api/name/" + urllib.parse.quote(q), timeout=15).read())
        r = {"ref": d.get("ref"), "url": d.get("url")} if d.get("is_ref") and d.get("url") else None
    except Exception as e:
        # a 500 while Sefaria otherwise answers is about this input (Sefaria issue #4186): no ref.
        # Any other failure is an outage: not "no reference", never cached (audit 2026-12-15, finding 4)
        if not (getattr(e, "code", None) == 500 and _sefaria_up()):
            time.sleep(DELAY)
            return UNAVAILABLE
        r = None
    with _lock:
        cache[q] = r
    time.sleep(DELAY)
    return r


resolved, unresolved, unavailable = [], [], []
done = [0]


def work(raw):
    hit, down = None, False
    for cand in rules.candidates(raw):
        r = name(cand)
        if r is UNAVAILABLE:
            down = True          # an earlier spelling unanswered: a later hit may not be the first
            break
        if r:
            hit = (cand, r)
            break
    with _lock:
        if down:
            unavailable.append(raw)
        elif hit:
            resolved.append({"raw": raw, "matched": hit[0],
                             "sefaria_ref": hit[1]["ref"], "url": BASE + "/" + hit[1]["url"].lstrip("/")})
        else:
            unresolved.append(raw)
        done[0] += 1
        if done[0] % EVERY == 0:
            print(f"  {done[0]}/{len(todo)}  resolved so far: {len(resolved)}", flush=True)
            dump_atomic(cache, cache_path)


print(f"{which}: {len(todo)} new candidates (excl. {len(cands)-len(todo)} already in dataset)", flush=True)
with ThreadPoolExecutor(WORKERS) as ex:
    list(ex.map(work, todo))
dump_atomic(cache, cache_path)
if unavailable:
    sys.exit(f"Sefaria did not answer for {len(unavailable)} citations; nothing written "
             f"(answers so far are cached): rerun later")
dump_atomic(resolved, os.path.join(HERE, OUT_RESOLVED), indent=1)
dump_atomic(sorted(unresolved), os.path.join(HERE, OUT_UNRESOLVED), indent=1)
print(f"\nDONE: {len(resolved)} auto-verified pairs (rules+Sefaria); "
      f"{len(unresolved)} unresolved -> knowledge tier for labeling")

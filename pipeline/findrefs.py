"""Sefaria's linker, /api/find-refs, for the pipeline's scripts: one copy (audit 2026-12-24, finding 9).

find_refs(body, cache_dir) sends the text, polls /api/async/<task> until the answer is ready, and
keeps the results in cache_dir (one file per text, named by the text's md5: the builtin hash() is
randomized per process, so keys built from it can't be found by a later run).

What it never does: keep or return an answer it didn't get. A network error raises; so does no
answer within the polls; nothing is saved then, and the next run asks again. (Two of the six copies
this replaces returned [] on a network error, and link_readiness saved null on a timeout: both read
later as "no citations".) Every request sends citenorm's User-Agent (four copies sent
"citation-research/0.1").

find_refs_debug, with debug=1, stays in link_readiness.py: its answers keep the debug record.
"""
import hashlib
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from citenorm.resolve import USER_AGENT  # noqa: E402
from jsonio import MISSING, dump_atomic, load_cached  # noqa: E402

SEFARIA = "https://www.sefaria.org"
HEADERS = {"User-Agent": USER_AGENT + " pipeline", "Content-Type": "application/json"}


def _results(d):
    """The results list of a ready /api/async answer (its result may come as a JSON string)."""
    res = d.get("result")
    if isinstance(res, str):
        res = json.loads(res)
    body = res.get("body", res) if isinstance(res, dict) else {}
    return (body.get("results") if isinstance(body, dict) else None) or []


def find_refs(body, cache_dir, prefix="fr_", polls=20, poll_delay=1.5, submit_delay=0.0, timeout=40):
    """find-refs results for `body`, cached in cache_dir/<prefix><md5>.json. Raises on a network
    error or when no answer is ready after `polls` polls; nothing is cached then. A cached null
    (written by older code on a timeout) is asked again."""
    key = os.path.join(cache_dir, prefix + hashlib.md5(body.encode()).hexdigest() + ".json")
    cached = load_cached(key)
    if cached is not MISSING and cached is not None:
        return cached
    if submit_delay:
        time.sleep(submit_delay)
    req = urllib.request.Request(SEFARIA + "/api/find-refs",
                                 data=json.dumps({"text": {"title": "", "body": body}}).encode(),
                                 headers=HEADERS)
    tid = json.loads(urllib.request.urlopen(req, timeout=timeout).read())["task_id"]
    for _ in range(polls):
        time.sleep(poll_delay)
        poll = urllib.request.Request(f"{SEFARIA}/api/async/{tid}", headers=HEADERS)
        d = json.loads(urllib.request.urlopen(poll, timeout=timeout).read())
        if d.get("ready"):
            results = _results(d)
            os.makedirs(cache_dir, exist_ok=True)
            dump_atomic(results, key)
            return results
    raise RuntimeError(f"find-refs: no answer after {polls} polls")

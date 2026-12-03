#!/usr/bin/env python3
"""Measure Sefaria's linker (find-refs) on our labeled citations, scored like citenorm.

The linker is where Sefaria now puts citation understanding, so this measures it directly on
the same writer-labeled citations citenorm is measured on, and compares the two answer by answer.

Citations are sent in batches, one per line (25 per request by default), so a run of ~19,000
needs ~800 requests rather than one per citation. Caveat: lines in a batch are unrelated, but the
linker reads context, so a neighbouring line can occasionally sway it. Requests are paced and
cached (pipeline/link_cache/, by batch text), so a rerun asks only for batches not seen before.

  python3 pipeline/linker_eval.py dev [--limit N]       # the 19,227 development pairs
  python3 pipeline/linker_eval.py holdout [--limit N]   # the held-out web pairs (counts only)
  python3 pipeline/linker_eval.py failures [--limit N]  # citations the linker failed on when
                                                        # mined (2026-07/08): how many it links now
Options: --batch 25 (citations per request), --pause 10 (seconds between requests).
Polite by default: one request at a time, 10 s apart, answers polled at widening intervals (3 s up
to 20 s); a slow answer waits 2, then 4 minutes; HTTP 403/429 or three batches in a row without an
answer end the run. Everything received is cached, so a rerun resumes.
Each answer keeps the linker's debug record (find-refs?debug=1): the options it considered, the
parts it matched, any context it used - the features for confidence by kind of answer.
Results: pipeline/linker_eval/<set>.json (per citation), and a summary printed.
"""
import collections
import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "linker_eval")


def _url(ref):
    import re
    m = re.match(r"^(.*?)\s+(\d[\w:\-]*)$", ref or "")
    title, sec = (m.group(1), m.group(2)) if m else (ref or "", "")
    return "https://www.sefaria.org/" + title.replace(" ", "_") + ("." + sec.replace(":", ".") if sec else "")


class Refused(Exception):
    """Sefaria asked us to slow down or stop (HTTP 429 or 403): end the run, don't retry."""


def link(citations, batch=25, pause=10.0):
    """{citation: {"refs": [...] or None, "failed": bool}} - None for a line the linker found nothing in."""
    from link_readiness import find_refs_debug, CACHE
    import urllib.error
    out, misses = {}, 0
    for i in range(0, len(citations), batch):
        lines = [c.replace("\n", " ") for c in citations[i:i + batch]]
        body = "\n".join(lines)
        cached = os.path.exists(os.path.join(CACHE, "dbg-" + __import__("hashlib").md5(body.encode()).hexdigest() + ".json"))
        for attempt in range(3):
            try:
                ans = find_refs_debug(body)
                misses = 0
                break
            except urllib.error.HTTPError as e:
                if e.code in (403, 429):
                    raise Refused(f"Sefaria answered {e.code} at lines {i + 1}-{i + len(lines)}; stopped. "
                                  "Answers so far are cached; rerun later to resume.")
                print(f"  retry {attempt + 1} after {e}", flush=True)
                time.sleep(120 * (attempt + 1))
            except Exception as e:                       # a slow or failed answer: wait well, ask again
                print(f"  retry {attempt + 1} after {e}", flush=True)
                time.sleep(120 * (attempt + 1))
        else:
            misses += 1
            print(f"  skipped lines {i + 1}-{i + len(lines)}: no answer after 3 tries", flush=True)
            if misses >= 3:
                raise Refused("three batches in a row without an answer; stopped. Rerun later to resume.")
            continue
        res = ans["results"]
        for r, dbg in zip(res, ans["debug"]):
            r["debug"] = dbg
        starts, pos = [], 0
        for line in lines:
            starts.append((pos, pos + len(line)))
            pos += len(line) + 1
        for (a, b), c in zip(starts, lines):
            spans = [r for r in res if r.get("startChar", -1) >= a and r.get("endChar", -1) <= b
                     and r.get("type") in (None, "citation")]
            got = [s for s in spans if s.get("refs") and not s.get("linkFailed")]
            out[c] = ({"refs": got[0]["refs"], "failed": False, "spans": len(spans), "debug": got[0].get("debug")}
                      if got else {"refs": None, "failed": bool(spans), "spans": len(spans),
                                   "debug": spans[0].get("debug") if spans else None})
        print(f"  {min(i + batch, len(citations))}/{len(citations)}", flush=True)
        if not cached:
            time.sleep(pause)
    return out


def score(rows, answers):
    """Adds linker_ref / linker_outcome to rows with a label; returns tallies."""
    from benchmark import classify
    from web_pairs import _layer_noise
    tally = collections.defaultdict(collections.Counter)
    for r in rows:
        a = answers.get(r["raw"].replace("\n", " "))
        if a is None:
            continue
        kind = "clean" if r.get("clean") else "mangled"
        if not a["refs"]:
            k = "unresolved"
        else:
            url = _url(a["refs"][0])
            k = classify(url, r["sefaria_ref"])
            if k == "WRONG" and _layer_noise(r["raw"], url, r["sefaria_ref"]):
                k = "label_noise"
            if len(a["refs"]) > 1:
                tally[kind]["multiple_refs"] += 1
            r["linker_ref"] = a["refs"]
        r["linker_debug"] = a.get("debug")
        r["linker_outcome"] = k
        tally[kind][k] += 1
    return tally


def compare(rows):
    """Cross-tab: citenorm's outcome vs the linker's, for rows that have both."""
    good = ("correct", "coarser", "finer", "label_noise")
    ct = collections.Counter()
    for r in rows:
        if "linker_outcome" in r and "outcome" in r and not r.get("clean"):
            ours = "right" if r["outcome"] in good else ("wrong" if r["outcome"] == "WRONG" else "none")
            theirs = "right" if r["linker_outcome"] in good else (
                "wrong" if r["linker_outcome"] == "WRONG" else "none")
            ct[(ours, theirs)] += 1
    return ct


def _print(tally):
    for kind, c in tally.items():
        print(f"{kind:8} n={sum(v for k, v in c.items() if k != 'multiple_refs')}: " + ", ".join(
            f"{k} {c[k]}" for k in ("correct", "coarser", "finer", "label_noise", "WRONG", "unresolved",
                                    "multiple_refs")))


def main(argv):
    sys.path[:0] = [ROOT, HERE]
    if not argv or argv[0] not in ("dev", "holdout", "failures"):
        print(__doc__)
        return 2
    which = argv[0]
    opt = {k: float(argv[argv.index(f"--{k}") + 1]) for k in ("limit", "batch", "pause") if f"--{k}" in argv}
    os.makedirs(OUT, exist_ok=True)
    if which == "failures":
        strs = set()
        for fn in glob.glob(os.path.join(HERE, "hp_failures*.json")) + [os.path.join(HERE, "miyodeya_failures.json")]:
            strs |= {s.strip() for s in json.load(open(fn, encoding="utf-8")) if isinstance(s, str) and len(s.strip()) > 3}
        cites = sorted(strs)
        if "limit" in opt:
            __import__("random").Random(20261130).shuffle(cites)
            cites = cites[:int(opt["limit"])]
        ans = link(cites, int(opt.get("batch", 25)), opt.get("pause", 10.0))
        n_linked = sum(1 for a in ans.values() if a["refs"])
        json.dump(ans, open(os.path.join(OUT, "failures.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"earlier linker failures: {len(ans)} sent, {n_linked} linked now ({100 * n_linked / max(1, len(ans)):.0f}%)")
        return 0
    src = (os.path.join(HERE, "web_pairs_raw", "web_pairs_full_scored.json") if which == "dev"
           else os.path.join(HERE, "holdout", "web.json"))
    data = json.load(open(src, encoding="utf-8"))
    rows = data if isinstance(data, list) else data["pairs"]
    if "limit" in opt:
        rows = rows[:int(opt["limit"])]
    ans = link(sorted({r["raw"].replace("\n", " ") for r in rows}), int(opt.get("batch", 25)), opt.get("pause", 10.0))
    tally = score(rows, ans)
    json.dump(rows, open(os.path.join(OUT, f"{which}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    _print(tally)
    if which == "dev":
        print("citenorm vs linker, mangled (ours, linker):", dict(compare(rows)))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Refused as e:
        sys.exit(str(e))

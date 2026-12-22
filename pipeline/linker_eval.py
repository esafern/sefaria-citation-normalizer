#!/usr/bin/env python3
"""Measure Sefaria's linker (find-refs) on our labeled citations, scored like citenorm.

The linker is where Sefaria now puts citation understanding, so this measures it directly on
the same writer-labeled citations citenorm is measured on, and compares the two answer by answer.

Citations are sent in batches, one per line (25 per request by default), so a run of ~19,000
needs ~800 requests rather than one per citation. Caveat: lines in a batch are unrelated, but the
linker reads context, so a neighboring line can occasionally sway it. Requests are paced and
cached (pipeline/link_cache/, by batch text), so a rerun asks only for batches not seen before.

  python3 pipeline/linker_eval.py dev [--limit N]       # the 19,227 development pairs
  python3 pipeline/linker_eval.py holdout [--limit N]   # the held-out web pairs (counts only)
  python3 pipeline/linker_eval.py failures [--limit N]  # citations the linker failed on when
                                                        # mined (2026-07/08): how many it links now
  python3 pipeline/linker_eval.py context               # after dev: resend the answers that used
                                                        # context, one citation per request
  python3 pipeline/linker_eval.py isolate               # after dev: resend the citations of the
                                                        # batches skipped in dev_run.log, one per request
  python3 pipeline/linker_eval.py merge                 # after both: dev.json with those answers sent
                                                        # alone in place of the batch ones -> dev_alone.json
  python3 pipeline/linker_eval.py diff OLD NEW          # offline: two runs' per-citation answers
                                                        # (e.g. dev_alone.json 2026-12-22/dev_alone.json)
Options: --batch 25 (citations per request), --pause 10 (seconds between requests),
--run NAME (a fresh run: its own answer cache, pipeline/link_cache/NAME/, and its own outputs,
pipeline/linker_eval/NAME/; without it, the first run's, which a rerun only resumes).
A rerun to see Sefaria's changes takes --run, with the same batch size, so its batches are the
same texts as before; log the dev step to pipeline/linker_eval/NAME/dev_run.log (isolate reads it).
Polite by default: one request at a time, 10 s apart, answers polled at widening intervals (3 s up
to 20 s); a slow answer waits 2, then 4 minutes; HTTP 403/429 or three batches in a row without an
answer end the run. A batch that gets HTTP 500 while a known-good probe answers is a crash of that
text, not an outage: it is recorded (<set>_crashes.jsonl) and the run goes on. Everything received is cached, so a rerun resumes.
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


PROBE = "Genesis 1:1"


def _alive():
    """True if find-refs answers a known-good line now (not cached): an HTTP 500 on our text is
    then the text's own crash, not an outage."""
    import urllib.request
    from link_readiness import UA
    try:
        req = urllib.request.Request("https://www.sefaria.org/api/find-refs",
            data=json.dumps({"text": {"title": "", "body": PROBE}}).encode(), headers=UA)
        tid = json.loads(urllib.request.urlopen(req, timeout=30).read())["task_id"]
        for wait in (3, 3, 4, 5, 5, 10, 10, 10, 15, 15, 20, 20):
            time.sleep(wait)
            d = json.loads(urllib.request.urlopen("https://www.sefaria.org/api/async/" + tid, timeout=30).read())
            if d.get("ready"):
                return True
    except Exception:
        pass
    return False


def link(citations, batch=25, pause=10.0, crash_log=None):
    """{citation: {"refs": [...] or None, "failed": bool}} - None for a line the linker found nothing in.
    A batch that gets HTTP 500 twice while a known-good probe answers is recorded as crashing
    ({"crashed": True} for each of its lines, and one line in crash_log) and the run goes on; only
    failures with the probe also failing count toward the three-in-a-row stop."""
    import link_readiness as LR
    from link_readiness import find_refs_debug
    import urllib.error
    out, misses = {}, 0
    for i in range(0, len(citations), batch):
        lines = [c.replace("\n", " ") for c in citations[i:i + batch]]
        body = "\n".join(lines)
        cached = os.path.exists(os.path.join(LR.CACHE, "dbg-" + __import__("hashlib").md5(body.encode()).hexdigest() + ".json"))
        crashed, errors500, ans = False, 0, None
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
                errors500 += e.code == 500
                time.sleep(pause * 6)
                if errors500 >= 2 and _alive():
                    crashed = True
                    break
                time.sleep(120 * attempt)
            except Exception as e:                       # a slow or failed answer: wait well, ask again
                print(f"  retry {attempt + 1} after {e}", flush=True)
                time.sleep(120 * (attempt + 1))
        if crashed:
            print(f"  crashed lines {i + 1}-{i + len(lines)}: HTTP 500 while the probe answers", flush=True)
            for c in lines:
                out[c] = {"refs": None, "failed": False, "crashed": True, "spans": 0, "debug": None}
            if crash_log:
                with open(crash_log, "a") as f:
                    f.write(json.dumps({"lines": lines}, ensure_ascii=False) + "\n")
            time.sleep(pause)
            continue
        if ans is None:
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
        if a.get("crashed"):
            k = "crashed"
        elif not a["refs"]:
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
                                    "crashed", "multiple_refs")))


def main(argv):
    sys.path[:0] = [ROOT, HERE]
    if not argv or argv[0] not in ("dev", "holdout", "failures", "context", "isolate", "merge", "diff"):
        print(__doc__)
        return 2
    which = argv[0]
    if which == "diff":
        return _diff(argv[1:])
    opt = {k: float(argv[argv.index(f"--{k}") + 1]) for k in ("limit", "batch", "pause") if f"--{k}" in argv}
    if "--run" in argv:
        global OUT
        import link_readiness as LR
        name = argv[argv.index("--run") + 1]
        OUT = os.path.join(HERE, "linker_eval", name)
        LR.CACHE = os.path.join(HERE, "link_cache", name)
        os.makedirs(LR.CACHE, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    crash_log = os.path.join(OUT, f"{which}_crashes.jsonl")
    if which in ("context", "isolate"):
        return _alone(which, opt, crash_log)
    if which == "merge":
        return _merge()
    if which == "failures":
        strs = set()
        for fn in glob.glob(os.path.join(HERE, "hp_failures*.json")) + [os.path.join(HERE, "miyodeya_failures.json")]:
            strs |= {s.strip() for s in json.load(open(fn, encoding="utf-8")) if isinstance(s, str) and len(s.strip()) > 3}
        cites = sorted(strs)
        if "limit" in opt:
            __import__("random").Random(20261130).shuffle(cites)
            cites = cites[:int(opt["limit"])]
        ans = link(cites, int(opt.get("batch", 25)), opt.get("pause", 10.0), crash_log)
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
    ans = link(sorted({r["raw"].replace("\n", " ") for r in rows}), int(opt.get("batch", 25)), opt.get("pause", 10.0),
               crash_log)
    tally = score(rows, ans)
    json.dump(rows, open(os.path.join(OUT, f"{which}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    _print(tally)
    if which == "dev":
        print("citenorm vs linker, mangled (ours, linker):", dict(compare(rows)))
    return 0


def _alone(which, opt, crash_log):
    """Resend dev citations one per request, so no other line can lend context or crash the batch.
    context: the dev answers whose debug record shows context used (in a batch, that context could
    come from another line). isolate: the citations of the batches dev_run.log lists as skipped."""
    import re
    rows = json.load(open(os.path.join(OUT, "dev.json"), encoding="utf-8"))
    if which == "context":
        cites = sorted({r["raw"].replace("\n", " ") for r in rows if r.get("linker_ref")
                        and any(x.get("context_type") for x in (r.get("linker_debug") or []))})
    else:
        # the batches skipped (no answer) and, since the crash check of 2026-12-06, the ones that crashed
        dev = sorted({r["raw"].replace("\n", " ") for r in rows})
        log = open(os.path.join(OUT, "dev_run.log"), encoding="utf-8").read()
        cites = [c for a, b in re.findall(r"(?:skipped|crashed) lines (\d+)-(\d+)", log)
                 for c in dev[int(a) - 1:int(b)]]
    if "limit" in opt:
        cites = cites[:int(opt["limit"])]
    print(f"{which}: {len(cites)} citations, one per request", flush=True)
    ans = link(cites, 1, opt.get("pause", 10.0), crash_log)
    json.dump(ans, open(os.path.join(OUT, f"{which}_alone.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n = collections.Counter("crashed" if a.get("crashed") else "linked" if a["refs"] else "unlinked" for a in ans.values())
    print(dict(n))
    if which == "context":
        by = {r["raw"].replace("\n", " "): r for r in rows}
        sub = [dict(by[c]) for c in ans]
        for r in sub:
            r.pop("linker_ref", None)
        _print(score(sub, ans))
        print("in the batch run:", dict(collections.Counter(by[c]["linker_outcome"] for c in ans)))
    return 0


def _merge():
    """dev.json with the answers sent alone (context_alone.json, isolate_alone.json) in place of the
    batch answers for those citations; each row's linker_mode says which (batch / alone)."""
    rows = json.load(open(os.path.join(OUT, "dev.json"), encoding="utf-8"))
    alone = {}
    for name in ("context_alone.json", "isolate_alone.json"):
        alone.update(json.load(open(os.path.join(OUT, name), encoding="utf-8")))
    sub = [r for r in rows if r["raw"].replace("\n", " ") in alone]
    for r in sub:
        for k in ("linker_ref", "linker_debug", "linker_outcome"):
            r.pop(k, None)
        r["linker_mode"] = "alone"
    score(sub, alone)
    for r in rows:
        r.setdefault("linker_mode", "batch" if "linker_outcome" in r else None)
    json.dump(rows, open(os.path.join(OUT, "dev_alone.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    tally = collections.defaultdict(collections.Counter)
    for r in rows:
        if "linker_outcome" in r:
            tally["clean" if r.get("clean") else "mangled"][r["linker_outcome"]] += 1
    _print(tally)
    print("citenorm vs linker, mangled (ours, linker):", dict(compare(rows)))
    print(f"-> {os.path.join(OUT, 'dev_alone.json')} ({len(sub)} rows answered alone)")
    return 0


def _diff(argv):
    """Per citation, the linker's outcome in two runs (dev.json or dev_alone.json files; a bare name
    is read in pipeline/linker_eval/): counts per kind, the moves between outcomes, and every
    citation that became WRONG or stopped being WRONG. Offline."""
    if len(argv) != 2:
        print("usage: linker_eval.py diff OLD NEW")
        return 2
    paths = [p if os.path.isabs(p) or os.path.exists(p) else os.path.join(HERE, "linker_eval", p) for p in argv]
    old, new = ({r["raw"]: r for r in json.load(open(p, encoding="utf-8"))} for p in paths)
    print(diff_rows(old, new))
    return 0


def diff_rows(old, new):
    """The text of _diff's report, from two {raw: row} maps."""
    good = ("correct", "coarser", "finer", "label_noise")
    def kind(o):
        return None if o is None else "right" if o in good else o
    out = []
    common = sorted(set(old) & set(new))
    out.append(f"{len(common)} citations in both; {len(set(old) - set(new))} only in OLD, "
               f"{len(set(new) - set(old))} only in NEW")
    for part in ("mangled", "clean"):
        rows = [c for c in common if bool(new[c].get("clean")) == (part == "clean")]
        a = collections.Counter(old[c].get("linker_outcome") for c in rows)
        b = collections.Counter(new[c].get("linker_outcome") for c in rows)
        out.append(f"{part} n={len(rows)}: " + ", ".join(
            f"{k} {a[k]} -> {b[k]}" for k in ("correct", "coarser", "finer", "label_noise", "WRONG",
                                              "unresolved", "crashed")))
        moves = collections.Counter((kind(old[c].get("linker_outcome")), kind(new[c].get("linker_outcome")))
                                    for c in rows)
        out += [f"   {x} -> {y}: {n}" for (x, y), n in sorted(moves.items(), key=lambda m: -m[1]) if x != y]
        same_kind_moved = sum(1 for c in rows if kind(old[c].get("linker_outcome")) == kind(new[c].get("linker_outcome"))
                              and old[c].get("linker_ref") != new[c].get("linker_ref"))
        out.append(f"   same kind, another reference: {same_kind_moved}")
    for title, test in (("became WRONG", lambda x, y: y == "WRONG" != x),
                        ("no longer WRONG", lambda x, y: x == "WRONG" != y)):
        hits = [c for c in common if test(old[c].get("linker_outcome"), new[c].get("linker_outcome"))]
        out.append(f"{title}: {len(hits)}")
        out += [f"   {c!r} [{new[c].get('sefaria_ref')}]: {old[c].get('linker_ref')} ({old[c].get('linker_outcome')})"
                f" -> {new[c].get('linker_ref')} ({new[c].get('linker_outcome')})" for c in hits]
    return "\n".join(out)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Refused as e:
        sys.exit(str(e))

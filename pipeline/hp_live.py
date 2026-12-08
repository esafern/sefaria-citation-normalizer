#!/usr/bin/env python3
"""Live find-refs on the Halachipedia footnotes we hold, as page references.

Sefaria's webpages records (what hp_labels.py agree and hp_check.py compare against) are old: on
the "Bosis" page they held references today's linker no longer gives (LESSONS 21). This asks the
linker now, on the footnotes of the pages already fetched (pipeline/hp_labels/pages.json); nothing
is fetched from Halachipedia.

Each page's footnotes go together, one per line, in requests of up to 8,000 characters, so any
context the linker uses comes from the page itself. A footnote with an unclosed "(" goes alone:
such text makes find-refs answer HTTP 500 (2026-12-07), and alone it costs only itself.
Polite: one request at a time, 10 s apart; HTTP 403/429 or three failures in a row with the
probe also failing end the run; answers cached (pipeline/link_cache/), so a rerun resumes.

  python3 pipeline/hp_live.py run [--limit N]   # -> pipeline/hp_labels/page_refs_live.json,
                                                #    hp_live.jsonl (one line per request)
  python3 pipeline/hp_live.py compare           # offline: live references vs the webpages records,
                                                #    and citenorm's agreement against each
"""
import json
import os
import re
import sys
import time
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "hp_labels")
LIVE = os.path.join(OUT, "page_refs_live.json")
LOG = os.path.join(OUT, "hp_live.jsonl")
MAX = 8000


def requests_for(page):
    """[(kind, [footnote, ...])]: chunks of whole footnotes up to MAX characters, and each
    footnote with an unclosed "(" alone."""
    from hp_labels import _plain
    notes = [_plain(n) for n in re.findall(r"<ref[^>/]*>(.*?)</ref>", page["text"], re.S)]
    notes = [n for n in notes if n]
    out, cur = [], []
    for n in notes:
        if n.count("(") > n.count(")"):
            out.append(("alone_unclosed", [n]))
            continue
        if cur and sum(len(x) + 1 for x in cur) + len(n) > MAX:
            out.append(("chunk", cur))
            cur = []
        cur.append(n)
    if cur:
        out.append(("chunk", cur))
    return out


def ask(body, pause):
    """("ok", answer) | ("crashed", None) | ("failed", None)."""
    from link_readiness import find_refs_debug
    from linker_eval import Refused, _alive
    errors500 = 0
    for attempt in range(3):
        try:
            return "ok", find_refs_debug(body)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                raise Refused(f"Sefaria answered {e.code}; stopped. Answers are cached; rerun to resume.")
            errors500 += e.code == 500
            print(f"  retry {attempt + 1} after {e}", flush=True)
            time.sleep(pause * 6)
            if errors500 >= 2 and _alive():
                return "crashed", None
            time.sleep(120 * attempt)
        except Exception as e:
            print(f"  retry {attempt + 1} after {e}", flush=True)
            time.sleep(120 * (attempt + 1))
    return "failed", None


def run(limit=None, pause=10.0):
    sys.path[:0] = [os.path.dirname(HERE), HERE]
    from link_readiness import CACHE
    from linker_eval import Refused
    import hashlib
    pages = json.load(open(os.path.join(OUT, "pages.json"), encoding="utf-8"))
    keys = sorted(pages)[:limit] if limit else sorted(pages)
    live = json.load(open(LIVE, encoding="utf-8")) if os.path.exists(LIVE) else {}
    misses = 0
    log = open(LOG, "a", encoding="utf-8")
    for i, key in enumerate(keys, 1):
        if key in live and live[key].get("complete"):
            continue
        refs, crashed, failed = set(), 0, 0
        for kind, notes in requests_for(pages[key]):
            body = "\n".join(n.replace("\n", " ") for n in notes)
            cached = os.path.exists(os.path.join(CACHE, "dbg-" + hashlib.md5(body.encode()).hexdigest() + ".json"))
            status, ans = ask(body, pause)
            got = []
            if status == "ok":
                misses = 0
                for r in ans["results"]:
                    if r.get("refs") and not r.get("linkFailed") and r.get("type") in (None, "citation"):
                        got.append(r["refs"][0])
                refs |= set(got)
            elif status == "crashed":
                crashed += 1
            else:
                failed += 1
                misses += 1
                if misses >= 3:
                    log.close()
                    json.dump(live, open(LIVE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
                    raise Refused("three requests in a row without an answer; stopped. Rerun later to resume.")
            log.write(json.dumps({"page": key, "kind": kind, "status": status, "notes": len(notes),
                                  "chars": len(body), "refs": got,
                                  "text": body if kind == "alone_unclosed" else None},
                                 ensure_ascii=False) + "\n")
            log.flush()
            if not cached:
                time.sleep(pause)
        live[key] = {"refs": sorted(refs), "crashed": crashed, "failed": failed, "complete": failed == 0}
        json.dump(live, open(LIVE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        print(f"  {i}/{len(keys)} {key}: {len(refs)} refs, crashed {crashed}, failed {failed}", flush=True)
    log.close()
    done = [v for v in live.values() if v.get("complete")]
    print(f"done: {len(done)} pages complete, {sum(len(v['refs']) for v in done)} references, "
          f"{sum(v['crashed'] for v in live.values())} requests crashed -> {LIVE}")
    return 0


def _norm(key):
    return re.sub(r"[^a-z0-9]", "", key.lower())


class PageRefs:
    """Page references for the agreement set and hp_check (owner, 2026-12-07): the live answers
    (page_refs_live.json: today's linker on the page's footnotes) where we hold the page, else the
    webpages records (old revisions, whole page), marked by source(). Keys are matched loosely
    ("Cutting_One_s_Nails" = "Cutting_One's_Nails")."""

    def __init__(self, records_path):
        self.live, self.rec = {}, {}
        if os.path.exists(LIVE):
            for k, v in json.load(open(LIVE, encoding="utf-8")).items():
                if v.get("complete"):
                    self.live.setdefault(_norm(k), v["refs"])
        if os.path.exists(records_path):
            for k, v in json.load(open(records_path, encoding="utf-8")).items():
                self.rec.setdefault(_norm(k), v)

    def source(self, key):
        n = _norm(key)
        return "live" if n in self.live else "records" if n in self.rec else None

    def get(self, key, default=None):
        n = _norm(key)
        return self.live.get(n, self.rec.get(n, default))

    def __contains__(self, key):
        return self.source(key) is not None

    def __getitem__(self, key):
        if key not in self:
            raise KeyError(key)
        return self.get(key)


def compare():
    """Pages in both: references only in the records, only live, in both. Then citenorm's readings
    (agreement.jsonl) scored against each: agree (an exact match among the page's references),
    near (coarser or finer), not on page."""
    import collections
    sys.path[:0] = [os.path.dirname(HERE), HERE]
    from benchmark import classify
    live = json.load(open(LIVE, encoding="utf-8"))
    rec = json.load(open(os.path.join(OUT, "page_refs.json"), encoding="utf-8"))
    rec_n = {_norm(k): v for k, v in rec.items()}
    live_n = {}
    for k, v in live.items():                      # one entry per page (pages.json holds 17 twice)
        live_n.setdefault(_norm(k), v)
    both = [k for k in live_n if k in rec_n]
    print(f"pages: {len(live_n)} distinct live, {len(both)} also in the records")
    c = collections.Counter()
    for k in both:
        a, b = set(rec_n[k]), set(live_n[k]["refs"])
        c["both"] += len(a & b)
        c["records only"] += len(a - b)
        c["live only"] += len(b - a)
    print(f"references on those pages (exact strings): {dict(c)}")
    ours = {}
    for line in open(os.path.join(OUT, "agreement.jsonl"), encoding="utf-8"):
        d = json.loads(line)
        ours[d["citation"]] = d["ours"]
    spans = json.load(open(os.path.join(OUT, "spans.json"), encoding="utf-8"))

    def kind(url, refs):
        if not url:
            return "unlinked"
        ks = {classify(url, r) for r in refs}
        return "agree" if "correct" in ks else "near" if ks & {"coarser", "finer"} else "not on page"
    seen, ct = set(), collections.Counter()
    for sp in spans:
        k = _norm(sp["page"])
        if k not in both or sp["citation"] not in ours or (k, sp["citation"]) in seen:
            continue
        seen.add((k, sp["citation"]))
        url = ours[sp["citation"]]
        ct[(kind(url, rec_n[k]), kind(url, live_n[k]["refs"]))] += 1
    print(f"citenorm's readings on those pages, {len(seen)} (page, citation): records -> live")
    for (a, b), n in sorted(ct.items(), key=lambda kv: -kv[1]):
        print(f"  {a:12} -> {b:12} {n}")
    for which, idx in (("records", 0), ("live", 1)):
        t = collections.Counter()
        for key, n in ct.items():
            t[key[idx]] += n
        print(f"  against {which}: {dict(t)}")
    return 0


def main(argv):
    if argv and argv[0] == "compare":
        return compare()
    if not argv or argv[0] != "run":
        print(__doc__)
        return 2
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    from linker_eval import Refused
    try:
        return run(limit)
    except Refused as e:
        return str(e)


if __name__ == "__main__":
    sys.path[:0] = [os.path.dirname(HERE), HERE]
    sys.exit(main(sys.argv[1:]))

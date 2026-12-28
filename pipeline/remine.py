#!/usr/bin/env python3
"""Re-mine the web pairs with today's clean_anchor (#123, #130), apart from the old files.

Until 2026-12-27 web_pairs.clean_anchor cut a closing bracket whose partner stayed in the text
("Magen Avraham (4:20)" -> "Magen Avraham (4:20"). The miners keep only the cleaned text, so
fixing the rows means mining again. A re-mine also meets pages edited since, so two causes move
the rows, and they are kept apart here:

  A  the old files (web_pairs_raw/*_pairs.jsonl, as mined 2026-11-24 .. 12-01)
  B  today's pages, cleaned the OLD way      A -> B: pages changed (or the miner did)
  C  today's pages, cleaned the new way      B -> C: the bracket fix alone

Every answer the miners fetch is recorded (http/), so B is C's fetch replayed offline with the
old cleaner: the two differ in the cleaning only. The Stack Exchange dumps are fixed files, so
for them A must equal B exactly: the check that the method reproduces the old mining.

Nothing here writes into web_pairs_raw/ itself (the miners open their files with "w", and
verify() reads every *_pairs.jsonl there); all goes to web_pairs_raw/remine_<date>/:

  python3 pipeline/remine.py snapshot   # old/: a copy of the old files, checked by sha256
  python3 pipeline/remine.py dumpcheck  # offline: the dumps, mined the old way, give the old files
  python3 pipeline/remine.py mine       # networked: new/ (C), fetches recorded in http/
  python3 pipeline/remine.py replay     # offline: oldclean/ (B) from http/ and the dumps
  python3 pipeline/remine.py compare    # offline: A, B, C row by row -> compare.txt
  python3 pipeline/remine.py build      # networked (/api/name, new strings only): sets/
  python3 pipeline/remine.py sample     # offline: the web sample's rows in the new set
  python3 pipeline/remine.py bracket_only  # offline: the old sets with the bracket fix alone
  python3 pipeline/remine.py relabel    # networked (/api/name): labels from p2= and with= (audit item 2)
  python3 pipeline/remine.py holdout    # networked (/api/name): the held-out web set, both fixes,
                                        # texts and labels only (nothing scored)
  python3 pipeline/remine.py setdiff    # offline: old and new sets, before scoring
  python3 pipeline/remine.py diffsets   # offline: old and new sets, scored, side by side

The held-out web pairs stay out of the development set: a row whose text is a held-out text
(holdout/web_raw.json) is dropped from the new development set and counted.
"""
import collections
import glob
import hashlib
import html
import io
import json
import os
import re
import shutil
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT]
import web_pairs  # noqa: E402
from jsonio import dump_atomic  # noqa: E402

RAW = web_pairs.RAW
W = os.path.join(RAW, os.environ.get("REMINE_DIR", "remine_2026-12-27"))
# the main clone holds the extracted Posts.xml files (read only)
MAIN_RAW = os.path.expanduser("~/work/sefaria-citation-normalizer/pipeline/web_pairs_raw")
SITES = ("hermeneutics", "christianity", "history")
WIKIMEDIA = ("en.wikiquote.org", "en.wiktionary.org", "he.wiktionary.org", "he.wikisource.org")
# when the old Stack Exchange API files were mined (their files' times, UTC): posts created
# after a run's end were not in it
API_RUN_1_END = 1795527960     # 2026-11-24 13:46 UTC: miyodeya_api_pairs.jsonl (development)
API_RUN_2_END = 1795976280     # 2026-11-29 18:18 UTC: miyodeya_api_from_20261124 (held out, v3)
API_RUN_2_FROM = 1795478400    # 2026-11-24 00:00 UTC


def clean_anchor_old(a):
    """web_pairs.clean_anchor as it was until 2026-12-27 (5fa8b1b^)."""
    a = html.unescape(re.sub(r"<[^>]+>", "", a))
    return re.sub(r"\s+", " ", a).strip(" .,;:()[]\u200f\u200e")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ------------------------------------------------------------------ snapshot

OLD_FILES = ["web_pairs_full.json", "web_pairs_v2.json", "web_pairs_he.json", "name_cache.json"]


def snapshot():
    old = os.path.join(W, "old")
    os.makedirs(old, exist_ok=True)
    names = sorted(f for f in os.listdir(RAW) if f.endswith("_pairs.jsonl")) + OLD_FILES
    srcs = [(n, os.path.join(RAW, n)) for n in names]
    srcs += [("data_web_pairs.json", os.path.join(ROOT, "data", "web_pairs.json")),
             ("data_web_pairs_scored.json", os.path.join(ROOT, "data", "web_pairs_scored.json")),
             ("holdout_web_raw.json", os.path.join(HERE, "holdout", "web_raw.json")),
             ("holdout_web.json", os.path.join(HERE, "holdout", "web.json"))]
    manifest = {}
    for n, src in srcs:
        dst = os.path.join(old, n)
        if not os.path.exists(dst):
            shutil.copy2(src, dst)
        a, b = sha(src), sha(dst)
        if a != b:
            sys.exit(f"copy differs: {n}")
        manifest[n] = a
    dump_atomic(manifest, os.path.join(old, "MANIFEST.json"), indent=1)
    print(f"old/: {len(manifest)} files copied, each equal to its source by sha256")


# ------------------------------------------------------------------ record / replay

class Recorder:
    """urllib.request.urlopen, with every answer kept on disk by URL (record), or served from
    there with no network at all (replay). An HTTP error is not kept: the miner retries it."""

    def __init__(self, folder, replay):
        self.folder, self.replay, self.real = folder, replay, urllib.request.urlopen
        os.makedirs(folder, exist_ok=True)

    def path(self, url):
        return os.path.join(self.folder, hashlib.sha256(url.encode()).hexdigest()[:32])

    def __call__(self, req, *a, **k):
        url = req.full_url if isinstance(req, urllib.request.Request) else req
        p = self.path(url)
        if os.path.exists(p):
            return io.BytesIO(open(p, "rb").read())
        if self.replay:
            raise RuntimeError(f"replay: not recorded: {url}")
        body = self.real(req, *a, **k).read()
        with open(p + ".tmp", "wb") as f:
            f.write(body)
        os.replace(p + ".tmp", p)
        with open(os.path.join(self.folder, "INDEX.tsv"), "a", encoding="utf-8") as f:
            f.write(f"{os.path.basename(p)}\t{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{url}\n")
        return io.BytesIO(body)


def _link(dest, rel, target):
    p = os.path.join(dest, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if not os.path.exists(p):
        if not os.path.exists(target):
            sys.exit(f"missing: {target}")
        os.symlink(target, p)


def run_miners(dest, cleaner, replay, dumps_only=False):
    """Every miner whose output went into the development set, dataset v3 or the held-out web
    set, into `dest`, with `cleaner` as clean_anchor."""
    os.makedirs(dest, exist_ok=True)
    _link(dest, "Posts.xml", os.path.join(MAIN_RAW, "Posts.xml"))
    for s in SITES:
        _link(dest, f"{s}/Posts.xml", os.path.join(MAIN_RAW, s, "Posts.xml"))
    for s in ("judaism",) + SITES:
        _link(dest, f"{s}/Comments.xml", os.path.join(RAW, s, "Comments.xml"))
    web_pairs.RAW = dest
    web_pairs.clean_anchor = cleaner
    urllib.request.urlopen = Recorder(os.path.join(W, "http"), replay)
    if replay:   # the recorded answers need no pacing
        web_pairs.time = type("T", (), {"sleep": staticmethod(lambda s: None),
                                        "strftime": staticmethod(time.strftime)})
    web_pairs.mine_stackexchange("judaism", "miyodeya")
    for s in SITES:
        web_pairs.mine_stackexchange(s, f"se_{s}")
    web_pairs.mine_comments("judaism", "miyodeya_comments")
    for s in SITES:
        web_pairs.mine_comments(s, f"se_{s}_comments")
    if dumps_only:
        return
    web_pairs.mine_miyodeya_api()
    for lang in ("en", "he"):
        web_pairs.mine_wikipedia(lang)
    for host in WIKIMEDIA:
        web_pairs.mine_wikipedia(host, source=host.split(".")[1] + "_" + host.split(".")[0])


# ------------------------------------------------------------------ compare

def rows(path):
    return [json.loads(line) for line in open(path, encoding="utf-8")] if os.path.exists(path) else []


def api_created():
    """post id -> creation time, from the recorded Stack Exchange answers."""
    out = {}
    for line in open(os.path.join(W, "http", "INDEX.tsv"), encoding="utf-8"):
        h, _, url = line.rstrip("\n").split("\t")
        if "api.stackexchange.com" in url:
            raw = open(os.path.join(W, "http", h), "rb").read()
            import gzip
            d = json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
            for p in d.get("items", []):
                out[p["post_id"]] = (p["creation_date"], p.get("last_edit_date"))
    return out


def post_id(where):
    m = re.search(r"/a/(\d+)$", where)
    return int(m.group(1)) if m else None


# the old files and what they are made of in the new mining (one file per miner)
def groups():
    """(old files, new file, filter on new rows) per source."""
    created = api_created()

    def window(lo, hi):
        return lambda r: lo <= created.get(post_id(r["where"]), (0,))[0] <= hi
    g = [(["miyodeya_pairs.jsonl"], "miyodeya_pairs.jsonl", None)]
    g += [([f"se_{s}_pairs.jsonl"], f"se_{s}_pairs.jsonl", None) for s in SITES]
    g += [(["miyodeya_comments_pairs.jsonl"], "miyodeya_comments_pairs.jsonl", None)]
    g += [([f"se_{s}_comments_pairs.jsonl"], f"se_{s}_comments_pairs.jsonl", None) for s in SITES]
    g += [(["miyodeya_api_pairs.jsonl"], "miyodeya_api_pairs.jsonl", window(0, API_RUN_1_END)),
          (["miyodeya_api_from_20261124_pairs.jsonl"], "miyodeya_api_pairs.jsonl",
           window(API_RUN_2_FROM, API_RUN_2_END))]
    for lang in ("en", "he"):
        g += [([f"wikipedia_{lang}_pairs.jsonl"], f"wikipedia_{lang}_pairs.jsonl", None),
              ([f"wikipedia_{lang}_20261129_pairs.jsonl"], f"wikipedia_{lang}_pairs.jsonl", None)]
    for host in WIKIMEDIA:
        n = host.split(".")[1] + "_" + host.split(".")[0] + "_pairs.jsonl"
        g += [([n], n, None)]
    return g, created


def _nobr(s):
    """The text with its brackets out and its edges stripped as clean_anchor strips them: the old
    cleaner, having cut a bracket, went on to cut the punctuation it had shielded
    ("Tosafot (ad. loc.)" -> "Tosafot (ad. loc")."""
    return re.sub(r"[()\[\]]", "", s).strip(" .,;:\u200f\u200e")


def match(a_rows, b_rows, key):
    """Pair rows of a and b by key(row); returns (pairs, a left over, b left over)."""
    pool = collections.defaultdict(list)
    for r in b_rows:
        pool[key(r)].append(r)
    pairs, left = [], []
    for r in a_rows:
        k = key(r)
        if pool.get(k):
            pairs.append((r, pool[k].pop(0)))
        else:
            left.append(r)
    return pairs, left, [r for v in pool.values() for r in v]


def compare():
    old, B, C = (os.path.join(W, x) for x in ("old", "oldclean", "new"))
    g, created = groups()
    out = []
    say = out.append
    examples = collections.defaultdict(list)
    tot = collections.Counter()
    for olds, new, keep in g:
        a = [r for f in olds for r in rows(os.path.join(old, f))]
        b = [r for r in rows(os.path.join(B, new)) if not keep or keep(r)]
        c = [r for r in rows(os.path.join(C, new)) if not keep or keep(r)]
        exact = lambda r: (r["where"], r["href"], r["raw"])   # noqa: E731
        same_ab, lost, gained = match(a, b, exact)
        # a link whose text stayed and whose target changed: a moved label
        moved, lost, gained = match(lost, gained, lambda r: (r["where"], r["raw"]))
        edited, lost, gained = match(lost, gained, lambda r: (r["where"], r["href"]))
        same_bc, b_only, c_only = match(b, c, exact)
        br, b_only, c_only = match(b_only, c_only, lambda r: (r["where"], r["href"], _nobr(r["raw"])))
        name = "+".join(olds)
        say(f"{name}: A {len(a)}, B {len(b)}, C {len(c)}")
        say(f"  pages (A->B): same {len(same_ab)}, label moved {len(moved)}, text edited {len(edited)}, "
            f"lost {len(lost)}, gained {len(gained)}")
        say(f"  brackets (B->C): same {len(same_bc)}, text changed {len(br)}, "
            f"only in B {len(b_only)}, only in C {len(c_only)}")
        for k, v in (("moved", moved), ("edited", edited), ("bracket", br)):
            examples[name, k] += [(x["raw"], y["raw"], x["href"], y["href"]) for x, y in v[:5]]
        for k, v in (("lost", lost), ("gained", gained), ("b_only", b_only), ("c_only", c_only)):
            examples[name, k] += [(x["raw"], x["href"]) for x in v[:5]]
        for k, v in (("A", a), ("same_ab", same_ab), ("moved", moved), ("edited", edited),
                     ("lost", lost), ("gained", gained), ("bracket", br), ("b_only", b_only),
                     ("c_only", c_only)):
            tot[k] += len(v)
    say("all: " + ", ".join(f"{k} {v}" for k, v in tot.items()))
    edits = [v[1] for v in created.values() if v[1] and v[1] > API_RUN_1_END]
    say(f"Stack Exchange API posts recorded: {len(created)}; edited after 2026-11-24 13:46 UTC: {len(edits)}")
    say("")
    for (name, k), ex in sorted(examples.items()):
        if ex:
            say(f"{name} {k}:")
            for e in ex:
                say("    " + " | ".join(map(str, e)))
    text = "\n".join(out) + "\n"
    open(os.path.join(W, "compare.txt"), "w", encoding="utf-8").write(text)
    print(text[:6000])


# ------------------------------------------------------------------ build the sets

def _set_folder(name, files):
    """A folder holding just these new files, as verify() reads every *_pairs.jsonl."""
    d = os.path.join(W, "sets", name)
    os.makedirs(d, exist_ok=True)
    for f in glob.glob(os.path.join(d, "*_pairs.jsonl")):
        os.remove(f)
    for out_name, src, keep in files:
        with open(os.path.join(d, out_name), "w", encoding="utf-8") as f:
            for r in rows(os.path.join(W, "new", src)):
                if not keep or keep(r):
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return d


def build():
    """The development set, the v3 English set (web_pairs_v2.json) and the Hebrew set, from the
    new mining, as web_pairs.verify built them. Old strings keep their old answers: the name
    cache is seeded from the old sets (a link's gold ref; for a text, whether it resolved as
    written - the value stored for it is then the row's gold, a stand-in, since verify reads only
    its truth). web_pairs_raw/name_cache.json holds only ~5.5k answers (other runs wrote over it,
    the bug fixed in f76d82a), so without the seed every string would be asked again (~40k
    requests, ~12 h). New strings (a changed text, a gained row) are asked."""
    _, created = groups()

    def window(lo, hi):
        return lambda r: lo <= created.get(post_id(r["where"]), (0,))[0] <= hi
    nc = os.path.join(W, "name_cache.json")
    if not os.path.exists(nc):
        shutil.copy2(os.path.join(W, "old", "name_cache.json"), nc)
    cache = json.load(open(nc, encoding="utf-8"))
    if cache.get("__seeded__") != 2:
        olds = [r for f in ("web_pairs_full.json", "web_pairs_v2.json", "web_pairs_he.json")
                for r in json.load(open(os.path.join(W, "old", f), encoding="utf-8"))["pairs"]]
        # a text that is also some link's tref ("Nehemiah.8.10" was written as a citation)
        # would hand its stand-in to that link as its gold: such texts are asked, not seeded
        trefs = {r["tref"] for r in olds}
        for f in glob.glob(os.path.join(W, "new", "*_pairs.jsonl")):
            trefs |= {web_pairs.href_to_tref(r["href"]) for r in rows(f)}
        for r in olds:
            cache[r["tref"]] = r["sefaria_ref"]
        for r in olds:
            if r["raw"] not in trefs:
                cache[r["raw"]] = r["sefaria_ref"] if r["clean"] else None
        cache["__seeded__"] = 2
        dump_atomic(cache, nc)
        print(f"name cache seeded from {len(olds)} old rows: {len(cache)} entries")
    web_pairs.NAME_CACHE = nc
    held = json.load(open(os.path.join(W, "old", "holdout_web_raw.json"), encoding="utf-8"))
    held_raw = {r["raw"] for r in held}
    dev_files = [("miyodeya_pairs.jsonl", "miyodeya_pairs.jsonl", None),
                 ("miyodeya_api_pairs.jsonl", "miyodeya_api_pairs.jsonl", window(0, API_RUN_1_END)),
                 ("wikipedia_en_pairs.jsonl", "wikipedia_en_pairs.jsonl", None),
                 ("wikipedia_he_pairs.jsonl", "wikipedia_he_pairs.jsonl", None)]
    dev_files += [(f"se_{s}_pairs.jsonl",) * 2 + (None,) for s in SITES]
    v2_files = dev_files[:1] + [("miyodeya_api_pairs.jsonl", "miyodeya_api_pairs.jsonl", window(0, API_RUN_2_END))]
    v2_files += dev_files[2:] + [(f"se_{s}_comments_pairs.jsonl",) * 2 + (None,) for s in SITES]
    v2_files += [(f"{n}_pairs.jsonl",) * 2 + (None,) for n in ("miyodeya_comments", "wikiquote_en", "wiktionary_en")]
    he_files = v2_files + [(f"{n}_pairs.jsonl",) * 2 + (None,) for n in ("wiktionary_he", "wikisource_he")]
    for name, files in (("dev", dev_files), ("v2", v2_files)):
        web_pairs.RAW = _set_folder(name, files)
        web_pairs.OUT = os.path.join(W, "sets", f"{name}.json")
        web_pairs.verify(1000000)
    d = json.load(open(os.path.join(W, "sets", "dev.json"), encoding="utf-8"))
    kept = [r for r in d["pairs"] if r["raw"] not in held_raw]
    print(f"dev: {len(d['pairs']) - len(kept)} rows dropped, their text is a held-out text")
    d["pairs"] = kept
    dump_atomic(d, os.path.join(W, "sets", "dev_full.json"), indent=1)
    web_pairs.RAW = _set_folder("he", he_files)
    web_pairs.verify_he()   # writes web_pairs_he.json into that folder
    shutil.copy2(os.path.join(web_pairs.RAW, "web_pairs_he.json"), os.path.join(W, "sets", "he.json"))


def sample():
    """The web sample (data/web_pairs.json, 500 a source) mapped onto the new development set:
    each old row to its new row by page, link and text with brackets ignored."""
    old = json.load(open(os.path.join(W, "old", "data_web_pairs.json"), encoding="utf-8"))
    new = json.load(open(os.path.join(W, "sets", "dev_full.json"), encoding="utf-8"))["pairs"]
    pairs, lost, rest = match(old["pairs"], new, lambda r: (r["where"], r["href"], _nobr(r["raw"])))
    more, lost, _ = match(lost, rest, lambda r: (r["sefaria_ref"], _nobr(r["raw"])))
    pairs += more
    order = {id(o): i for i, o in enumerate(old["pairs"])}
    pairs.sort(key=lambda p: order[id(p[0])])
    out = [n for _, n in pairs]
    changed = sum(o["raw"] != n["raw"] for o, n in pairs)
    dump_atomic(dict(old, pairs=out), os.path.join(W, "sets", "sample.json"), indent=1)
    print(f"sample: {len(old['pairs'])} old rows, {len(out)} found ({changed} with new text), "
          f"{len(lost)} not found")
    for r in lost:
        print("   not found:", r["raw"], r["href"], r["where"])


def setdiff():
    """Old and new sets row by row, before scoring: development, v3's English part, Hebrew."""
    for name, old_f, new_f in (("development", "web_pairs_full.json", "dev_full.json"),
                               ("v3 English (web_pairs_v2.json)", "web_pairs_v2.json", "v2.json"),
                               ("v3 Hebrew (web_pairs_he.json)", "web_pairs_he.json", "he.json")):
        o = json.load(open(os.path.join(W, "old", old_f), encoding="utf-8"))["pairs"]
        n = json.load(open(os.path.join(W, "sets", new_f), encoding="utf-8"))["pairs"]
        pairs, lost, gained = match(o, n, lambda r: (r["where"], r["href"], _nobr(r["raw"])))
        # a row kept under another page or link (verify keeps the first of each text and tref) is
        # the same row
        more, lost, gained = match(lost, gained, lambda r: (r["sefaria_ref"], _nobr(r["raw"])))
        pairs += more
        br = [(a, b) for a, b in pairs if a["raw"] != b["raw"]]
        cut = sum(1 for r in o if r["raw"].count("(") > r["raw"].count(")")
                  or r["raw"].count("[") > r["raw"].count("]"))
        print(f"{name}: old {len(o)} (unclosed bracket {cut}), new {len(n)}; matched {len(pairs)} "
              f"(text changed by a bracket {len(br)}, of them now resolving as written "
              f"{sum(b['clean'] and not a['clean'] for a, b in br)}, no longer {sum(a['clean'] and not b['clean'] for a, b in br)}; "
              f"label moved {sum(a['sefaria_ref'] != b['sefaria_ref'] for a, b in pairs)}; "
              f"clean flag moved without a text change {sum(a['clean'] != b['clean'] for a, b in pairs if a['raw'] == b['raw'])}), "
              f"only old {len(lost)}, only new {len(gained)}")
        for a, b in pairs:
            if a["sefaria_ref"] != b["sefaria_ref"] or (a["clean"] != b["clean"] and a["raw"] == b["raw"]):
                print(f"   moved: {a['raw']!r} {a['sefaria_ref']} {a['clean']} -> {b['raw']!r} {b['sefaria_ref']} {b['clean']}")
        for tag, rs in (("only old", lost), ("only new", gained)):
            for r in rs[:60]:
                print(f"   {tag}: {r['raw']!r} {r['sefaria_ref']} {r['where']}")


def bracket_only():
    """The old sets with the bracket fix alone: each old row, its text (and clean flag, and score)
    taken from its new row when the two differ by a bracket; rows the page changes gained or lost
    left out of it. -> sets/<name>_bracket.json (and _bracket_scored.json where both are scored)."""
    S = os.path.join(W, "sets")
    jobs = (("dev", os.path.join(W, "old", "web_pairs_full.json"), os.path.join(S, "dev_full.json"),
             os.path.join(S, "old_full_scored.json"), os.path.join(S, "dev_full_scored.json")),
            ("sample", os.path.join(W, "old", "data_web_pairs.json"), os.path.join(S, "sample.json"),
             os.path.join(W, "old", "data_web_pairs_scored.json"), os.path.join(S, "sample_scored.json")),
            ("v2", os.path.join(W, "old", "web_pairs_v2.json"), os.path.join(S, "v2.json"), None, None),
            ("he", os.path.join(W, "old", "web_pairs_he.json"), os.path.join(S, "he.json"), None, None))

    def load(p):
        d = json.load(open(p, encoding="utf-8"))
        return d, (d["pairs"] if isinstance(d, dict) else d)
    for name, old_p, new_p, old_s, new_s in jobs:
        for kind, op, np_ in (("", old_p, new_p), ("_scored", old_s, new_s)):
            if not op:
                continue
            d, o = load(op)
            _, n = load(np_)
            pairs, lost, rest = match(o, n, lambda r: (r["where"], r["href"], _nobr(r["raw"])))
            more, _, _ = match(lost, rest, lambda r: (r["sefaria_ref"], _nobr(r["raw"])))
            new_of = {id(a): b for a, b in pairs + more}
            out, changed = [], 0
            for r in o:
                b = new_of.get(id(r))
                if b is not None and b["raw"] != r["raw"]:
                    changed += 1
                    r = dict(r, raw=b["raw"], clean=b["clean"],
                             **{k: b[k] for k in ("ours", "outcome") if k in b})
                out.append(r)
            dump_atomic(dict(d, pairs=out) if isinstance(d, dict) else out,
                        os.path.join(S, f"{name}_bracket{kind}.json"), indent=1)
            print(f"{name}{kind}: {len(out)} rows, {changed} texts given their bracket back")


def relabel():
    """Audit 2026-12-27: a label from the commentary the link opens beside
    its text, when the citation names it (web_pairs.named_layer), confirmed by /api/name; on the
    bracket-fixed sets. Scored rows are rescored offline from their stored answer (the resolver's
    answer depends on the text alone). -> sets/<name>_relabeled[_scored].json, relabel.txt."""
    from benchmark import classify
    S = os.path.join(W, "sets")
    nc = os.path.join(W, "name_cache.json")
    web_pairs.NAME_CACHE = nc
    cache = json.load(open(nc, encoding="utf-8"))
    out_lines = []
    for name in ("dev", "sample", "v2", "he"):
        for kind in ("", "_scored"):
            p = os.path.join(S, f"{name}_bracket{kind}.json")
            if not os.path.exists(p):
                continue
            d = json.load(open(p, encoding="utf-8"))
            rs = d["pairs"] if isinstance(d, dict) else d
            tally, moves, listed = collections.Counter(), collections.Counter(), []
            for i, r in enumerate(rs):
                t, how = web_pairs.named_layer(r["raw"], r["href"])
                if not t:
                    tally[how] += 1
                    continue
                gold = web_pairs._name(t, cache)
                if not gold:
                    tally[how + ": Sefaria has no such ref"] += 1
                    listed.append(f"   no ref: {r['raw']!r} {t}")
                    continue
                if gold == r["sefaria_ref"]:
                    tally[how + ": same label"] += 1
                    continue
                tally[how + ": relabeled"] += 1
                new = dict(r, sefaria_ref=gold, label_from=how, old_sefaria_ref=r["sefaria_ref"])
                if "outcome" in r and r.get("outcome") != "unavailable":
                    k = classify(r.get("ours"), gold)
                    if k == "WRONG" and web_pairs._layer_noise(r["raw"], r.get("ours"), gold):
                        k = "label_noise"
                    new["outcome"] = k
                    moves[("clean" if r["clean"] else "mangled"), r.get("outcome"), k] += 1
                listed.append(f"   {r['raw']!r}: {r['sefaria_ref']} -> {gold} ({how})"
                              + (f", {r.get('outcome')} -> {new.get('outcome')} (ours {r.get('ours')})"
                                 if "outcome" in r else ""))
                rs[i] = new
            dump_atomic(d, os.path.join(S, f"{name}_relabeled{kind}.json"), indent=1)
            out_lines.append(f"{name}{kind}: {len(rs)} rows; " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items())))
            for (c, a, b), v in sorted(moves.items(), key=lambda kv: -kv[1]):
                out_lines.append(f"  {c}: {a} -> {b}: {v}")
            if kind == "_scored" or name in ("v2", "he"):
                out_lines += listed
    dump_atomic(cache, nc)
    text = "\n".join(out_lines) + "\n"
    open(os.path.join(W, "relabel.txt"), "w", encoding="utf-8").write(text)
    print("\n".join(l for l in out_lines if not l.startswith("   ")))


def holdout():
    """The held-out web set with the bracket and label fixes together, the same rows (#136, #160):
    each row's text from its re-mined row when the two differ by a bracket (rows the pages changed
    keep the old text), then its label from the commentary the link opens (web_pairs.named_layer).
    Texts and labels only: nothing is resolved or scored, and only counts are printed, so its
    failures stay unseen. /api/name answers (the clean flag of a changed text, a new label) go to
    a copy of the held-out set's own name cache. -> sets/holdout_web_raw.json, holdout_web.json."""
    S = os.path.join(W, "sets")
    H = os.path.join(HERE, "holdout")
    new = []
    for f in sorted(glob.glob(os.path.join(W, "new", "*_pairs.jsonl"))):
        new += rows(f)
    nc = os.path.join(W, "holdout_name_cache.json")
    if not os.path.exists(nc):
        shutil.copyfile(os.path.join(H, "name_cache.json"), nc)
    cache = json.load(open(nc, encoding="utf-8"))
    for name in ("web_raw", "web"):
        old = json.load(open(os.path.join(H, f"{name}.json"), encoding="utf-8"))
        pairs, left, rest = match(old, new, lambda r: (r["where"], r["href"], _nobr(r["raw"])))
        more, left, _ = match(left, rest, lambda r: (r["href"], _nobr(r["raw"])))
        new_of = {id(a): b for a, b in pairs + more}
        tally, out = collections.Counter(), []
        for r in old:
            b = new_of.get(id(r))
            if b is None:
                tally["not found in the re-mine (pages), kept"] += 1
                tally["of which end in an unclosed bracket"] += r["raw"].count("(") > r["raw"].count(")")
            elif b["raw"] != r["raw"]:
                tally["text given its bracket back"] += 1
                r = dict(r, raw=b["raw"])
                if "clean" in r:
                    clean = bool(web_pairs._name(r["raw"], cache, nc))
                    tally[f"of which clean {r['clean']} -> {clean}"] += 1
                    r["clean"] = clean
            if "sefaria_ref" in r:
                t, how = web_pairs.named_layer(r["raw"], r["href"])
                gold = web_pairs._name(t, cache, nc) if t else None
                if t and not gold:
                    tally[how + ": Sefaria has no such ref"] += 1
                elif gold and gold != r["sefaria_ref"]:
                    tally[how + ": relabeled"] += 1
                    r = dict(r, sefaria_ref=gold, label_from=how, old_sefaria_ref=r["sefaria_ref"])
            out.append(r)
        dump_atomic(out, os.path.join(S, f"holdout_{name}.json"), indent=1)
        print(f"holdout {name}: {len(out)} rows (was {len(old)}); "
              + ", ".join(f"{k} {v}" for k, v in sorted(tally.items())))
    dump_atomic(cache, nc)


# ------------------------------------------------------------------ old vs new, scored

def diffsets(old_scored, new_scored):
    o = json.load(open(old_scored, encoding="utf-8"))
    n = json.load(open(new_scored, encoding="utf-8"))
    o = o["pairs"] if isinstance(o, dict) else o
    n = n["pairs"] if isinstance(n, dict) else n

    def tally(rs):
        t = collections.defaultdict(collections.Counter)
        for r in rs:
            t["clean" if r["clean"] else "mangled"][r.get("outcome", "unavailable")] += 1
        return t
    for name, rs in (("old", o), ("new", n)):
        for kind, c in sorted(tally(rs).items()):
            print(f"{name} {kind:8} n={sum(c.values())}: " + ", ".join(
                f"{k} {c[k]}" for k in ("correct", "coarser", "finer", "label_noise", "WRONG", "unresolved")))
    pairs, lost, gained = match(o, n, lambda r: (r["where"], r["href"], _nobr(r["raw"])))
    more, lost, gained = match(lost, gained, lambda r: (r["sefaria_ref"], _nobr(r["raw"])))
    pairs += more
    moves = collections.Counter()
    shown = collections.Counter()
    for a, b in pairs:
        cause = "bracket" if a["raw"] != b["raw"] else "same text"
        moves[cause, a.get("outcome"), b.get("outcome"), a["clean"], b["clean"]] += 1
        if a.get("outcome") != b.get("outcome") and shown[a.get("outcome"), b.get("outcome")] < 8:
            shown[a.get("outcome"), b.get("outcome")] += 1
            print(f"    {a.get('outcome')} -> {b.get('outcome')}: {a['raw']!r} -> {b['raw']!r}: "
                  f"{a.get('ours')} -> {b.get('ours')} (gold {b['sefaria_ref']})")
    print(f"matched {len(pairs)}, only old {len(lost)}, only new {len(gained)}")
    for (cause, x, y, ca, cb), k in sorted(moves.items(), key=lambda kv: -kv[1]):
        if x != y or ca != cb:
            print(f"  {cause}: {x}{'' if ca == cb else (' clean' if ca else ' mangled')} -> "
                  f"{y}{'' if ca == cb else (' clean' if cb else ' mangled')}: {k}")
    for name, rs in (("only old", lost), ("only new", gained)):
        c = collections.Counter((r["clean"], r.get("outcome")) for r in rs)
        print(f"  {name}: " + ", ".join(f"{'clean' if k[0] else 'mangled'} {k[1]} {v}" for k, v in sorted(c.items(), key=str)))
    print("new WRONG not WRONG before (same row) or new rows WRONG:")
    for a, b in pairs:
        if b.get("outcome") == "WRONG" and a.get("outcome") != "WRONG":
            print(f"  {a['raw']!r} -> {b['raw']!r}: {a.get('ours')} -> {b.get('ours')} (gold {b['sefaria_ref']}) {b['where']}")
    for b in gained:
        if b.get("outcome") == "WRONG":
            print(f"  new row {b['raw']!r}: {b.get('ours')} (gold {b['sefaria_ref']}) {b['where']}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "snapshot":
        snapshot()
    elif cmd == "mine":
        if not os.path.exists(os.path.join(W, "old", "MANIFEST.json")):
            sys.exit("snapshot first")
        run_miners(os.path.join(W, "new"), web_pairs.clean_anchor, replay=False)
    elif cmd == "dumpcheck":   # offline: the dumps mined the old way must give the old files
        d = os.path.join(W, "dumpcheck")
        run_miners(d, clean_anchor_old, replay=True, dumps_only=True)
        for f in sorted(glob.glob(os.path.join(d, "*_pairs.jsonl"))):
            o = os.path.join(W, "old", os.path.basename(f))
            print(os.path.basename(f), "equal" if sha(f) == sha(o) else "DIFFERS")
    elif cmd == "replay":
        run_miners(os.path.join(W, "oldclean"), clean_anchor_old, replay=True)
    elif cmd == "compare":
        compare()
    elif cmd == "build":
        build()
    elif cmd == "sample":
        sample()
    elif cmd == "bracket_only":
        bracket_only()
    elif cmd == "relabel":
        relabel()
    elif cmd == "holdout":
        holdout()
    elif cmd == "setdiff":
        setdiff()
    elif cmd == "diffsets":
        diffsets(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)

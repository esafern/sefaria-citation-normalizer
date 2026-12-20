#!/usr/bin/env python3
"""Labels for Halachipedia citations, two ways (owner, 2026-12-02: "both").

Halachipedia's footnotes are the citation style citenorm aims at, but they carry no
writer-chosen Sefaria links, so they can't give labeled pairs the free way Mi Yodeya and
Wikipedia did. Two ways to label them:

  agreement   citenorm and Sefaria's linker, working separately, give the same reference: the
              citation's reference as citenorm reads it is one of the references the linker plugin
              recorded for that page (Sefaria's webpages collection; since 2026-12-07 today's linker
              on the page's footnotes where we hold the page, pipeline/hp_live.py). Cheap; holds mostly the easy
              cases, and the two share Sefaria's title tables, so a shared mistake can agree.
              A separate, machine-agreed set: never mixed with writer-labeled pairs.
  hand        a random sample labeled by a person: the reference the footnote means, or
              not_on_sefaria / not_a_citation / unsure. The only route to honest
              Halachipedia numbers; also measures how often the agreement set is wrong.

Held out: the 640 articles of 2,500 bytes or more were mined in development (their unresolved
strings drove rule work); the 262 smaller articles never were. The hand sample comes from the
smaller ones only, and is scored, never debugged on. The agreement set covers all pages and
marks which are held out.

Halachipedia declares no license, so its text stays out of the repo and the published dataset:
pages, footnotes and the sheet live in pipeline/hp_labels/ (gitignored) and ~/Downloads; the repo
keeps only citation strings, page titles and references (data/hp_hand_labels.jsonl).

  python3 pipeline/hp_labels.py seed               # start from the 250 cached development pages
  python3 pipeline/hp_labels.py fetch              # all articles' wikitext (networked, gentle, resumable)
  /tmp/dumpvenv/bin/python pipeline/hp_labels.py refs   # page references from the dump (needs bson)
  python3 pipeline/hp_labels.py spans              # citations in the footnotes (offline)
  python3 pipeline/hp_labels.py agree              # citenorm on every span vs the page (networked)
  python3 pipeline/hp_labels.py sheet [N]          # hand sample -> ~/Downloads/hp_hand_labels.csv
                                                   # (instructions: pipeline/hp_hand_labels_INSTRUCTIONS.txt)
  python3 pipeline/hp_labels.py import FILE        # filled sheet -> data/hp_hand_labels.jsonl
  python3 pipeline/hp_labels.py score              # citenorm, the linker, the agreement set
"""
import collections
import csv
import hashlib
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "hp_labels")
PAGES = os.path.join(OUT, "pages.json")
REFS = os.path.join(OUT, "page_refs.json")
SPANS = os.path.join(OUT, "spans.json")
AGREE = os.path.join(OUT, "agreement.jsonl")
SHEET = os.path.expanduser("~/Downloads/hp_hand_labels.csv")
LABELS = os.path.join(ROOT, "data", "hp_hand_labels.jsonl")
WEBPAGES = os.path.join(HERE, "sefaria_dump", "dump", "sefaria", "webpages.bson")
API = "https://halachipedia.com/api.php"
UA = {"User-Agent": "citenorm-research/0.1 (+https://github.com/esafern/sefaria-citation-normalizer)"}
BIG = 2500          # bytes: the development pages were the articles at least this size
SEED = 20261202
KINDS = ("not_on_sefaria", "not_a_citation", "unsure")
COLUMNS = ["page", "footnote", "citation", "answer", "note", "key"]


def _key(page, citation):
    return hashlib.sha1(f"{page}\n{citation}".encode()).hexdigest()[:12]


def _title_key(t):
    return urllib.parse.unquote(t).replace(" ", "_")


# ---------------------------------------------------------------- fetch

def _wiki(params, post=False):
    params = dict(params, format="json", formatversion="2")
    body = urllib.parse.urlencode(params).encode() if post else None
    url = API if post else API + "?" + urllib.parse.urlencode(params)
    for i in range(4):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(url, data=body, headers=UA), timeout=60))
            time.sleep(3.0)
            return d
        except Exception as e:
            print(f"  retry after {e}", flush=True)
            time.sleep(60 * (i + 1))
    raise RuntimeError("Halachipedia unreachable: stopped; rerun later, fetched pages are kept")


def seed_from_cache():
    """Start from the 250 development pages cached earlier (pipeline/hp_cache in the main clone);
    fetch replaces them with current text when Halachipedia answers."""
    os.makedirs(OUT, exist_ok=True)
    pages = json.load(open(PAGES, encoding="utf-8")) if os.path.exists(PAGES) else {}
    for d in (os.path.join(HERE, "hp_cache"), os.path.expanduser("~/work/sefaria-citation-normalizer/pipeline/hp_cache")):
        if os.path.isdir(d):
            for fn in sorted(os.listdir(d)):
                key = fn[3:-5]
                if key not in pages:
                    text = json.load(open(os.path.join(d, fn), encoding="utf-8"))
                    pages[key] = {"title": key.replace("_", " "), "revid": None, "timestamp": None,
                                  "size": max(len(text.encode()), BIG), "text": text}
            break
    json.dump(pages, open(PAGES, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{len(pages)} pages in {PAGES}")


def fetch():
    os.makedirs(OUT, exist_ok=True)
    titles, cont = [], {}
    while True:
        d = _wiki(dict(action="query", list="allpages", aplimit=500, apfilterredir="nonredirects", **cont))
        titles += [p["title"] for p in d["query"]["allpages"]]
        if "continue" not in d:
            break
        cont = {"apcontinue": d["continue"]["apcontinue"]}
    pages = json.load(open(PAGES, encoding="utf-8")) if os.path.exists(PAGES) else {}
    todo = [t for t in titles if not (pages.get(_title_key(t)) or {}).get("revid")]
    print(f"{len(titles)} articles, {len(todo)} to fetch", flush=True)
    for i in range(0, len(todo), 20):
        d = _wiki(dict(action="query", prop="revisions", rvprop="ids|timestamp|content", rvslots="main",
                       titles="|".join(todo[i:i + 20])))
        for p in d["query"]["pages"]:
            rev = (p.get("revisions") or [{}])[0]
            text = rev.get("slots", {}).get("main", {}).get("content", "")
            pages[_title_key(p["title"])] = {"title": p["title"], "revid": rev.get("revid"),
                                             "timestamp": rev.get("timestamp"), "size": len(text.encode()),
                                             "text": text}
        json.dump(pages, open(PAGES, "w", encoding="utf-8"), ensure_ascii=False)
    big = sum(1 for p in pages.values() if p["size"] >= BIG)
    print(f"{len(pages)} articles ({big} of {BIG}+ bytes, {len(pages) - big} smaller) -> {PAGES}")


# ---------------------------------------------------------------- refs (dump venv)

def refs():
    """The references Sefaria's linker plugin recorded per page, from the current views only
    (old revisions and diffs are other texts)."""
    import bson
    by, n = collections.defaultdict(set), 0
    with open(WEBPAGES, "rb") as f:
        for d in bson.decode_file_iter(f):
            u = d.get("url", "")
            if "halachipedia" not in u:
                continue
            p = urllib.parse.urlparse(u)
            q = urllib.parse.parse_qs(p.query)
            if {"oldid", "diff", "direction", "curid", "action"} & set(q):
                continue
            t = (q.get("title") or [p.path.rsplit("/", 1)[-1]])[0]
            by[_title_key(t)].update(d.get("refs") or [])
            n += 1
    json.dump({k: sorted(v) for k, v in by.items()}, open(REFS, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"{n} current-view records, {len(by)} page titles -> {REFS}")


# ---------------------------------------------------------------- spans

NUM = r"\d+[ab]?(?:\s?:\s?\d+[ab]?){0,3}"
CONNECT = {"on", "to", "of", "in", "ha", "al", "v.", "vol.", "siman", "seif", "se'if", "chapter", "ch.",
           "hilchot", "hilchos", "laws", "#", "§", "no.", "mitzva", "mitzvah", "aseh", "lav", "klal",
           "and", "the", "de", "d'"}
STOP_LEAD = {"see", "also", "the", "according", "to", "and", "cf.", "in", "as", "quoted", "cited",
             "citing", "by", "from", "of", "on"}


def _plain(note):
    s = re.sub(r"<ref[^>]*/>", " ", note)
    s = re.sub(r"\{\{[^{}]*\}\}", " ", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\]", " ", s)
    s = re.sub(r"<[^>]+>|'''?", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def find_spans(note):
    """Citation-like spans: up to six name words before a reference number."""
    s = _plain(note)
    out = []
    for m in re.finditer(r"(?<![\w:])(" + NUM + r")(?![\w:])", s):
        words = s[:m.start()].rstrip().split(" ")
        head = []
        for w in reversed(words[-7:]):
            bare = w.strip("(")
            if (not bare or re.search(r"\d", bare) or bare[-1:] in ",;)" or not re.search(r"\w", bare)
                    or (bare.endswith(".") and len(bare) >= 4 and "." not in bare[:-1])):
                break
            if bare[0].islower() and bare.lower() not in CONNECT and not re.match(r"[a-z]\.", bare):
                break
            head.insert(0, w)
            if len(head) == 6:
                break
        while head and head[0].strip("(").lower() in STOP_LEAD:
            head.pop(0)
        if not head or not any(h.strip("(")[:1].isupper() for h in head):
            continue
        span = (" ".join(head) + " " + m.group(1)).strip()
        if span.count("(") > span.count(")"):
            span = span.replace("(", "", 1).strip() if span.startswith("(") else span + ")"
        out.append(span)
    return out


def _page_refs():
    """The live answers where we hold the page, else the webpages records (hp_live.PageRefs)."""
    from hp_live import PageRefs
    return PageRefs(REFS)


def load_pages():
    """pages.json, one entry per page: a page seeded from the cache under its file name
    ("Cutting_One_s_Nails") and fetched under its title ("Cutting_One's_Nails") is kept once,
    the fetched one."""
    pages = json.load(open(PAGES, encoding="utf-8"))
    best = {}
    for key, p in pages.items():
        n = re.sub(r"[^a-z0-9]", "", key.lower())
        if n not in best or (p.get("revid") and not pages[best[n]].get("revid")):
            best[n] = key
    return {k: pages[k] for k in best.values()}


def spans():
    pages = load_pages()
    out = []
    for key, p in pages.items():
        for note in re.findall(r"<ref[^>/]*>(.*?)</ref>", p["text"], re.S):
            plain = _plain(note)
            for sp in find_spans(note):
                out.append({"page": key, "citation": sp, "held_out": p["size"] < BIG, "footnote": plain[:600]})
    json.dump(out, open(SPANS, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    ho = [s for s in out if s["held_out"]]
    print(f"{len(out)} spans ({len({s['citation'] for s in out})} distinct) in {len(pages)} pages; "
          f"held-out pages: {len(ho)} spans, {len({s['page'] for s in ho})} pages -> {SPANS}")


# ---------------------------------------------------------------- agree

def agree():
    sys.path[:0] = [ROOT, HERE]
    os.environ.setdefault("CITENORM_API_MEMO", os.path.join(OUT, "api_memo.json"))
    from citenorm.resolve import resolve, save_api_memo
    from benchmark import classify
    sp = json.load(open(SPANS, encoding="utf-8"))
    page_refs = _page_refs()
    seen, urls = set(), {}
    done = {}
    if os.path.exists(AGREE):
        for line in open(AGREE, encoding="utf-8"):
            d = json.loads(line)
            done[d["citation"]] = d["ours"]
    tally = collections.Counter()
    with open(AGREE, "a", encoding="utf-8") as out:
        for i, s in enumerate(sp, 1):
            c = s["citation"]
            if c not in urls:
                if c in done:
                    urls[c] = done[c]
                else:
                    try:
                        urls[c] = resolve(c, polite=0.3)
                    except Exception as e:
                        print(f"  unavailable: {c!r} ({e})", flush=True)
                        continue
            k = (s["page"], c)
            if k in seen:
                continue
            seen.add(k)
            url, prs = urls[c], page_refs.get(s["page"])
            if prs is None:
                kind = "page not in records"
            elif not url:
                kind = "unlinked"
            else:
                kinds = {classify(url, r) for r in prs}
                kind = ("agree" if "correct" in kinds else "near" if kinds & {"coarser", "finer"}
                        else "not on page")
            tally[kind] += 1
            if c not in done:
                out.write(json.dumps({"page": s["page"], "citation": c, "held_out": s["held_out"], "ours": url,
                                      "match": kind}, ensure_ascii=False) + "\n")
                done[c] = url
            if i % 200 == 0:
                save_api_memo()
                out.flush()
                print(f"  {i}/{len(sp)} {dict(tally)}", flush=True)
    save_api_memo()
    print(f"done: {dict(tally)} -> {AGREE}")


def agreement_rows():
    """(page, citation) -> row, recomputed from the logged readings and the page references."""
    sys.path[:0] = [ROOT, HERE]
    from benchmark import classify
    ours = {}
    for line in open(AGREE, encoding="utf-8"):
        d = json.loads(line)
        ours[d["citation"]] = d["ours"]
    page_refs = _page_refs()
    rows = {}
    for s in json.load(open(SPANS, encoding="utf-8")):
        c = s["citation"]
        if c not in ours or (s["page"], c) in rows:
            continue
        url, prs = ours[c], page_refs.get(s["page"])
        kinds = {classify(url, r) for r in prs} if (url and prs) else set()
        rows[(s["page"], c)] = {"page": s["page"], "citation": c, "held_out": s["held_out"], "ours": url,
                                "agree": "correct" in kinds, "refs_source": page_refs.source(s["page"])}
    return rows


# ---------------------------------------------------------------- hand sample

def sheet(n=300):
    sp = [s for s in json.load(open(SPANS, encoding="utf-8")) if s["held_out"]]
    uniq = {}
    for s in sp:
        uniq.setdefault((s["page"], s["citation"]), s)
    pick = sorted(uniq)
    random.Random(SEED).shuffle(pick)
    pick = pick[:n]
    cur = _read_labels()
    with open(SHEET, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for page, c in pick:
            k = _key(page, c)
            d = cur.get(k) or {}
            w.writerow({"page": "https://halachipedia.com/index.php?title=" + urllib.parse.quote(page),
                        "footnote": uniq[(page, c)]["footnote"], "citation": c,
                        "answer": d.get("answer") or "", "note": d.get("note") or "", "key": k})
    print(f"{len(pick)} rows (of {len(uniq)} held-out citations) -> {SHEET}")


def _read_labels():
    cur = {}
    if os.path.exists(LABELS):
        for line in open(LABELS, encoding="utf-8"):
            if line.strip():
                d = json.loads(line)
                cur[d["key"]] = d
    return cur


class SefariaDidntAnswer(RuntimeError):
    """No answer from Sefaria (network, timeout, a 5xx): not "isn't a reference" (audit 2026-12-20, N6)."""


def _canonical(answer):
    """A Sefaria reference typed or pasted by the labeler -> Sefaria's form, or None when Sefaria
    says it isn't one (a 4xx: /api/v3/texts answers a non-reference with 404 and an error, checked
    2026-12-20). Raises SefariaDidntAnswer when Sefaria doesn't answer."""
    a = answer.strip()
    if "sefaria.org/" in a:
        a = urllib.parse.unquote(a.split("sefaria.org/", 1)[1]).split("?")[0]
        a = re.sub(r"\.(?=\d)", " ", a, count=1).replace("_", " ").replace(".", ":")
    url = "https://www.sefaria.org/api/v3/texts/" + urllib.parse.quote(a)
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
    except urllib.error.HTTPError as e:
        if 400 <= e.code < 500:
            return None
        raise SefariaDidntAnswer(f"HTTP {e.code} for {a!r}") from e
    except Exception as e:
        raise SefariaDidntAnswer(f"{e} for {a!r}") from e
    return d.get("ref") if not d.get("error") else None


def do_import(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        sheet_rows = list(csv.DictReader(f))
    cur, todo, errors = _read_labels(), [], []
    for n, r in enumerate(sheet_rows, 2):
        a, note = (r.get("answer") or "").strip(), (r.get("note") or "").strip()
        if not a:
            if note:
                errors.append(f"line {n}: a note but no answer")
            continue
        kind = a.lower().replace(" ", "_").replace("'", "")
        if kind in KINDS:
            ref = None
        else:
            try:
                ref = _canonical(a)
            except SefariaDidntAnswer as e:
                print(f"Sefaria didn't answer ({e}); nothing imported: rerun later")
                return 2
            if not ref:
                errors.append(f"line {n}: {a!r} isn't a Sefaria reference (or one of {', '.join(KINDS)})")
                continue
            kind = "ref"
        page = urllib.parse.unquote(r["page"].split("title=", 1)[-1])
        old = cur.get(r["key"]) or {}
        if (old.get("answer"), old.get("note")) != (a, note or None):
            todo.append({"key": r["key"], "page": page, "citation": r["citation"], "answer": a, "kind": kind,
                         "ref": ref, "note": note or None, "at": time.strftime("%Y-%m-%d")})
    if errors:
        print("nothing imported:\n  " + "\n  ".join(errors))
        return 1
    with open(LABELS, "a", encoding="utf-8") as f:
        for d in todo:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"{len(todo)} label(s) appended to {os.path.relpath(LABELS, ROOT)}")
    return 0


# ---------------------------------------------------------------- score

def score():
    """Counts only: the hand sample is held out."""
    sys.path[:0] = [ROOT, HERE]
    from benchmark import classify
    labels = [d for d in _read_labels().values()]
    page_refs = _page_refs()
    agr = agreement_rows() if os.path.exists(AGREE) else {}
    from citenorm.resolve import resolve
    t_ours, t_linker, t_agree = collections.Counter(), collections.Counter(), collections.Counter()
    for d in labels:
        url = resolve(d["citation"], polite=0.3)
        prs = page_refs.get(d["page"].replace(" ", "_"), [])
        if d["kind"] != "ref":
            t_ours["linked a non-reference" if url and d["kind"] != "unsure" else d["kind"]] += 1
            continue
        t_ours[classify(url, d["ref"])] += 1
        t_linker["on the page" if any(classify(r, d["ref"]) in ("correct", "finer") for r in prs) else "not on the page"] += 1
        a = agr.get((d["page"].replace(" ", "_"), d["citation"]))
        if a and a["agree"]:
            t_agree[classify(a["ours"], d["ref"])] += 1
    print(f"hand labels: {len(labels)} ({dict(collections.Counter(d['kind'] for d in labels))})")
    print(f"citenorm on the labeled references: {dict(t_ours)}")
    print(f"linker, page level (the reference among the page's): {dict(t_linker)}")
    print(f"agreement set, checked against hand labels: {dict(t_agree)}")
    if agr:
        n = collections.Counter((r["held_out"], r["agree"]) for r in agr.values())
        print(f"agreement set: {n[(False, True)] + n[(True, True)]} of {len(agr)} citations "
              f"({n[(True, True)]} on held-out pages)")


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    if cmd == "fetch":
        fetch()
    elif cmd == "seed":
        seed_from_cache()
    elif cmd == "refs":
        refs()
    elif cmd == "spans":
        spans()
    elif cmd == "agree":
        agree()
    elif cmd == "sheet":
        sheet(int(a[1]) if len(a) > 1 else 300)
    elif cmd == "import" and len(a) > 1:
        sys.exit(do_import(a[1]))
    elif cmd == "score":
        score()
    else:
        print(__doc__)

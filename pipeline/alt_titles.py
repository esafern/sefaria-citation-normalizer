#!/usr/bin/env python3
"""Alternate titles to propose to Sefaria, from citations citenorm links and the linker doesn't
(option 3, the owner's order of 2026-12-24; direction note C: a spelling rule is better as a title
in Sefaria's data, where every client gets it).

Offline: reads find-refs answers already fetched and scored (pipeline/linker_eval/<run>/), and
Sefaria's title list as the canary last saved it (pipeline/canary/<newest>/titles.json).

1. The pool: development citations (dev_alone.json) in a form Sefaria doesn't read as written
   (mangled), where citenorm's answer has the writer's work (correct or coarser) and the linker
   left the citation unlinked or linked it WRONG.
2. Each citation's written name: the text before its first number or "§", without trailing
   locator words (chapter, siman, daf, ...) and punctuation. A name already in Sefaria's title list
   (case and apostrophes ignored) is not a title problem: the linker failed on the locator, the
   layout ("X on Y", "Sifre to Deuteronomy") or a convention ("Rema" for the Shulchan Arukh); those
   are counted, not proposed.
3. The proposal: the name as an alternate title of the work of citenorm's answer (the reference's
   title, before its first section). Then every development citation with that name, clean or
   mangled, whoever linked it, is read against its writer's link: the writer's work must be the
   proposed one (the work of Sefaria's normalized reference for the writer's link). Proposed when the name maps to one work, holds 2+ citations, and the writers
   agree on 95%+ of them; one citation alone is listed apart; the rest are refused, with the
   writers' works.
4. Held out (holdout.json): counts only, never per name, never used to choose: of the held-out
   citations with a proposed name, how many writers linked the proposed work; and of the held-out
   mangled citations the linker missed, how many a proposed name covers.

A title in Sefaria's data doesn't make the linker link: the locator must parse too. Whether it
then links is for a live find-refs run after Sefaria adds the title (not measured here).

  python3 pipeline/alt_titles.py [RUN]     # RUN: folder under pipeline/linker_eval, default 2026-12-22

Writes pipeline/alt_titles/<RUN>.csv (gitignored; development rows only) and a summary to stdout.
"""
import collections
import csv
import glob
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.join(HERE, "linker_eval")
OUT = os.path.join(HERE, "alt_titles")
GOOD = ("correct", "coarser")
MISSED = ("unresolved", "WRONG")
MIN_N, MIN_AGREE = 2, 0.95

LOCATOR_WORDS = {
    "chapter", "chap", "ch", "chapters", "perek", "perakim", "siman", "simanim", "daf", "dafim",
    "page", "pages", "p", "pp", "folio", "fol", "paragraph", "para", "par", "section", "sec",
    "se'if", "seif", "sif", "s", "no", "number", "num", "verse", "verses", "v", "vv", "letter",
    "ot", "os", "halacha", "halakha", "halakhah", "halachah", "mishna", "mishnah", "law",
    "laws", "part", "vol", "volume", "book", "teshuva", "teshuvah", "responsum", "question",
    "q", "at", "in", "to", "on", "of", "the", "and", "end", "beginning", "amud", "column", "col",
    "line", "note", "footnote", "fn", "n", "#", "mitzva", "mitzvah", "mitzvot", "mitzvos",
}
# Words before a tractate that say "the Talmud", not part of any title: the name proposed is the
# rest ("Gemoro Brochos" -> "Brochos"). "b" glued to a capital is the academic Bavli mark
# ("bBrachot"); m, t, y would change the work, so they stay.
PREFIX = re.compile(r"^(?:(?:the|gemoro|gemora|gemara|gemarah|masechta|masechet|maseches|masechtas|"
                    r"masekhet|mesechta|mesechtas|mesechet|tractate|babylonian|bavli|talmud|"
                    r"sefaria|william|davidson)\b[\s:,.]*)+", re.I)
BAVLI_MARK = re.compile(r"^b(?=[A-Z])")  # case matters: not the B of "Bava"
# A gloss read as the Shulchan Arukh by Sefaria's convention: not a title of it.
CONVENTION = re.compile(r"^(?:rema|rama|remo|ramo|mapah|hagahot maimoniyot)\b", re.I)
# A work whose title holds a book or part number: a name without one would pick it silently
# ("Chronicles 1:9:1-3" -> I Chronicles).
NUMBERED = re.compile(r"^(?:I|II|III)\s|\bPart\s+\w+$|\b(?:I|II|III|IV|V)$")
MARKS = {"i", "ii", "iii", "iv", "v", "a", "b", "g", "alef", "aleph", "bet", "beis", "beit",
         "vet", "gimel", "1", "2", "3", "first", "second", "third", "rishon", "sheni", "kamma",
         "metzia", "basra", "batra", "kama", "metziah", "bava"}


def key(name):
    """A name as Sefaria's title matching would compare it: case, apostrophes, spaces, commas,
    periods, colons and parentheses ignored."""
    s = name.casefold().replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")
    s = re.sub(r"[,.:()\[\]]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def unprefixed(name):
    rest = BAVLI_MARK.sub("", PREFIX.sub("", name)).strip(" ,.:")
    return rest if re.search(r"[^\W\d_]", rest) else name


def drops_number(name, work):
    """The work's title has a book or part number the name doesn't carry."""
    if not NUMBERED.search(work):
        return False
    return not (set(re.findall(r"[\w']+", name.casefold())) & MARKS)


def name_of(raw):
    """The written name: the text before the first number or '§', without trailing locator words
    and punctuation. None if no letters remain."""
    m = re.search(r"[0-9\u00a7]", raw)
    s = raw[:m.start()] if m else raw
    while True:
        t = s.rstrip(" ,.;:(#-[\u2013\u2014")
        words = t.split()
        if words and words[-1].casefold().strip(".") in LOCATOR_WORDS and len(words) > 1:
            t = " ".join(words[:-1])
        if t == s:
            break
        s = t
    s = s.strip()
    return s if re.search(r"[^\W\d_]", s) else None


def book_of(ref):
    """The work of a Sefaria reference given as a URL or a URL-form ref ('Sukkah.29a.10'):
    the part before the first section, with underscores as spaces."""
    if not ref:
        return None
    if "://" in ref:
        ref = urllib.parse.urlsplit(ref).path.lstrip("/")
    ref = urllib.parse.unquote(ref).split("?")[0]
    return ref.split(".")[0].replace("_", " ").strip() or None


def writers_work(row):
    """The work of the writer's link, from Sefaria's normalized reference (sefaria_ref, canonical
    titles), not the link's URL, which may use any title Sefaria accepts ('Orach Chayyim')."""
    ref = row.get("sefaria_ref") or ""
    m = re.match(r"^(.*?)\s+\d[\w:.\-\u2013]*$", ref)
    return (m.group(1) if m else ref).strip() or book_of(row.get("tref"))


# First match wins: a guess at why the linker missed a citation whose name it knows, not a tested
# cause. Checked by norm-operator (#123, 2026-12-27): with the suspected cause out and each sent
# alone, 133 of 203 link, and some labels are wrong ('Tanchuma Beshalach 1.4' lacks a comma, not
# a colon; 'Mishna Berurah 444/8' is caught by 'Mishna'). The unclosed parentheses were cut by
# web_pairs.clean_anchor until 2026-12-27, not by the writers; with the ')' restored, 19 of the 20
# still don't link, and 11 link with the brackets taken out (#125).
WHY = (
    ("a locator word or sign (chapter, siman, paragraph, s.k., \u00a7, \u00b6)",
     re.compile(r"(?i)\b(?:chapter|chap|ch|siman|perek|paragraph|para|daf|s\.?\s?k|se'?if|letter|"
                r"verse|mitzvah?|halach?k?hah?|mishnah?|ot|os)\b|[\u00a7\u00b6]")),
    ("an unclosed parenthesis", None),
    ("a prefix (Talmud, Bavli, Gemara, Sefaria:)", None),
    ("text after the locator (s.v., a site or translation name)",
     re.compile(r"\d[a-b]?[\s,.:;\-\u2013]+(?:[^\W\d_]{2,}|[\u2013\-]\s*\w)")),
    ("numbers joined by ; / , or a dot, or three levels",
     re.compile(r"\d\s*[;/,]\s*\d|\d\.\d|\d+:\d+:\d+")),
)


def why_known(raw):
    n = name_of(raw) or ""
    for label, rx in WHY:
        if label.startswith("an unclosed"):
            if raw.count("(") > raw.count(")"):
                return label
        elif label.startswith("a prefix"):
            if unprefixed(n) != n:
                return label
        elif rx.search(raw):
            return label
    return "other (a convention, the structure, the linker's own reading)"


def titles_file():
    found = sorted(glob.glob(os.path.join(HERE, "canary", "*", "titles.json")))
    if not found:
        sys.exit("no pipeline/canary/*/titles.json: run canary.py once (it saves Sefaria's title list)")
    return found[-1]


def linker_parts(row):
    dbg = row.get("linker_debug") or []
    return " | ".join(dbg[0].get("orig_part_strs") or []) if dbg else ""


def build(dev, titles):
    known = {key(t) for t in titles}
    pool, known_name, convention, no_name = [], [], [], 0
    for r in dev:
        if r["clean"] or r.get("outcome") not in GOOD or r.get("linker_outcome") not in MISSED:
            continue
        n = name_of(r["raw"])
        n = unprefixed(n) if n else n
        if not n:
            no_name += 1
        elif CONVENTION.search(n):
            convention.append(r)
        elif key(n) in known:
            known_name.append(r)
        else:
            pool.append((key(n), n, book_of(r["ours"]), r))
    by_name = collections.defaultdict(list)
    for k, n, target, r in pool:
        by_name[k].append((n, target, r))
    every = collections.defaultdict(list)
    for r in dev:
        n = name_of(r["raw"])
        n = unprefixed(n) if n else n
        if n and key(n) in by_name:
            every[key(n)].append(r)
    rows = []
    for k, items in by_name.items():
        targets = collections.Counter(t for _, t, _ in items)
        target = targets.most_common(1)[0][0]
        writers = collections.Counter(writers_work(r) for r in every[k])
        n_all = len({r["raw"] for r in every[k]})
        agree = sum(1 for r in every[k] if writers_work(r) == target)
        rate = agree / len(every[k])
        name = collections.Counter(n for n, _, _ in items).most_common(1)[0][0]
        if len(targets) > 1:
            verdict = "refused: citenorm's answers name several works"
        elif drops_number(name, target):
            verdict = "refused: the work's book or part number isn't in the name"
        elif rate < MIN_AGREE:
            verdict = "refused: writers disagree"
        elif n_all < MIN_N:
            verdict = "one citation"
        else:
            verdict = "proposed"
        rows.append({
            "name": name, "work": target, "verdict": verdict,
            "layout": "X on Y" if re.search(r"\s(?:to|on|in)\s", name, re.I) else "",
            "missed_by_linker": len(items), "citations_with_name": n_all,
            "writers_agree": f"{agree}/{len(every[k])}",
            "writers_works": "; ".join(f"{w} {c}" for w, c in writers.most_common()),
            "linker_parts": linker_parts(items[0][2]), "example": items[0][2]["raw"],
        })
    order = {"proposed": 0, "one citation": 1}
    rows.sort(key=lambda x: (order.get(x["verdict"], 2), -x["missed_by_linker"], x["name"]))
    return rows, pool, known_name, convention, no_name


def held_out(path, proposed):
    if not os.path.exists(path):
        return None
    ho = json.load(open(path, encoding="utf-8"))
    hits = agree = missed = covered = covered_agree = 0
    for r in ho:
        n = name_of(r["raw"])
        n = unprefixed(n) if n else n
        work = proposed.get(key(n)) if n else None
        if work:
            hits += 1
            agree += writers_work(r) == work
        if not r["clean"] and r.get("linker_outcome") in MISSED:
            missed += 1
            if work:
                covered += 1
                covered_agree += writers_work(r) == work
    return len(ho), hits, agree, missed, covered, covered_agree


def main(argv):
    run = argv[1] if len(argv) > 1 else "2026-12-22"
    dev = json.load(open(os.path.join(EVAL, run, "dev_alone.json"), encoding="utf-8"))
    tfile = titles_file()
    titles = json.load(open(tfile, encoding="utf-8"))["books"]
    rows, pool, known_name, convention, no_name = build(dev, titles)
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, run.replace("/", "_") + ".csv")
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["name"])
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, out)

    total = len(pool) + len(known_name) + len(convention) + no_name
    print(f"title list: {os.path.relpath(tfile, HERE)} ({len(titles):,} titles)")
    print(f"pool (development, mangled, citenorm has the writer's work, the linker missed): {total}")
    print(f"  name already a Sefaria title: {len(known_name)}")
    for label, c in collections.Counter(why_known(r["raw"]) for r in known_name).most_common():
        print(f"    {label}: {c}")
    print(f"  a gloss read as the Shulchan Arukh by convention (Rema): {len(convention)}")
    print(f"  no name before the first number: {no_name}")
    print(f"  name not a Sefaria title: {len(pool)} citations, {len(rows)} names")
    by_verdict = collections.defaultdict(lambda: [0, 0])
    for r in rows:
        by_verdict[r["verdict"]][0] += 1
        by_verdict[r["verdict"]][1] += r["missed_by_linker"]
    for v, (names, cites) in sorted(by_verdict.items()):
        print(f"    {v}: {names} names, {cites} missed citations")
    layout = [r for r in rows if r["verdict"] == "proposed" and r["layout"]]
    print(f"    of the proposed, 'X on Y' layouts: {len(layout)} names, "
          f"{sum(r['missed_by_linker'] for r in layout)} missed citations")
    proposed = {key(r["name"]): r["work"] for r in rows if r["verdict"] == "proposed"}
    ho = held_out(os.path.join(EVAL, run, "holdout.json"), proposed)
    if ho:
        n, hits, agree, missed, covered, covered_agree = ho
        print(f"held out ({n} citations): {hits} carry a proposed name, the writer linked that work "
              f"in {agree}; the linker missed {missed} mangled, a proposed name covers {covered} "
              f"(writer agrees {covered_agree})")
    print(f"written: {os.path.relpath(out, os.path.dirname(HERE))}")


if __name__ == "__main__":
    main(sys.argv)

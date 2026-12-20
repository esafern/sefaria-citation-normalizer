#!/usr/bin/env python3
"""Build the absent-works mislink trap: data/absent_works_trap.json.

Sefaria doesn't have these works (data/sefaria_most_wanted.json), so a citation of one
must stay unlinked: any link is a mislink by construction (usually a dropped word,
`Chazon Ish OC 49:1` -> Shulchan Arukh). No hand labels needed.

Citations are real Halachipedia strings (pipeline/hp_failures*.json) whose head is the
work's name and whose rest is only a locator (section, volume, page, siman, note), so the
string cites that one work and nothing else. Up to PER_WORK per work, spread evenly over
the sorted candidates, plus the bare name. Offline and deterministic; the networked
check is test_absent_trap.py.
"""
import glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
# The resolver's own spelling comparison: real transliteration variants only
# (Igros/Igrot, Chelkas/Chelkat), not look-alikes (Pischei Teshuva is a different work,
# and one Sefaria has).
from citenorm.resolve import _word_key, _words_match, _load_titles

PER_WORK = 6
OUT = os.path.join(ROOT, "data", "absent_works_trap.json")

# A trailing fragment the most-wanted extraction left on a few names ("Taharat Habayit v",
# "Matnat Yado fn"); "Maharam Chalavah Pesachim" is cited as "Maharam Chalavah".
_NAME_TAIL = re.compile(r"\s+(?:v|fn|Pesachim)$")

# Words a locator may contain. Anything else after the work name (another work, "quoting",
# a topic) means the string may cite something Sefaria does have, so it is left out.
_LOCATOR_WORDS = {
    "oc", "yd", "eh", "cm", "oh", "o", "c", "y", "d", "e", "h", "ch", "orach", "chaim", "chayim",
    "yoreh", "deah", "even", "haezer", "choshen", "mishpat",
    "v", "vol", "volume", "p", "pg", "pp", "page", "pages", "fn", "n", "note", "notes", "siman",
    "simanim", "chelek", "part", "seif", "se'if", "no", "number", "teshuva", "teshuvah",
    "chapter", "chap", "ad", "loc", "s", "sk", "sv", "a", "b", "and", "vol.",
}


def _clean_work(name):
    return _NAME_TAIL.sub("", name).strip()


def _locator_only(rest):
    """True if what follows the work name is just a locator."""
    toks = re.findall(r"[A-Za-z']+", rest)
    return all(t.lower().replace("'", "") in _LOCATOR_WORDS or t.lower() in _LOCATOR_WORDS
               for t in toks) and (not toks or re.search(r"\d", rest))


def _same(a, b):
    # same first letter as well: _words_match ignores a leading vowel, so it
    # takes "Orach" for "Rokeach"
    return bool(a) and bool(b) and a[0] == b[0] and _words_match(a, b)


def _head(s, n):
    sw = s.replace("\u2019", "'").split()
    return [_word_key(w) for w in sw[:n]] if len(sw) >= n else None


def _cites_only(s, work):
    ww = [_word_key(w) for w in work.split()]
    head = _head(s, len(ww))
    if not head or not all(_same(h, w) for h, w in zip(head, ww)):
        return False
    return _locator_only(" ".join(s.split()[len(ww):]))


def _title_heads():
    """Sefaria's titles as word-key lists by first letter, for 'is this head also a
    title Sefaria has?'"""
    idx = {}
    for t in _load_titles():
        ws = [_word_key(w) for w in t.split()] if "<" not in t else []
        if ws and ws[0]:
            idx.setdefault(ws[0][0], []).append(ws)
    return idx


def _sefaria_has(head, titles):
    """A title Sefaria has starts with a spelling of `head`: such a citation may be
    linkable, so it can't be a trap."""
    return next((" ".join(t) for t in titles.get(head[0][:1], []) if len(t) >= len(head)
                 and all(_same(h, w) for h, w in zip(head, t))), None)


# Citations whose spelling is also another work's, which _sefaria_has can't see because
# the resolver's matcher keeps them apart. A link from one of these may be right.
_AMBIGUOUS = {
    "Pischei Teshuvos": "Ashkenazi spelling of Pitchei Teshuva, which Sefaria has",
}


# Works left out of the trap whole. Still absent from Sefaria, but the live presence check
# (pipeline/presence.py) now matches a different work Sefaria has, so test_absent_trap.py
# would only ever skip them.
_LEFT_OUT_WORKS = {
    "Rokeach": "Sefaria has 'Rokeach on Song of Songs', which the presence check matches "
               "(the owner, 2026-12-19: remove)",
}

# Works the live presence check matches to a title Sefaria has, reviewed by a person as a
# *different* work: test_absent_trap.py checks their citations anyway. Any other match fails the
# trap until it is reviewed: listed here (then rebuild), or the work left out above, or the
# most-wanted list rebuilt (audit 2026-12-20, N4: a skip used to pass quietly).
# Form: {work: {"match": Sefaria's title, "note": who decided, when, why}}
_REVIEWED_MATCHES = {}


def main():
    mw = json.load(open(os.path.join(ROOT, "data", "sefaria_most_wanted.json"), encoding="utf-8"))
    pool = set()
    for fn in sorted(glob.glob(os.path.join(HERE, "hp_failures*.json"))):
        pool |= {s.strip() for s in json.load(open(fn, encoding="utf-8")) if isinstance(s, str)}
    pool = sorted(pool)
    titles = _title_heads()
    works, dropped = [], []
    for w in mw["absent_ranked"]:
        name = _clean_work(w["work"])
        if name in _LEFT_OUT_WORKS:
            print(f"  left out the work {name!r}: {_LEFT_OUT_WORKS[name]}")
            continue
        n = len(name.split())
        hits = []
        for s in pool:
            if _cites_only(s, name):
                t = (next((why for a, why in _AMBIGUOUS.items() if s.startswith(a)), None)
                     or _sefaria_has(_head(s, n), titles))
                (dropped.append((s, t)) if t else hits.append(s))
        if len(hits) > PER_WORK:
            step = len(hits) / PER_WORK
            hits = [hits[int(i * step)] for i in range(PER_WORK)]
        works.append({"work": name, "tier": w["tier"], "halachipedia_citations": w["citations"],
                      "citations": [name] + [h for h in hits if h != name]})
    out = {
        "note": "Citations of works Sefaria does not have (data/sefaria_most_wanted.json). "
                "Each must stay unlinked; test_absent_trap.py checks it live, and first "
                "re-checks that the work is still absent. Built by pipeline/build_absent_trap.py.",
        "source": "Citation strings from Halachipedia (short source references only; "
                  "see data/README.md).",
        "reviewed_matches": _REVIEWED_MATCHES,
        "works": works,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    n = sum(len(w["citations"]) for w in works)
    thin = [w["work"] for w in works if len(w["citations"]) == 1]
    print(f"{len(works)} works, {n} citations -> {os.path.relpath(OUT, ROOT)}")
    if thin:
        print(f"{len(thin)} with the bare name only: {', '.join(thin)}")
    for s, t in sorted(set(dropped)):
        print(f"  left out {s!r}: {t}")


if __name__ == "__main__":
    main()

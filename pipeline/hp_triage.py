#!/usr/bin/env python3
"""Build the Halachipedia triage queue: pipeline/hp_triage.json (offline).

Halachipedia is the dialect this project targets, but it has almost no links to
Sefaria, so it can't be labeled the free way the web pairs were. The route is a human
naming, once per work, what Sefaria calls it (or that Sefaria doesn't have it), most
cited works first. This script makes that queue; pipeline/hp_review_server.py serves it.

  - Works and citation counts: work_frequency.json (38,195 citations, 640 pages).
  - Names cleaned by head_of() (a stricter version of build_mostwanted.work_name: it also
    drops "O.C"/"Y.D" with dots, leading list markers and quote styles).
  - Spelling twins merged with the resolver's own matcher (Chazon Ovadia = Chazon
    Ovadyah), never a looser ratio (which took Pischei Teshuva for Piskei Teshuvot).
  - Each work gets the Halachipedia strings Sefaria's linker left unresolved
    (hp_failures*.json), and candidate Sefaria titles from the title list.
  - Pre-flags: on the most-wanted list (absent), and "linked" (Sefaria's linker linked
    some of its citations).

pipeline/hp_reresolve.py (networked) then marks the strings today's resolver links.
Run: python3 pipeline/hp_triage.py [--min-count N]   (default 3)
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from citenorm.resolve import _word_key, _words_match, _load_titles  # noqa: E402

OUT = os.path.join(HERE, "hp_triage.json")
EXAMPLES = 12
CANDIDATES = 8

_QUOTES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u05f4": '"'})
_LEAD_JUNK = re.compile(r"^(?:[\s.,;:*\-\u2013\u2014()\[\]]|\d+[.)]|\d+(?=[a-z]))*(?:[a-z]{1,2}\.\s*)?")
_LEAD_WORDS = re.compile(r"^(?:see|cf\.?|also|and|in|quoting|citing|brought in)\s+", re.I)
_RESPONSA = re.compile(r"^(?:Shu\"?t|Sh\"?t|Shut|Responsa|Resp\.?|She'?elot u'?Teshuvot)\s+", re.I)
_SECTION = re.compile(
    r"(?:\s|,)(?:O\.?\s?C|O\"C|Y\.?\s?D|Y\"D|Yo\"D|E\.?\s?H|E\"H|C\.?\s?M|C\"M|"
    r"Orach Chaim|Orach Chayim|Orach Chayyim|Yoreh De'?ah|Even Ha-?Ezer|Choshen Mishpat|"
    r"siman|simanim|vol\.?|volume|v\.|perek|chelek|chapter|ch\.|page|pages|pg\.?|pp?\.|no\.?|"
    r"fnt|fn\.?|note|notes|s\.v\.?|se'?if|intro(?:duction)?)\b.*$", re.I)


def head_of(citation):
    """The work a Halachipedia citation names, or '' if none. 'Yalkut Yosef (vol 3 pg 604)'
    -> 'Yalkut Yosef'; 'Shulchan Aruch O.C 271:1' -> 'Shulchan Aruch'."""
    s = citation.translate(_QUOTES).strip()
    s = _LEAD_JUNK.sub("", s)
    s = _LEAD_WORDS.sub("", s)
    s = _RESPONSA.sub("", s).strip()
    num = re.match(r"\d+\s+(?=[A-Za-z])", s)              # a number in the name: "39 Melachos"
    lead, s = (num.group(0), s[num.end():]) if num else ("", s)
    s = lead + re.split(r"[(\[;]|\.\s+[A-Z]|\s\d|\d", s)[0]   # first citation, before any locator
    s = _SECTION.sub("", s)
    s = re.sub(r"(?:\s+(?:v|as|on|to|of|in|and|the))+$", "", s, flags=re.I)
    s = re.sub(r"[.,;:\"'\-\u2013\s]+$", "", s).strip()
    words = s.split()
    if not words or len(words) > 6 or len(re.findall(r"[A-Za-z]", s)) < 2:   # S"A counts
        return ""
    return s


def _keys(name):
    return [k for k in (_word_key(w) for w in name.split()) if k]


def _same(a, b):
    # first letters must agree: _words_match ignores a leading vowel (Orach = Rokeach)
    return a[:1] == b[:1] and _words_match(a, b)


def _twin_word(a, b):
    # The resolver's matcher alone is too loose to merge works by: it takes Tosfot for
    # Tosefta, Rosh for Rash, Piskei for Pitchei (it can lean on Sefaria to verify; a
    # merged queue entry can't). So the spellings must also be close.
    from difflib import SequenceMatcher
    return a == b or (_same(a, b) and SequenceMatcher(None, a, b).ratio() >= 0.8)


def _twins(ka, kb):
    return len(ka) == len(kb) and all(_twin_word(a, b) for a, b in zip(ka, kb))


class _Groups:
    """Union of spelling twins, bucketed by (first letter, word count) so the pairwise
    comparison stays small."""

    def __init__(self):
        self.reps = {}          # bucket -> [(keys, group id)]
        self.groups = []

    def add(self, name, n, linked):
        keys = _keys(name)
        if not keys:
            return None
        bucket = (keys[0][:1], len(keys))
        for k, gid in self.reps.get(bucket, []):
            if _twins(k, keys):
                g = self.groups[gid]
                break
        else:
            gid = len(self.groups)
            g = {"key": " ".join(keys), "variants": {}, "count": 0, "linked": False}
            self.groups.append(g)
        if name not in g["variants"]:
            self.reps.setdefault(bucket, []).append((keys, gid))   # twins chain through any variant
        g["variants"][name] = g["variants"].get(name, 0) + n
        g["count"] += n
        g["linked"] = g["linked"] or linked
        return gid

    def find(self, name):
        keys = _keys(name)
        if not keys:
            return None
        for k, gid in self.reps.get((keys[0][:1], len(keys)), []):
            if _twins(k, keys):
                return gid
        return None


def _title_index():
    idx = {}
    for t in _load_titles():
        if "<" in t:
            continue
        ks = _keys(re.sub(r"^(?:Sefer|Teshuvot|Responsa|Shut)\s+", "", t))
        if ks:
            idx.setdefault(ks[0][:1], []).append((ks, t))
    return idx


def _candidates(keys, idx):
    """Sefaria titles that start with a spelling of the work's name, shortest first."""
    out = [t for ks, t in idx.get(keys[0][:1], [])
           if len(ks) >= len(keys) and all(_twin_word(a, b) for a, b in zip(keys, ks))]
    return sorted(set(out), key=lambda t: (len(t), t))[:CANDIDATES]


def build(min_count=3):
    freq = json.load(open(os.path.join(HERE, "work_frequency.json"), encoding="utf-8"))["ranked"]
    absent = json.load(open(os.path.join(ROOT, "data", "sefaria_most_wanted.json"),
                            encoding="utf-8"))["absent_ranked"]
    groups = _Groups()
    for name, n, linked in freq:
        h = head_of(name)
        if h:
            groups.add(h, n, linked)
    for w in absent:
        gid = groups.find(head_of(w["work"]) or w["work"])
        if gid is not None:
            groups.groups[gid]["most_wanted"] = w["work"]

    strings = set()
    for fn in sorted(glob.glob(os.path.join(HERE, "hp_failures*.json"))):
        strings |= {s.strip() for s in json.load(open(fn, encoding="utf-8")) if isinstance(s, str)}
    unmatched = 0
    for s in sorted(strings):
        gid = groups.find(head_of(s))
        if gid is None:
            unmatched += 1
            continue
        groups.groups[gid].setdefault("strings", []).append(s)

    idx = _title_index()
    queue = []
    for g in groups.groups:
        if g["count"] < min_count:
            continue
        name = max(g["variants"], key=lambda v: (g["variants"][v], v))
        queue.append({
            "key": g["key"],
            "name": name,
            "count": g["count"],
            "variants": sorted(g["variants"].items(), key=lambda kv: -kv[1]),
            "linked": g["linked"],
            "most_wanted": g.get("most_wanted"),
            "n_strings": len(g.get("strings", [])),
            "strings": g.get("strings", []),
            "candidates": _candidates(g["key"].split(), idx),
        })
    queue.sort(key=lambda q: (-q["count"], q["key"]))
    total = sum(n for _, n, _ in freq)
    out = {
        "note": "Halachipedia works by citation count, for naming each one's Sefaria title. "
                "Built by pipeline/hp_triage.py; decisions in data/hp_review_decisions.jsonl.",
        "total_citations": total,
        "min_count": min_count,
        "unmatched_strings": unmatched,
        "works": queue,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


def main():
    mc = int(sys.argv[sys.argv.index("--min-count") + 1]) if "--min-count" in sys.argv else 3
    out = build(mc)
    q, total = out["works"], out["total_citations"]
    covered = sum(w["count"] for w in q)
    print(f"{len(q)} works with >= {mc} citations, covering {covered}/{total} citations "
          f"({100 * covered / total:.0f}%) -> {os.path.relpath(OUT, ROOT)}")
    for top in (50, 100, 200, 500):
        c = sum(w["count"] for w in q[:top])
        print(f"  top {top:3}: {100 * c / total:.0f}% of citations")
    print(f"  {sum(1 for w in q if w['most_wanted'])} on the most-wanted list; "
          f"{sum(1 for w in q if not w['candidates'])} with no candidate title; "
          f"{out['unmatched_strings']} unresolved strings matched no work")


if __name__ == "__main__":
    main()

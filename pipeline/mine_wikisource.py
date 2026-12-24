#!/usr/bin/env python3
"""Bounded, polite trawl of Hebrew Wikisource (he.wikisource.org) for citations to
works absent from Sefaria — parallel to the Halachipedia and source-sheet mines.

Seeds a set of citation-dense classic works (responsa + Acharonim), enumerates their
leaf sub-pages via the MediaWiki API, runs each page's text through Sefaria's
`find-refs`, and aggregates the citations the linker DETECTS but can't resolve,
counted by (noise-filtered) surface. Reports the resolve rate too, since the whole
question is whether classic Hebrew text yields an *absence* signal or just
surface-form misses of present works.

Polite: descriptive UA, maxlag=5, cached, low concurrency, paced.
"""
import json, os, re, time, urllib.parse, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import threading
from jsonio import MISSING, dump_atomic, load_cached   # atomic cache writes (audit 2026-12-20, finding 9)
import findrefs

WS = "https://he.wikisource.org/w/api.php"
SEF = "https://www.sefaria.org"
UA = {"User-Agent": "citenorm-research/0.1 (+https://github.com/esafern/sefaria-citation-normalizer)"}
CACHE = os.path.join(os.path.dirname(__file__), "wiki_cache")
os.makedirs(CACHE, exist_ok=True)
_lock = threading.Lock()
log = lambda *a: print(*a, flush=True)

SEEDS = ['שו"ת הרא"ש', 'שו"ת הרשב"א', 'נודע ביהודה', 'שו"ת חתם סופר',
         'ערוך השולחן', 'בן איש חי', 'מטה אפרים', 'שולחן ערוך הרב']
PER_SEED = 16

# structural / non-work noise in the unresolved surfaces
NOISE = re.compile(r"^===|סעיף|^סימן\b|פרשת|^פרק\b|^שנה\b|להורדה|הקדמה|^==|^\W*$")
GEM = re.compile(r'^[א-ת"\'\s.():\-–]{0,6}$')  # tiny gematria/punct fragments
LOC = re.compile(r'\s*(?:סימן|ס"?ק|דף|פרק|עמוד|הלכה|סעיף|כלל|ד"ה|ע"[אב]|\(.*?\)|['
                 r'א-ת]{1,3}[.:]?)\s*$')


def cached_get(url, tag):
    key = os.path.join(CACHE, tag + "_" + re.sub(r"\W+", "_", url)[-90:] + ".json")
    cached = load_cached(key)
    if cached is not MISSING:
        return cached
    d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read())
    dump_atomic(d, key)
    time.sleep(0.15)
    return d


def wapi(**p):
    p.setdefault("format", "json"); p.setdefault("maxlag", "5")
    return cached_get(WS + "?" + urllib.parse.urlencode(p), "ws")


def leaf_pages(prefix):
    out = []
    ap = wapi(action="query", list="allpages", apprefix=prefix, aplimit="60")
    for p in ap.get("query", {}).get("allpages", []):
        t = p["title"]
        if t == prefix or "הקדמה" in t or "להורדה" in t or "שער" in t:
            continue
        out.append(t)
    return out[:PER_SEED]


def page_text(title):
    d = wapi(action="query", prop="extracts", explaintext="1", titles=title)
    txt = next(iter(d["query"]["pages"].values())).get("extract", "")
    return re.sub(r"={2,}[^=]+={2,}", " ", txt)  # strip section headers


def find_refs(body):
    """The one copy (audit 2026-12-24, finding 9). A failure raises (it returned [], so a page
    Sefaria didn't answer for counted as one with no citations); mine() logs and counts it."""
    return findrefs.find_refs(body, CACHE, polls=25, poll_delay=1.3)


def work_key(surface):
    prev = None
    s = surface.strip()
    while s != prev:
        prev, s = s, LOC.sub("", s).strip()
    return s


def main():
    titles = []
    for seed in SEEDS:
        try:
            lp = leaf_pages(seed)
            titles += lp
            log(f"  {seed}: {len(lp)} leaf pages")
        except Exception as e:
            log("seed err", seed, str(e)[:40])
    titles = list(dict.fromkeys(titles))
    log(f"{len(titles)} leaf pages total")

    stats = {"detected": 0, "resolved": 0, "unresolved": 0, "pages": 0, "unanswered": 0}
    surf = Counter(); works = Counter(); example = {}
    done = [0]

    def mine(t):
        try:
            txt = page_text(t)
        except Exception:
            return
        try:
            res = find_refs(txt[:3800])
        except Exception as e:      # not "no citations": counted and said, not added to the counts
            with _lock:
                stats["unanswered"] += 1
                log(f"  find-refs didn't answer for {t!r} ({str(e)[:60]}); page left out")
            return
        with _lock:
            stats["pages"] += 1
            for r in res:
                stats["detected"] += 1
                txt2 = (r.get("text") or "").strip()
                if not (r.get("linkFailed") or not r.get("refs")):
                    stats["resolved"] += 1
                    continue
                stats["unresolved"] += 1
                if NOISE.search(txt2) or GEM.match(txt2) or len(txt2) < 4:
                    continue
                surf[txt2] += 1
                w = work_key(txt2)
                if w and len(w) >= 3 and not GEM.match(w):
                    works[w] += 1
                    example.setdefault(w, txt2)
            done[0] += 1
            if done[0] % 20 == 0:
                log(f"  find-refs {done[0]}/{len(titles)}  resolved={stats['resolved']} unresolved={stats['unresolved']}")

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(mine, titles))

    out = {"stats": stats,
           "top_works": [{"work": w, "count": c, "example": example.get(w, "")}
                         for w, c in works.most_common(60)],
           "top_surfaces": [{"surface": s, "count": c} for s, c in surf.most_common(40)]}
    path = os.path.join(os.path.dirname(__file__), "wiki_freq.json")
    dump_atomic(out, path, indent=1)
    rr = stats["resolved"] / max(stats["detected"], 1)
    log(f"\nDONE: {stats['pages']} pages | detected {stats['detected']} | "
        f"resolved {stats['resolved']} ({rr:.0%}) | unresolved {stats['unresolved']}"
        + (f" | {stats['unanswered']} pages left out: find-refs didn't answer" if stats["unanswered"] else ""))
    log("top unresolved works (pre-classification):")
    for w, c in works.most_common(25):
        log(f"  {c:4}  {w}")


if __name__ == "__main__":
    main()

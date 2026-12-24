#!/usr/bin/env python3
"""Bigger trawl: many tags (author/dialect diversity) -> find-refs -> dump the
full distinct set of English citations Sefaria DETECTS but can't resolve, plus a
noise-filtered candidate list for LLM labeling. Polite: cached, bounded workers.
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import threading
from jsonio import MISSING, dump_atomic, load_cached   # atomic cache writes (audit 2026-12-20, finding 9)
import findrefs

BASE = "https://www.sefaria.org"
CACHE = os.path.join(os.path.dirname(__file__), "mine_cache")
os.makedirs(CACHE, exist_ok=True)
TAGS = ["Halakhah","Talmud","Mishnah","Tanakh","Rashi","Rambam","Chasidut","Kabbalah",
        "Musar","Prayer","Tefillah","Shabbat","Pesach","Rosh Hashanah","Yom Kippur",
        "Sukkot","Chanukah","Purim","Shavuot","Parashat Hashavua","Women","Ethics",
        "Israel","Kashrut","Pirkei Avot","Zohar","Repentance","Charity","Prophets",
        "Marriage","Conversion","Death","Land of Israel","Jewish Thought","Midrash",
        "Halacha","Chumash","Holidays","Ten Commandments","Creation","Exodus","Moses",
        "Torah","Shema","Blessings","Sefer Torah"]
PER_TAG = 32
FR_WORKERS = 2   # gentle: at most 2 concurrent find-refs (ML) requests
_lock = threading.Lock()
log = lambda *a: print(*a, flush=True)

# noise the labeler shouldn't waste time on
NOISE = re.compile(
    r"&nbsp|&amp|Song of Ice|Wiki of Ice|Android|Apocrypha|Ancient Near|\bBCE\b|\bCE\b|"
    r"\bActs\b|\bLXX\b|Septuagint|New Testament|Matthew|\bLuke\b|\bJohn \d|Corinthians|"
    r"Romans|Revelation|Gospel|Apostles|Celsum|Britannica|\bDSM|Encyclopedia|Enc\.|"
    r"\bBDB\b|Cuneiform|Conservative Judaism|Azure|Contemporary|Chabad\.org|Wikipedia|"
    r"Zornberg|Dor-Shav|Measure for Measure|Modern Commentator", re.I)
NUM_ONLY = re.compile(r"^\W*\d+[ab]?([:.\-]\d+[ab]?)*\W*$")
STOP = {"Chapter", "Source", "Sources", "Verse", "Part", "Section", "Oral", "Torah",
        "Song", "Wiki", "Chapters", "Note", "Notes", "Book", "Books", "Around", "Between"}


def cached_get(url, tag):
    key = os.path.join(CACHE, tag + "_" + re.sub(r"\W+", "_", url)[-80:] + ".json")
    cached = load_cached(key)
    if cached is not MISSING:
        return cached
    req = urllib.request.Request(url, headers={"User-Agent": findrefs.HEADERS["User-Agent"]})
    d = json.loads(urllib.request.urlopen(req, timeout=30).read())
    dump_atomic(d, key)
    time.sleep(0.3)
    return d


def free_text(sheet):
    parts = []
    for s in sheet.get("sources", []):
        for k in ("comment", "outsideText"):
            v = s.get(k)
            if isinstance(v, str):
                parts.append(v)
            elif isinstance(v, dict):
                parts.append(v.get("en", ""))
        ob = s.get("outsideBiText")
        if isinstance(ob, dict):
            parts.append(ob.get("en", ""))
    txt = " ".join(re.sub(r"<[^>]+>", " ", p or "") for p in parts)
    txt = re.sub(r"&nbsp;?|&amp;", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def find_refs(body):
    return findrefs.find_refs(body, CACHE)          # the one copy (audit 2026-12-24, finding 9)


def is_candidate(t):
    if NOISE.search(t) or NUM_ONLY.match(t):
        return False
    words = re.findall(r"[A-Za-z']{3,}", t)
    real = [w for w in words if w[0].isupper() and w not in STOP]
    return len(real) >= 1 and len(t) <= 60


def main():
    ids = []
    for tag in TAGS:
        try:
            d = cached_get(f"{BASE}/api/sheets/tag/{urllib.parse.quote(tag)}", "tag")
            ids += [s["id"] for s in d.get("sheets", [])][:PER_TAG]
        except Exception as e:
            log("tag err", tag, str(e)[:40])
    ids = list(dict.fromkeys(ids))
    log(f"{len(ids)} distinct sheets across {len(TAGS)} tags")

    def load(i):
        try:
            return free_text(cached_get(f"{BASE}/api/sheets/{i}", "sheet"))
        except Exception:
            return ""
    with ThreadPoolExecutor(6) as ex:
        texts = [t for t in ex.map(load, ids) if len(t) > 40]
    log(f"{len(texts)} sheets with usable free-text")

    ascii_h = re.compile(r"[A-Za-z]")
    failed = set()
    done, unanswered = [0], [0]
    def mine(t):
        try:
            found = find_refs(t[:4000])
        except Exception as e:      # said and counted, not skipped silently (norm-operator, #103)
            with _lock:
                unanswered[0] += 1
                log(f"  find-refs didn't answer ({str(e)[:60]}); text left out ({unanswered[0]} so far)")
            found = []
        for r in found:
            txt = (r.get("text") or "").strip()
            if txt and ascii_h.search(txt) and (r.get("linkFailed") or not r.get("refs")):
                with _lock:
                    failed.add(txt)
        with _lock:
            done[0] += 1
            if done[0] % 30 == 0:
                log(f"  find-refs {done[0]}/{len(texts)}  (distinct failures so far: {len(failed)})")
    with ThreadPoolExecutor(FR_WORKERS) as ex:
        list(ex.map(mine, texts))
    if unanswered[0]:
        log(f"  {unanswered[0]} of {len(texts)} texts left out: find-refs didn't answer for them")

    allf = sorted(failed)
    cands = sorted(c for c in allf if is_candidate(c))
    dump_atomic(allf, os.path.join(os.path.dirname(__file__), "v3_all_failures.json"), indent=0)
    dump_atomic(cands, os.path.join(os.path.dirname(__file__), "v3_candidates.json"), indent=0)
    log(f"\nDONE: {len(allf)} distinct EN failures; {len(cands)} plausible candidates for labeling")


if __name__ == "__main__":
    main()

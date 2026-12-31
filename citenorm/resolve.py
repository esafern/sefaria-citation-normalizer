"""Resolve a raw Anglo-Orthodox citation to a Sefaria URL: propose -> verify.

Generate candidate normalizations with rules.candidates(), ask Sefaria's
/api/name which one is a real reference, cache the answer. The rules never have
to be exactly right; Sefaria is the authority and the cache makes it
deterministic and offline-replayable.

A second pass canonicalizes the tractate/parsha name itself via Sefaria's own
/api/name completions ("Yerushalmi Brachot" -> ask Sefaria what "Brachot"
canonicalizes to -> "Berakhot" -> recompose as "Jerusalem Talmud Berakhot"),
instead of a hand-maintained spelling list: such a list can never keep up with
every Anglo transliteration a writer might use (Brachot/Brachos/B'rachot/...),
but Sefaria's own alt-title data already covers what the rules layer misses.
Ported from the private blog repo's pipeline/sefaria_linker/resolver.py, which had
the same idea but a bug that silently excluded every Tosefta/Mishnah
candidate from ever reaching it (fixed here and there — see docs/notes/INTEGRATION-PLAN.md).
"""
import functools
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import rules
from . import shared_dialect

BASE = "https://www.sefaria.org"

from . import __version__  # noqa: E402

# Identify ourselves to Sefaria's API (their etiquette, and so they can reach us).
USER_AGENT = f"citenorm/{__version__} (+https://github.com/esafern/sefaria-citation-normalizer)"


import contextvars  # noqa: E402

# explain(): a per-call record of what the resolver tried and why. A context
# variable, so concurrent callers (threads, a future API server) don't mix traces;
# None (the default) means not recording, at no cost.
_TRACE = contextvars.ContextVar("citenorm_trace", default=None)


def _note(step, text, **info):
    t = _TRACE.get()
    if t is not None:
        t.append({"step": step, "text": text, **info})


def _short(url):
    return urllib.parse.unquote(url.split("sefaria.org/", 1)[-1]).replace("_", " ") if url else url


class ResolverUnavailable(Exception):
    """Sefaria (or the title list) couldn't be reached, so the answer is unknown.
    Raised instead of returning None, so an outage is never cached as "unlinked"."""


# Requests to Sefaria for one citation: the 48-candidate cap bounds spellings, not requests, and the
# fallback passes ask again per candidate (audit 2026-12-20, N3). Every lookup counts, from the memo
# or the network, so the same code gives the same answer either way. The most a citation of the
# benchmark or the web sample used: see REQUEST_BUDGET's commit; the budget is far above it.
REQUEST_BUDGET = 150
_SPENT = contextvars.ContextVar("citenorm_requests", default=None)


# Word matches for one citation in the title-list pass, which compares each spelling with the titles
# that share its first word (counted as the spelling's distinctive words per title), with no request
# to Sefaria. Counted, not timed, so the same code with the same title list gives the same answer on
# any machine; the count grows with Sefaria's title list (fetched fresh), hence the room. The most a
# citation of the benchmark, the web sample, the development set or the absent-works trap needs when
# nothing matches (an upper bound): 279,000, with Sefaria's lists of 2026-11-24 and 2026-12-27
# alike (67,472 and 71,659 titles); two citations need over 200,000, the next 141,120.
COMPARE_BUDGET = 450_000


class _OverBudget(BaseException):
    """One citation reached REQUEST_BUDGET or COMPARE_BUDGET (the first argument says which). A
    BaseException, so that no `except Exception` in a check can take it for a failed lookup and
    let an answer through unchecked."""


def _budget_text(e):
    return (f"{COMPARE_BUDGET:,} title comparisons" if e.args and e.args[0] == "compare"
            else f"{REQUEST_BUDGET} requests to Sefaria")


def _spend():
    spent = _SPENT.get()
    if spent is not None:
        spent[0] += 1
        if spent[0] > REQUEST_BUDGET:
            raise _OverBudget("request")


def _compare(words):
    """Count one title comparison of a spelling of `words` distinctive words (a comparison costs
    about that many word matches)."""
    spent = _SPENT.get()
    if spent is not None and len(spent) > 1:
        spent[1] += words
        if spent[1] > COMPARE_BUDGET:
            raise _OverBudget("compare")


def _write_json_atomic(path, obj, ascii_only=False):
    """Write JSON as UTF-8 to a temporary file, then rename it over `path`, so a failed
    write never leaves a partial file. (On a host whose locale isn't UTF-8, a plain
    open(path, "w") stopped at the first non-ASCII character, leaving a stub every worker
    then read.)"""
    tmp = f"{path}.tmp.{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=ascii_only, indent=None if ascii_only else 1,
                      sort_keys=not ascii_only)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _cache_dir():
    """Where downloaded data lives: $CITENORM_CACHE, else ~/.cache/citenorm."""
    d = os.environ.get("CITENORM_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "citenorm")
    os.makedirs(d, exist_ok=True)
    return d


# Opt-in memo of Sefaria's answers, for evaluation runs (CITENORM_API_MEMO=<file>): with it,
# rescoring a changed resolver over thousands of citations asks Sefaria only what it hasn't
# asked before. Off by default, so the library always asks Sefaria. Only successful answers
# are kept; a failure is never remembered (an outage must not become "not a reference").
# Sefaria's data changes over time: delete the file to start fresh.
_API_MEMO = None
_API_MEMO_DIRTY = False


def _api_memo():
    global _API_MEMO
    path = os.environ.get("CITENORM_API_MEMO")
    if not path:
        return None
    if _API_MEMO is None:
        try:
            with open(path, encoding="utf-8") as f:
                _API_MEMO = json.load(f)
        except (OSError, ValueError):
            _API_MEMO = {}
    return _API_MEMO


def save_api_memo():
    """Write the memo (if CITENORM_API_MEMO is set and anything new was asked)."""
    global _API_MEMO_DIRTY
    path = os.environ.get("CITENORM_API_MEMO")
    if path and _API_MEMO is not None and _API_MEMO_DIRTY:
        _write_json_atomic(path, _API_MEMO)
        _API_MEMO_DIRTY = False


# Pacing, in one place: every request to Sefaria goes through _urlopen, which waits until `polite`
# seconds have passed since the previous request ended. resolve() and explain() set `polite` for
# the call (a context variable, so the API server's threads don't share it); answers from the memo
# send nothing and wait for nothing. Before, each caller paused after its own requests, and some
# didn't: on one citation 47 of 95 gaps were unpaced (audit 2026-12-24, finding 5).
_POLITE = contextvars.ContextVar("citenorm_polite", default=0.2)
_LAST_REQUEST_END = [0.0]       # time.monotonic() when the last request to Sefaria ended
# one request at a time per process: threads read and wrote the clock unlocked, so 8 threads sent
# 32 requests in under a second (audit 2026-12-27). Separate processes (the demo's workers) keep
# their own clocks: the pacing is per process (demo/DEPLOY.md).
_PACE_LOCK = threading.Lock()


def _urlopen(req, timeout):
    """urllib.request.urlopen(...).read(), paced: the only place a request to Sefaria is sent."""
    with _PACE_LOCK:
        wait = _LAST_REQUEST_END[0] + _POLITE.get() - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return urllib.request.urlopen(req, timeout=timeout).read()
        finally:
            _LAST_REQUEST_END[0] = time.monotonic()


def _get_json(path, timeout=15):
    """GET a Sefaria API path (e.g. "/api/name/Berakhot 2a") as JSON, with our User-Agent."""
    global _API_MEMO_DIRTY
    if path != "/api/index/titles":       # the title list is one download for every citation
        _spend()
    memo = _api_memo() if not path.startswith("/api/index/") else None
    if memo is not None and path in memo:
        return json.loads(json.dumps(memo[path]))          # a copy: callers may change it
    req = urllib.request.Request(BASE + path, headers={"User-Agent": USER_AGENT})
    data = json.loads(_urlopen(req, timeout=timeout))
    if memo is not None:
        memo[path] = data
        _API_MEMO_DIRTY = True
    return data

# The renamed corpus-prefix forms rules.candidates() can produce (the
# replacement side of shared_dialect.PREFIXES), longest first so a shorter
# prefix can't shadow a longer one it's a substring of.
_RENAMED_PREFIXES = sorted({repl for _, repl in shared_dialect.PREFIXES}, key=len, reverse=True)


_UNSET = object()


class Cache:
    def __init__(self, path=None):
        self.path = path
        self.data = {}
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    self.data = json.load(f)
                if not isinstance(self.data, dict):  # valid JSON, but not a cache ([], "x")
                    raise ValueError("not a JSON object")
            except ValueError:
                self.data = {}
                os.replace(path, path + ".corrupt")   # keep it for inspection, start clean
        self._dirty = False

    def get(self, k):
        return self.data.get(k)

    def __contains__(self, k):
        return k in self.data

    def set(self, k, v):
        # dict.get's default (None) is indistinguishable from a stored
        # known-miss (also None) -- use a sentinel so setting a *fresh*
        # known-miss actually persists instead of silently no-op'ing (it
        # otherwise never lands in self.data, so every genuinely-unresolved
        # citation gets re-queried against Sefaria on every run, forever).
        if self.data.get(k, _UNSET) != v:
            self.data[k] = v
            self._dirty = True

    def save(self):
        if self.path and self._dirty:
            _write_json_atomic(self.path, self.data)
            self._dirty = False


_UP_CHECKED = [0.0, False]     # [when, answer] of the last "is Sefaria up?" check


def _sefaria_up():
    """Does Sefaria answer a question it always answers? Asked over the network (never the
    memo). Only "down" is remembered, for a minute, so an outage costs one check a minute. "Up"
    is asked again on every server error: remembered, an outage starting within the minute after
    a good check had each 500 read as "not a reference" and cached for good (audit 2026-12-15)."""
    now = time.time()
    if _UP_CHECKED[1] or now - _UP_CHECKED[0] > 60:
        _spend()        # counted like any request: 96 "up" checks took one citation to 192 (audit 2026-12-27)
        try:
            req = urllib.request.Request(BASE + "/api/name/Genesis", headers={"User-Agent": USER_AGENT})
            ok = bool(json.loads(_urlopen(req, timeout=15)).get("is_ref"))
        except Exception:
            ok = False
        _UP_CHECKED[:] = [now, ok]
    return _UP_CHECKED[1]


def _name_json(q, timeout=15):
    """/api/name for q. A 500 while Sefaria otherwise answers is about this input (Sefaria
    issue #4186: "Chizkuni, Bereshis 38:9"), so it means "not a reference" (None); a 500
    while Sefaria doesn't answer is an outage and raises, as any other failure does."""
    try:
        # safe="": a "/" in the citation is part of the name, not a path ("x/../../index/titles"
        # reached another path on Sefaria; audit 2026-12-27). Sefaria answers "%2F" as text (tried
        # 2026-12-27: "Genesis 1%2F2" -> 200, not a reference).
        return _get_json("/api/name/" + urllib.parse.quote(q, safe=""), timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 500 and _sefaria_up():
            _note("server error", f"Sefaria answers {q!r} with a server error (its issue #4186); "
                  f"taken as not a reference")
            return None
        raise


def _name(q, timeout=15):
    d = _name_json(q, timeout=timeout)
    if d is None:
        return None
    if d.get("is_ref") and d.get("url"):
        return BASE + "/" + d["url"].lstrip("/")
    return None


def _name_candidates(work, limit=5, timeout=15):
    """Candidate canonical titles for a bare work name, best-first: an exact
    ref match, then typed ref completions (skipping AuthorTopic/Topic
    entries, e.g. "Bereshit" the Topic vs "Bereshit Rabbah" the text), then
    bare completion strings as a last resort (older API shape)."""
    d = _name_json(work, timeout=timeout) or {}
    out = []

    def add(x):
        if x and x not in out:
            out.append(x)

    if d.get("is_ref") and d.get("ref"):
        add(d["ref"])
    for o in (d.get("completion_objects") or []):
        if o.get("type") == "ref":
            add(o.get("title"))
    for c in (d.get("completions") or []):
        add(c)
    return out[:limit]


# Words a canonical title may legitimately drop: connectors and generic
# structural/editorial words that never distinguish one work from another.
# Anything NOT in this set (Tosafot, Mishnah, Midrash, Palagi, YD, Lav, ...)
# carries meaning, and a canonical title that drops it is a different work.
_DROPPABLE = {
    "of", "the", "on", "to", "and", "in", "a",
    # ("laws"/"hilchot" are NOT droppable: "Hilchot Shabbat 2:3" -> "Shabbat 2:3" would
    # make Sefaria read Mishnah Shabbat 2:3. Hilchot says "a halachic code".)
    "sefer", "seifer", "tractate", "masechet", "maseches", "masechta",
    "mesechet", "meseches", "mesechta", "mesechtas", "masekhet",
    "talmud", "bavli", "babylonian", "gemara",
    "note", "notes", "verse", "verses", "chapter", "chap", "ch",
    "introduction", "intro",
    # numbering words: they label the number, they don't pick a section
    # (unlike Lav / Prohibition / responsa, which stay distinctive)
    "mitzvah", "mitzva", "mitvah", "siman", "seif", "no", "number",
    "page", "pg", "daf", "vol", "volume",
}

# Names for the Rambam / Mishneh Torah: any one in the citation is satisfied
# by any one in the canonical title ("Yad, Yesodey Hatorah" -> "Rambam,
# Yesodey haTorah"; "Moses Maimonides, Mishneh Torah, ..." -> "Mishneh Torah,
# ..."). Deliberately NOT satisfied by an unrelated title: "Sefer Hamitzvot of
# Rambam" -> "Sefer Hamitzvot of Rasag" still fails.
_RAMBAM = {"rambam", "maimonides", "moses", "yad", "mishneh"}
# On the title side only these count: "Yad." alone is Sefaria's abbreviation for
# tractate Yadayim, so it must not satisfy "Rambam".
_RAMBAM_TITLE = {"rambam", "maimonides", "mishneh"}


def _split_words(s):
    # rejoin a hyphenated/apostrophized article: Ha-Shanah, Ha'Shanah -> HaShanah
    s = re.sub(r"\b(ha|de|ve)[-'’](?=[a-z])", r"\1", s, flags=re.I)
    # a quoted acronym is one word, the Hebrew way of abbreviating: S"A, Y"D, Rash"i, B"M.
    # Split into letters, S"A lost its A as the English article and matched "S.S." (Song of Songs).
    s = re.sub(r"(?<=[A-Za-z])[\"”״](?=[A-Za-z])", "", s)
    return re.findall(r"[A-Za-z'’]+", s)


@functools.lru_cache(maxsize=20000)
def _word_key(w):
    """Lowercase, drop apostrophes/punctuation and a leading 'ha'/'de' article
    so HaChaim/Hachaim/Chaim and D'Rabbi/DeRabbi compare equal."""
    w = re.sub(r"[^a-z]", "", w.lower())
    return re.sub(r"^(?:ha|de)(?=[a-z]{3})", "", w)


def _skeleton(k):
    """Consonant skeleton for transliteration-insensitive comparison:
    kh/ch/q->k, th->t, Ashkenazi s->t (Kesubos/Ketubot), vowels and
    doubled letters dropped. HaYosher/HaYashar and Brachot/Berakhot agree;
    Bekhorot/Berakhot (bkrt vs brkt) do not."""
    k = re.sub(r"(?<=.{3})h$", "", k)          # Metziah/Metzia, Rabbah/Rabba
    k = k.replace("tz", "z").replace("ts", "z")  # Metzia/Metsia
    k = k.replace("kh", "k").replace("ch", "k").replace("q", "k").replace("th", "t")
    k = k.replace("sh", "S").replace("s", "t").replace("ph", "f").replace("v", "b")  # bet/vet
    k = k[0] + re.sub(r"[aeiouy]", "", k[1:]) if k else k
    return re.sub(r"(.)\1+", r"\1", k)


def _translit(k):
    """Consonant skeleton of a word key for comparing Hebrew transliterations.
    Merges only genuine variants: tav as s or t (Kesubos/Ketubot), tz = ts, sh,
    th = t, ph = f, v = b (bet/vet), q = k, ch = kh, and a NON-initial k = ch
    (Berakoth/Berakhot; but Kallah != Challah: kaf vs chet). A y before a vowel is
    a consonant (Kilayim != Kelim). Vowels are compared separately (_vowel_groups)."""
    k = re.sub(r"(?<=[aeiou])h$", "", k)                 # final h after a vowel
    k = k.replace("tz", "z").replace("ts", "z").replace("sh", "S").replace("kh", "C")
    k = k.replace("ch", "C").replace("th", "t").replace("ph", "f").replace("q", "k")
    k = k.replace("w", "v").replace("v", "b").replace("c", "k").replace("s", "t")
    k = k.replace("h", "C")                              # academic h for chet (Bahya/Bachya)
    k = k[:1] + k[1:].replace("k", "C")                  # non-initial k = chaf
    out = []
    for i, ch in enumerate(k):
        nxt = k[i + 1] if i + 1 < len(k) else ""
        # y is a consonant before a/e/o/u (Vayera, Kilayim's "ya"... ), a vowel otherwise
        # (Chayim = Chaim)
        vowel = ch in "aeiou" or (ch == "y" and not (nxt and nxt in "aeou"))
        if not vowel and (not out or out[-1] != ch):
            out.append(ch)
    return "".join(out)


def _vowel_groups(k):
    """Vowel classes per gap between consonants, e-class dropped."""
    k = re.sub(r"(?<=[aeiou])h$", "", k)
    groups, cur = [], ""
    for i, ch in enumerate(k):
        nxt = k[i + 1] if i + 1 < len(k) else ""
        is_v = ch in "aeiou" or (ch == "y" and not (nxt and nxt in "aeou"))
        if is_v:
            cur += ch
        elif cur:
            groups.append(cur)
            cur = ""
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        g = g.replace("ei", "e").replace("ey", "e")            # tzere: same class as e (dropped)
        g = g.replace("ee", "i").replace("oo", "u").replace("ou", "u").replace("y", "i")
        cls = "".join(sorted({"a": "A", "o": "A", "u": "U", "i": "I"}.get(c, "") for c in g if c != "e"))
        cls = "".join(dict.fromkeys(cls))
        if cls:
            out.append(cls)
    return out


def _same_shape(a, b):
    """What the consonant skeleton and vowel classes can't see:
      - a leading vowel: Orach is not Rokeach, Ohel is not Hall (both reduce to r-ch, h-l);
      - a final vowel (a silent final h aside, and a final y is a vowel: Yesodei = Yesodey):
        Tosefta is not Tosfot, Megilla = Megillah.
    (A rule for short words - Rosh != Rash - was tried and dropped: on the full set it only cost
    real Ashkenazi spellings, Bovo = Bava, Odom = Adam.)"""
    def opens(w):
        return w[:1] in "aeiou"

    def closes(w):
        return re.sub(r"(?<=[aeiou])h$", "", w)[-1:] in "aeiouy"
    return opens(a) == opens(b) and closes(a) == closes(b)


@functools.lru_cache(maxsize=20000)
def _words_match(a, b):
    """Same word up to Hebrew transliteration (see _translit). Short words must
    match exactly. The ratio fallback is strict (0.9, same first letter): a
    looser one matched Megillah/Me'ilah and Orlah/Torah."""
    if a == b:
        return True
    if min(len(a), len(b)) <= 3:
        # short words must match exactly, except for a silent h after a vowel
        # ("Ohr" = "Or", both for the same Hebrew word)
        def quiet(w):
            return re.sub(r"(?<=[aeiou])h(?=[^aeiou]|$)", "", w)
        return quiet(a) == quiet(b)
    ca, cb = _translit(a), _translit(b)
    if not _same_shape(a, b):
        return False
    if ca == cb and _vowel_groups(a) == _vowel_groups(b):
        return True
    # Fallback for vowel-only differences (Tosfot/Tosafot): the consonants must be
    # identical. A ratio alone accepted Vaera/Vayera (different parashot).
    from difflib import SequenceMatcher
    return (ca == cb and a[0] == b[0] and min(len(a), len(b)) >= 5
            and SequenceMatcher(None, a, b).ratio() >= 0.85)


# What a canonical title may ADD that the citation lacks: connectors only.
# (The citation may contain any _DROPPABLE word the title lacks, but a title
# that adds "Introduction" or "Volume" has picked a section.)
# ("Sefer" is NOT here: "Sefer Yesodei HaTorah" is a different book from the
# Rambam's "Yesodei HaTorah".)
_CANON_MAY_ADD = {"of", "the", "on", "to", "and", "in", "a", "for", "talmud", "bavli"}   # "Guide to/for the Perplexed"


def _distinctive(words):
    out = []
    for w in words:
        if w in ("I", "II", "III", "IV"):   # I Samuel vs II Samuel: meaningful
            out.append(w.lower())
            continue
        k = _word_key(w)
        if k and w.lower() not in _DROPPABLE and k not in _DROPPABLE:
            out.append(k)
    return out


# The Tanakh's Hebrew book names, for a looser spelling match than the general one
# (Yirmiya = Yirmiyahu, Yechezkayl = Yechezkel), over a short, fixed list of names unlike each
# other (LESSONS 7); other words share their skeletons, so the ending must agree too (LESSONS 25). Left out: names that are also
# something else (Shoftim, Shmuel, Melachim, Malachi; LESSONS 7) and names under 6
# letters, which collide (Ezra and Ezer, Yoel and Yael).
_HEBREW_BOOKS = {
    "bereshit": "genesis", "shemot": "exodus", "vayikra": "leviticus", "bamidbar": "numbers",
    "devarim": "deuteronomy", "yehoshua": "joshua", "yeshayahu": "isaiah", "yirmiyahu": "jeremiah",
    "yechezkel": "ezekiel", "hoshea": "hosea", "ovadiah": "obadiah", "nachum": "nahum",
    "chavakuk": "habakkuk", "tzefaniah": "zephaniah", "chaggai": "haggai", "zechariah": "zechariah",
    "tehillim": "psalms", "mishlei": "proverbs", "kohelet": "ecclesiastes", "nechemiah": "nehemiah",
}


def _book_skel(k):
    # -yahu and -yah are one name (Yirmiyahu, Yirmiya); a final h is silent
    k = re.sub(r"(?:hu|h)$", "", re.sub(r"[^a-z]", "", k.lower()))
    return _skeleton(k) if k else k


def _book_ending(k):
    """How a book name closes, which the skeleton can't see: in -ya/-i or not, in a vowel or not
    (-yahu and a final h dropped first, as in _book_skel). Yereim and Yirmiyahu share a skeleton
    but not an ending, nor do Yehashaya and Yehoshua (audit 2026-12-30: Yereim was answered as
    Jeremiah, Yehashaya, the writer's Isaiah, as Joshua)."""
    k = re.sub(r"h$", "", re.sub(r"hu$", "", re.sub(r"[^a-z]", "", k.lower())))
    return bool(re.search(r"[yi]a?$", k)), k[-1:] in "aeiouy"


_BOOK_SKELS = None


@functools.lru_cache(maxsize=20000)
def _book_group(k):
    """The English book title for a Hebrew book-name word key, else None."""
    global _BOOK_SKELS
    from .rules import BOOKS
    for pat, eng in BOOKS:
        if " " not in eng and re.fullmatch(pat.lower().replace("'", ""), k):
            return eng.lower()
    if any(k == e.lower() for _, e in BOOKS):
        return k
    if len(k) >= 6:
        if _BOOK_SKELS is None:
            _BOOK_SKELS = {}
            for heb, eng in _HEBREW_BOOKS.items():
                _BOOK_SKELS.setdefault(_book_skel(heb), set()).add(eng)
        hit = _BOOK_SKELS.get(_book_skel(k), set())
        if len(hit) == 1:
            heb = next(h for h, e in _HEBREW_BOOKS.items() if e in hit)
            if k[:1] == heb[:1] and _book_ending(k) == _book_ending(heb):
                return next(iter(hit))
    return None


# The words of the Mishnah's 63 tractate names, for a looser match than the general one
# (Yuma = Yoma, Kiddusin = Kiddushin, Mesia = Metzia): vowels ignored and s/sh/t/tz alike, but
# only against this fixed list, and only when exactly one tractate word fits (Kilayim/Kelim,
# Shabbat/Sheviit/Shevuot collide that way and keep the strict match). LESSONS 7. Left out:
# "rosh" (also the Rosh, a commentator; the loose match took Rash for it).
_TRACTATE_WORDS = """berakhot peah demai kilayim sheviit terumot maasrot maaser sheni challah orlah bikkurim
shabbat eruvin pesachim shekalim yoma sukkah beitzah hashanah taanit megillah moed katan chagigah
yevamot ketubot nedarim nazir sotah gittin kiddushin bava kamma metzia batra sanhedrin makkot shevuot
eduyot avodah zarah avot horayot zevachim menachot chullin bekhorot arakhin temurah keritot meilah
tamid middot kinnim kelim oholot negaim parah tahorot mikvaot niddah makhshirin zavim tevul yadayim
oktzin""".split()
_TRACTATE_SKELS = None


def _tractate_skel(w):
    c = _translit(w)
    return re.sub(r"[tSzs]", "s", c)


@functools.lru_cache(maxsize=20000)
def _tractate_word(k):
    """The tractate-name word k stands for, if exactly one fits; else None."""
    global _TRACTATE_SKELS
    if len(k) < 4:
        return None
    if _TRACTATE_SKELS is None:
        _TRACTATE_SKELS = {}
        for w in _TRACTATE_WORDS:
            if len(w) >= 4:
                _TRACTATE_SKELS.setdefault(_tractate_skel(w), set()).add(w)
    sk = _tractate_skel(k)
    hit = _TRACTATE_SKELS.get(sk, set()) if len(sk) >= 2 else set()
    if len(hit) != 1:
        return None
    w = next(iter(hit))
    # the first letter and the vowels at either end must agree (_same_shape): Shik is not
    # Sukkah (audit 2026-12-30: Maharam Shik, a responsa, was answered as Maharam on Sukkah)
    return w if k[:1] == w[:1] and _same_shape(k, w) else None


def _matches_any(k, keys, keys_are_title=True):
    """Does citation/title word k match any of keys? The Rambam name group is
    asymmetric: a citation's "Yad"/"Moses" may stand for the Rambam, but a title's
    "Yad." is tractate Yadayim, so only rambam/maimonides/mishneh count on the
    title side."""
    if keys_are_title:
        if k in _RAMBAM and _RAMBAM_TITLE & set(keys):
            return True
    elif k in _RAMBAM_TITLE and _RAMBAM & set(keys):
        return True
    bg = _book_group(k)
    if bg and any(_book_group(c) == bg for c in keys if c):
        return True
    # one side must be the tractate's own spelling: two loose spellings of different things
    # can share a shape (Makos and the abbreviation "Makhsh."; Massei and Matot)
    tw = _tractate_word(k)
    if tw and any(_tractate_word(c) == tw and tw in (k, c) for c in keys if c):
        return True
    return any(_words_match(k, c) for c in keys if c)


def _guard_reason(source, canon):
    """True if `canon` is a safe canonicalization of `source`:
    1. every distinctive word of `source` has a match in `canon` (nothing
       dropped: "Kaf Hachaim Palagi" -> "Kaf HaChayim on Shulchan Arukh" drops
       the author; "Tosfot Avodah Zarah" -> "Avodah Zarah" drops the
       commentary layer; "of Rambam" -> "of Rasag" swaps the author), and
    2. every distinctive word of `canon` has a match in `source` (nothing
       added). An added word means Sefaria's suggestion picked a section or
       sub-work the writer never named: "Moreh Nevuchim" -> "Guide for the
       Perplexed, Prefatory Remarks"; "Aruch Hashulchan 529:4" -> "Arukh
       HaShulchan, Yoreh De'ah"; "Shmuel" -> "I Samuel"; "Pirkei Avot,
       Commentary on" -> "German Commentary on Pirkei Avot". Choosing one is
       guessing, so the citation is left unlinked instead.
    So canonicalization may change spelling and casing, never meaning.
    Returns None if `canon` is safe, else the reason in plain words.
    """
    # Sefaria titles some Torah commentaries "X on Torah, Genesis"; that's the
    # same thing as "X on Genesis", not an added word.
    canon = re.sub(r"\bon Torah, ", "on ", canon)
    src = _distinctive(_split_words(source))
    can = _distinctive(_split_words(canon))
    if not src or not can:
        return "nothing to compare"
    dropped = [w for w in _split_words(source)
               if (k := _word_key(w)) and k in src and not _matches_any(k, can)]
    if not all(_matches_any(k, can) for k in src):
        return f"drops {', '.join(repr(w) for w in dropped) or 'a word'}"
    # same order: "Aruch Hashulchan" -> "Shulchan Aruch" is a different book
    # (matched left to right, so a repeated word - "Kaf HaChayim ... Orach Chayim" - pairs
    # with its own occurrence, not the first one; two words for one thing - "Mishlei/Proverbs",
    # "Midrash Tehillim to Psalms" - may share a position)
    at = 0
    for k in src:
        nxt = next((i for i in range(at, len(can)) if _matches_any(k, [can[i]])), None)
        if nxt is None:
            return "changes the word order"
        at = nxt
    # no added numbers: "..., part" -> "..., Part 1" picks a part
    extra = set(re.findall(r"\d+", canon)) - set(re.findall(r"\d+", source))
    if extra:
        return f"adds the number {', '.join(sorted(extra))}"
    # Sefaria titles some Mishneh Torah sections only by their full compound
    # name ("Rambam, Hilchot Tefilah and Birkat Kohanim"); a writer citing the
    # first half ("Hilchot Tfila") means the same section. Allow a trailing
    # "and ..." clause for that title family only.
    if re.match(r"^Rambam, Hilchot ", canon) and re.search(r"\s(?:and|u|v')\s?\S", canon):
        canon = re.split(r"\s(?:and)\s", canon)[0]
    src_all = [_word_key(w) for w in _split_words(source)]
    canon_words = _split_words(canon)
    # "Kaf Hachayim OC 23:1" -> "Kaf HaChayim on Shulchan Arukh, Orach Chayim": the section
    # the writer named implies the Shulchan Arukh, so those two words aren't added meaning.
    sa_implied = _names_a_section(source)
    added = [w for i, w in enumerate(canon_words)
             if not (sa_implied and w.lower() in ("shulchan", "arukh", "aruch"))
             and (w.lower() not in _CANON_MAY_ADD
                 or (w.lower() in ("talmud", "bavli") and i > 0))
             and not _matches_any(_word_key(w) if w not in ("I", "II", "III", "IV") else w.lower(),
                                  src_all + src, keys_are_title=False)]
    if not added and not sa_implied:
        # a word the source has once, twice in the suggestion: "Ibn Ezra to" -> "Ibn Ezra on
        # Ezra" adds the book of Ezra, though each word matches (2026-12-27)
        for k in dict.fromkeys(can):
            n = sum(1 for c in can if c == k)
            have = sum(1 for s in src if _matches_any(s, [k]))
            if n > have >= 1:
                added.append(next((w for w in canon_words if _word_key(w) == k), k))
    return f"adds {', '.join(repr(w) for w in added)}" if added else None


def _keeps_all_words(source, canon):
    """True if `canon` is a safe canonicalization of `source` (see _guard_reason)."""
    return _guard_reason(source, canon) is None


_ROMAN_PART = re.compile(r"(?:^|[\s_,])(I{1,3}|IV)(?=[\s_,.]|$)")


def _adds_part_numeral(source, url):
    """Sefaria alt titles sometimes pick an edition/part for you: "Noda
    B'Yehudah, Yoreh Deah" resolves to "Noda BiYehudah I, ..." (Mahadura
    Kamma). If the resolved title carries a part numeral the citation never
    wrote, the part was guessed."""
    title = urllib.parse.unquote(url.split("sefaria.org/", 1)[-1]).split(".")[0]
    return bool(_ROMAN_PART.search(title)) and not _ROMAN_PART.search(" " + source + " ")


# A number right after one of these words is a sub-locator (a footnote, a se'if
# katan), not the work's top-level section: "Mishna Berurah in note 48" is note 48
# of some siman, not siman 48. Canonicalizing such a head would drop the word and
# promote the number.
_SUBLOCATOR_TAIL = re.compile(
    r"\b(?:notes?|footnotes?|fn|n\.|s\.?\s?k\.?|s\"k|se'?if\s+katan|seif\s+katan|comment|"
    r"para(?:graph)?|\u00b6)\s*$", re.I)


def _resolve_via_canonicalization(cands, polite):
    """Second-pass fallback: split a candidate into (corpus prefix, work
    head, numbers), ask Sefaria to canonicalize just the head, recompose."""
    for cand in cands:
        m = re.match(r"^(?P<head>.*?[A-Za-z])\s+(?P<nums>\d[\d:,.\s\-ab]*)$", cand)
        if not m:
            continue
        head, nums = m.group("head"), m.group("nums").strip()
        if _SUBLOCATOR_TAIL.search(head):
            continue
        if re.search(r"\d", head):
            # A number inside the work name ("Foundations of Torah 5 Rambam 1")
            # means the locator is split; recomposing with only the trailing
            # number would point at the wrong chapter.
            continue
        prefix = ""
        full_head = head
        for pre in _RENAMED_PREFIXES:
            if head.startswith(pre):
                prefix, head = pre, head[len(pre):]
                break
        else:
            # No recognized (already-renamed) prefix found. If `head` still
            # carries a raw, un-renamed corpus qualifier ("Yerushalmi
            # Brachot"), a renamed sibling candidate exists elsewhere in
            # `cands` and gets processed correctly on its own turn instead;
            # canonicalizing this one whole would silently drop the
            # qualifier and risk a mislink (Yerushalmi Brachot -> Mishnah
            # Berakhot). This check must come after (not instead of) the
            # loop above: Tosefta/Mishnah/Mishna's PREFIXES rewrite only
            # normalizes a comma, so their "already renamed" and "still
            # raw" forms are the same string — checking this first would
            # wrongly exclude them too.
            if any(re.search(pat, cand, re.I) for pat, _ in shared_dialect.PREFIXES):
                continue
        # Try the head without its corpus prefix, then the whole head: "Mishna
        # Brura" must not be canonicalized as the Mishnah of tractate "Brura".
        attempts = [(prefix, head)] + ([("", full_head)] if prefix else [])
        for pre, hd in attempts:
            url = _canonicalize_and_resolve(pre, hd, nums, polite)
            if url:
                return url
    return None


def _canonicalize_and_resolve(prefix, head, nums, polite):
    try:
        canons = _name_candidates(head)
    except Exception as e:
        raise ResolverUnavailable(str(e)) from e
    for canon in canons:
        if not canon or canon == head:
            continue
        why = _guard_reason(head, canon)
        if why:
            _note("rejected", f"Sefaria suggested {canon!r} for {head!r}: rejected, it {why}",
                  suggestion=canon, reason=why)
            continue  # completion drops part of the citation: a different work
        try:
            url = _name(f"{prefix}{canon} {nums}")
        except Exception as e:
            raise ResolverUnavailable(str(e)) from e
        if url and _adds_part_numeral(head, url):
            _note("rejected", f"{_short(url)}: rejected, it picks a part (I/II) the citation doesn't name",
                  reason="part numeral")
            continue
        if url:
            _note("matched", f"{head!r} -> {canon!r} (same name, different spelling) -> {_short(url)}",
                  via="suggestion", suggestion=canon)
            return url
        _note("tried", f"{prefix}{canon} {nums}: not a reference")
    return None


def _name_ref_completions(work, limit=10, timeout=15):
    """Like _name_candidates, but keeps each completion's canonical `key`
    (not just its display `title`) — needed to resolve a target whose
    canonical form isn't textually close to the query."""
    try:
        d = _get_json("/api/name/" + urllib.parse.quote(work, safe="") + f"?limit={limit}", timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 500 and _sefaria_up():        # about this input (see _name_json)
            return []
        raise
    return [o for o in (d.get("completion_objects") or [])
            if o.get("type") == "ref" and o.get("key")]


def _normalize_word(w):
    return re.sub(r"[.'’\-,]", "", w).lower()


def _resolve_bare_via_canonicalization(cands, orig_citation, polite):
    """Third-pass fallback for candidates with NO trailing locator (a bare
    work name: "Kesubos", "Tosefta to Tractate Chagigah") -- the regex-based
    canonicalization above only fires on a head+numbers shape. Ask Sefaria
    for ref completions and accept one only if every word of its canonical
    `key` is already traceable, as a normalized whole-word match, to
    something the user actually wrote. Deliberately stricter than the
    locator-bearing fallback: with no page number to anchor on, a wrong
    accept here mislinks a whole book, not just widens a page match.

    This will NOT catch a genuine spelling correction ("Kesubos" ->
    "Ketubot" needs an actual letter change: Ashkenazi soft-tav as "s" vs.
    Sephardi/modern "t" -- not just reformatting). That's a known, disclosed
    gap, not a bug here: closing it needs either a hand-typed alias (this
    project deliberately rejects that shape, see docs/notes/HANDOFF.md) or a bounded
    phonetic-substitution generator (real mislink-risk surface of its own,
    not attempted). It does catch legitimate reformatting: connector words
    ("Tosefta to Tractate Chagigah" -> "Tosefta Chagigah"), hyphenation
    ("Rosh Ha-Shanah" -> "Rosh Hashanah"), and an unstripped prefix
    ("Mesechet Rosh Hashanah" -> "Rosh Hashanah").
    """
    orig_tokens = {_normalize_word(w) for w in re.findall(r"[A-Za-z'’\-.]+", orig_citation)}
    for cand in cands:
        if re.search(r"\d", cand):
            continue  # has a locator; handled by _resolve_via_canonicalization
        try:
            refs = _name_ref_completions(cand)
        except Exception as e:
            raise ResolverUnavailable(str(e)) from e
        for o in refs:
            key = o["key"]
            words = re.findall(r"[A-Za-z'’\-.]+", key)
            if not words or not all(_normalize_word(w) in orig_tokens for w in words):
                continue
            why = _guard_reason(cand, key)
            if why:
                _note("rejected", f"Sefaria suggested {key!r} for {cand!r}: rejected, it {why}",
                      suggestion=key, reason=why)
                continue  # same guard as pass 2, in the other direction
            try:
                url = _name(key)
            except Exception as e:
                raise ResolverUnavailable(str(e)) from e
            if url:
                _note("matched", f"{cand!r} -> {key!r} -> {_short(url)}", via="suggestion", suggestion=key)
                return url
    return None


def _hilchot_is_ambiguous(citation, url):
    """rules.candidates() rewrites a bare "Hilchot X n:m" to the Rambam's
    "Rambam, Hilchot X". That's only safe if no OTHER work is called "Hilchot
    X": "Hilchot Talmud Torah 3:7" is also the Baal HaTanya's Hilkhot Talmud
    Torah. If the bare head (spelling-matched) is a non-Rambam title in
    Sefaria's completions, the citation is ambiguous: leave it unlinked."""
    if not url:
        return False
    m = re.match(r"^\s*(Hil(?:chot|chos|khot|khos|\.)\s+.+?)\s*\(?\d", citation, re.I)
    if not m or re.search(r"\b(Rambam|Mishneh Torah|Mishnah Torah|Maimonides|Yad)\b", citation, re.I):
        return False
    head = m.group(1)
    if "Mishneh_Torah" not in url:
        # We picked another work's "Hilchot X"; ambiguous if the Rambam has one too.
        sec = re.sub(r"^\s*Hil(?:chot|chos|khot|khos|\.)\s+", "", head, flags=re.I)
        for t in _vocab_matches("Rambam, Hilchot " + sec)[:4]:
            try:
                u = _name(t)
            except Exception as e:
                raise ResolverUnavailable(str(e)) from e
            if u and "Mishneh_Torah" in u:
                return True
        return False
    try:
        titles = [o.get("title", "") for o in _name_ref_completions(head, limit=15)]
    except Exception as e:
        raise ResolverUnavailable(str(e)) from e
    titles += _vocab_matches(head)
    seen = set()
    for t in titles:
        if t in seen or re.match(r"^(Rambam|Mishneh Torah)\b", t) or not _keeps_all_words(head, t):
            continue
        seen.add(t)
        # same name; does it belong to a different work? (a lowercase or variant
        # alt title of the Mishneh Torah itself doesn't count)
        try:
            other = _name(t[:1].upper() + t[1:])
        except Exception as e:
            raise ResolverUnavailable(str(e)) from e
        if other and "Mishneh_Torah" not in other:
            return True
        if len(seen) >= 6:
            break
    return False


# --------------------------------------------------------------------------
# Vocabulary-anchored pass ("tier 1.5"): match the work name against Sefaria's
# full title list instead of relying on /api/name's top-N autocomplete ranking,
# which often omits the right title ("Rambam, Hilchot Eidus" never surfaces
# "Rambam, Hilchot Edut"). Same _keeps_all_words guard; every pick is still
# verified live by _name().
def _titles_path():
    return os.path.join(_cache_dir(), "titles.json")
_TITLE_INDEX = None


_MIN_TITLES = 10000   # Sefaria has ~67,000; anything far below is a broken download
_TITLES = [None, None]   # (path, mtime, size) of the file last read, and its parsed list


def _load_titles():
    """Sefaria's title list, from the cache or (once) from the API. Raises
    ResolverUnavailable rather than ever returning a partial or empty list. The parsed list
    (about 3 MB of JSON) is kept for as long as the file is unchanged: four helpers ask for it,
    and each used to read and parse it again (audit 2026-12-15, finding 13)."""
    path = _titles_path()
    try:
        st = os.stat(path)
        if _TITLES[0] == (path, st.st_mtime_ns, st.st_size):
            return _TITLES[1]
    except OSError:
        pass
    for attempt in (1, 2):
        if not os.path.exists(path):
            try:
                data = _get_json("/api/index/titles", timeout=60)
            except Exception as e:
                raise ResolverUnavailable(f"couldn't download Sefaria's title list: {e}") from e
            _write_json_atomic(path, data, ascii_only=True)
        try:
            with open(path, encoding="utf-8") as f:
                titles = json.load(f)["books"]
            if len(titles) >= _MIN_TITLES:
                st = os.stat(path)
                _TITLES[:] = [(path, st.st_mtime_ns, st.st_size), titles]
                return titles
        except (ValueError, KeyError, TypeError):
            pass
        os.remove(path)          # broken or too small: fetch it again, once
    raise ResolverUnavailable("Sefaria's title list is unusable after a fresh download")


def _title_index():
    """first-distinctive-word skeleton -> [titles], built once per process from
    _load_titles(). A failure raises (and is retried on the next call); it is never
    remembered as an empty index."""
    global _TITLE_INDEX
    if _TITLE_INDEX is not None:
        return _TITLE_INDEX
    titles = _load_titles()
    idx = {}
    for t in titles:
        if "<" in t or re.search(r"[-\u2010-\u2015]", t):
            continue  # markup / hyphenated titles can't resolve anyway
        words = _distinctive(_split_words(re.sub(r"\bon Torah, ", "on ", t)))
        if words:
            idx.setdefault(_skeleton(words[0]), []).append(t)
    _TITLE_INDEX = idx
    return idx


_RAMBAM_HEAD = re.compile(r"^(?:(?:Rambam|Maimonides|Mishneh Torah|Yad)\W+)?(?:Hil(?:chot|chos|khot|\.)?|Laws of)\s+", re.I)
_RAMBAM_TITLES = None


def _rambam_section_matches(head):
    """Sefaria's "Rambam, Hilchot X" titles whose X is the citation's X up to vowels
    (Nazirus = Nezirut, Mechusrei Kaparah = Mechussarei Kapparah): the consonants must
    agree word for word, first letters too. Loose, but only over this one family of
    titles, and every pick is still verified live and checked for ambiguity."""
    global _RAMBAM_TITLES
    m = _RAMBAM_HEAD.match(head)
    if not m:
        return []
    want = [_word_key(w) for w in _split_words(head[m.end():])]
    want = [w for w in want if w]
    if not want:
        return []
    if _RAMBAM_TITLES is None:
        _RAMBAM_TITLES = []
        for t in _load_titles():
            tm = re.match(r"^Rambam, Hilchot (.+)$", t)
            if tm and "<" not in t:
                _RAMBAM_TITLES.append(([_word_key(w) for w in _split_words(tm.group(1))], t))
    out = []
    for ws, t in _RAMBAM_TITLES:
        ws = [w for w in ws if w]
        if len(ws) == len(want) and all(
                a[:1] == b[:1] and _skeleton(a) == _skeleton(b) for a, b in zip(want, ws)):
            out.append(t)
    return out


def _vocab_matches(head):
    words = _distinctive(_split_words(head))
    if not words:
        return []
    keys = {_skeleton(words[0])}
    if words[0] in _RAMBAM:
        keys |= {_skeleton(w) for w in _RAMBAM}
    bg = _book_group(words[0])
    if bg:
        keys.add(_skeleton(bg))
    out = []
    for k in keys:
        for t in _title_index().get(k, []):
            _compare(len(words))
            if _keeps_all_words(head, t):
                out.append(t)
    if not out:          # the loose match is a fallback: "Keilim" strictly = Kelim, not also Kilayim
        out = _rambam_section_matches(head)
    return out


_CORPUS_WORDS = {"mishnah", "tosefta", "jerusalem", "talmud", "bavli", "yerushalmi", "mishneh", "torah",
                 "rambam", "midrash", "rabbah", "shulchan", "arukh"}


def _alias_picks_a_part(head, alias, url):
    """True when `alias` (a title matched by spelling) belongs to a work whose real title
    is the alias plus more words the citation doesn't have: Sefaria files "Tosefta Keilim"
    under Tosefta Kelim *Kamma*, though Kelim has three parts (Kamma, Metzia, Batra)."""
    path = urllib.parse.unquote(url.split("sefaria.org/", 1)[-1])
    title = re.split(r"\.(?=\d)", path, maxsplit=1)[0].replace("_", " ")
    tw = _distinctive(_split_words(title))
    aw = _distinctive(_split_words(alias))
    hw = _distinctive(_split_words(head))
    if not aw or not all(_matches_any(a, tw) for a in aw):
        return False          # a different name altogether (an English title): not this case
    # a corpus name is not a part ("Keilim" -> *Mishnah* Kelim, "Middos" -> Mishnah Middot)
    extra = [w for w in tw if not _matches_any(w, aw) and not _matches_any(w, hw)
             and w not in _CORPUS_WORDS]
    return bool(extra)


_PART_TITLE = re.compile(r"^(?P<base>.+?), (?P<kind>Part|Maamar|Ma'amar|Gate|Sha'?ar|Volume|Treatise) "
                         r"(?P<n>[0-9]+|[IVX]+)$")
_PART_INDEX = None


def _roman(n):
    return {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII", 9: "IX", 10: "X"}.get(n)


def _part_titles(head, n):
    """Titles of part `n` of a book split into numbered parts ("Moreh Nevukhim, Part 3",
    "Nefesh HaChayim, Gate I") whose book name is the citation's `head` up to spelling.
    Writers cite these as plain numbers: "Moreh Nevuchim 3:53:2" is Part 3, 53:2."""
    global _PART_INDEX
    if _PART_INDEX is None:
        _PART_INDEX = {}
        for t in _load_titles():
            m = _PART_TITLE.match(t)
            if m and "<" not in t:
                _PART_INDEX.setdefault(m.group("n"), []).append((m.group("base"), t))
    out = []
    for key in {str(n), _roman(n)} - {None}:
        for base, t in _PART_INDEX.get(key, []):
            if _keeps_all_words(head, base):
                out.append(t)
    return out


def _resolve_via_vocabulary(cands, polite):
    """For each head+locator candidate, find titles in Sefaria's list that are the
    same name up to spelling/casing. Accept only if every such title that
    resolves lands on the same ref (two different works -> ambiguous -> skip)."""
    for cand in cands:
        m = re.match(r"^(?P<head>.*?[A-Za-z])\s+(?P<nums>\d[\d:,.\s\-ab]*)$", cand)
        if not m or re.search(r"\d", m.group("head")) or _SUBLOCATOR_TAIL.search(m.group("head")):
            continue
        head, nums = m.group("head"), m.group("nums").strip()
        titles = [(t, nums, False) for t in _vocab_matches(head)[:8]]
        pm = re.match(r"^(\d+)[:.](\d+[ab]?(?:[:.]\d+)?)$", nums)
        if pm:                       # "Moreh Nevuchim 3:53:2" -> "Moreh Nevukhim, Part 3" + "53:2"
            # (the part's numeral comes from the writer's own first number, so it isn't one
            # Sefaria filled in: _adds_part_numeral doesn't apply)
            titles += [(t, pm.group(2).replace(".", ":"), True)
                       for t in _part_titles(head, int(pm.group(1)))[:4]]
        if not titles:
            continue
        _note("titles", f"Sefaria's title list has the same name as {head!r}: "
              f"{', '.join(t for t, _, _ in titles[:4])}", titles=[t for t, _, _ in titles])
        hits = {}
        for t, tnums, from_part in titles:
            try:
                url = _name(f"{t} {tnums}")
            except Exception as e:
                raise ResolverUnavailable(str(e)) from e
            if url and _alias_picks_a_part(head, t, url):
                _note("rejected", f"{t!r} -> {_short(url)}: rejected, the title {t!r} stands for a "
                      f"part the citation doesn't name", reason="alias picks a part")
                continue
            if url and (from_part or not _adds_part_numeral(head, url)):
                hits[url] = t
        if len(hits) == 1:
            url = next(iter(hits))
            _note("matched", f"{head!r} = {hits[url]!r} in Sefaria's title list -> {_short(url)}",
                  via="title list", title=hits[url])
            return url
        if len(hits) > 1:
            _note("ambiguous", f"{head!r} names more than one work: "
                  f"{', '.join(_short(u) for u in hits)}", refs=list(hits))
        # >1 distinct refs: genuinely ambiguous name, leave it
    return None


_SECTION_NAMES = re.compile(r"Orach_Ch|Yoreh_De|Even_HaEzer|Choshen_Mishpat", re.I)
_SECTION_IN_TEXT = re.compile(
    r"\b(O\.?\s?C[h.]?|O\"[CH]|OC|OH|Or(?:ach|ah)?\s*Ch?a[iy]+m|Y\.?\s?D|Yo?\"D|YD|Yoreh|"
    r"E\.?\s?H|E\"H|EH|Even|Ev\.?\s?H|C\.?\s?M|Ch?\"M|CM|Choshen|Hoshen)\b", re.I)


# Jastrow's form: a Roman chapter, a comma, a verse ("to II, 15", "to Ps. CXVIII, 20"); not
# "on II Samuel 8:4" or "Biur Halachah to 553:2" (laid out by the Shulchan Arukh's numbers)
_G = "[\"”״']"                                       # gershayim or geresh, however typed
_HE_AMUD = re.compile(r"(?<![\u05d0-\u05ea])ע" + _G + "[אב](?![\u05d0-\u05ea])")
_HE_PEREK = re.compile(r"(?<![\u05d0-\u05ea])פ[\u05d0-\u05ea]?" + _G + "[\u05d0-\u05ea](?![\u05d0-\u05ea])")
_HE_MISHNAH = re.compile(r"(?<![\u05d0-\u05ea])מ[\u05d0-\u05ea]?" + _G + "[\u05d0-\u05ea](?![\u05d0-\u05ea])")
# the four sections named in Hebrew, written out or abbreviated, with a prefix letter or two
# ("בחו"מ", "וביו"ד"): Sefaria reads "שולחן ערוך, אורח חיים, סימן רע\"א" right, and the citation
# names the section (2026-12-13: Hebrew Wikipedia's template, all 465 refused before)
_HE_SECTION = re.compile(r"(?<![\u05d0-\u05ea])[בוהלמש]{0,2}(?:או" + _G + r"ח|אורח\s+חיים|יו" + _G + r"ד|יורה\s+דעה|"
                         r"אה" + _G + r"ע|אבן\s+העזר|חו" + _G + r"מ|חושן\s+משפט)(?![\u05d0-\u05ea])")
_TO_VERSE = re.compile(r"\b(?:to|on)\s+(?:[A-Z][a-z]{0,4}\.\s+)?[IVXLC]+,\s*\d")
# midrashim Sefaria lays out by the verse they comment on: the verse numbers fit as they are
_BY_VERSE = re.compile(r"^(?:Kohelet_Rabbah|Shir_HaShirim_Rabbah)\b")


def _names_a_section(text):
    from .rules import SECTION_SPELLING_RE
    return bool(_SECTION_IN_TEXT.search(text) or SECTION_SPELLING_RE.search(text) or _HE_SECTION.search(text))


_RESPONSA_NAMES = None


def _has_responsa(author):
    """Does Sefaria have responsa by `author` ("Responsa Chatam Sofer", "Teshuvot ...")? Then
    "Chatam Sofer OC 100" may mean the responsa, not his notes on the Shulchan Arukh."""
    global _RESPONSA_NAMES
    if _RESPONSA_NAMES is None:
        _RESPONSA_NAMES = []
        for t in _load_titles():
            mm = re.match(r"^(?:Responsa|Teshuvot|Shut|She'elot u'Teshuvot)\s+(.+?)(?:,.*)?$", t)
            if mm:
                _RESPONSA_NAMES.append(mm.group(1))
    return any(_keeps_all_words(author, n) for n in _RESPONSA_NAMES)


def _oc_by_range(citation, title):
    """The section isn't named, but the siman decides it: past 427 only Orach Chayim has one
    (rules.OC_ONLY). True when the answer is that section and the citation's first number fits."""
    from .rules import OC_ONLY, _SA_WORK
    if not re.search(r"Orach_Ch", title) or not _SA_WORK.match(citation):
        return False
    m = re.search(r"\d+", citation)
    return bool(m) and int(m.group(0)) in OC_ONLY


def _guess_reason(citation, url):
    """Sefaria (or one of its alt titles) filled in something the citation never
    said. Reject such results; choosing is guessing.
      - a Talmud amud: "Brakhot 11:13" -> Berakhot 11a:13, "Megilla 9:22" -> 9a:22
        (the citation has no a/b at all, the result has one)
      - a Shulchan Arukh section: "Kaf HaHayim 92:8" -> the Orach Chayim volume,
        though Kaf HaChayim also covers Yoreh De'ah (the citation names no section)"""
    path = urllib.parse.unquote(url.split("sefaria.org/", 1)[-1])
    if (re.search(r"\.\d+[ab](?:[.\-]|$)", path) and not re.search(r"\d\s*[ab]\b|\bdaf\b|\bamud\b", citation, re.I)
            and not _HE_AMUD.search(citation)):
        return "it picks a side of the Talmud page (a or b) the citation doesn't give"
    title = path.split(".")[0]
    if _SECTION_NAMES.search(title) and not _names_a_section(citation) and not _oc_by_range(citation, title):
        return "it picks a section of the Shulchan Arukh the citation doesn't name"
    # "Ruth R. to II, 15", "Midr. Till. to Ps. CXVIII, 20": the numbers are the verse the
    # midrash comments on, not its own section; only a work laid out by that verse ("X on Y")
    # can take them as they are.
    # Hebrew structure marks the answer must agree with (Sefaria reads some Hebrew as written into
    # nonsense: "בר׳ כ״ד ע״ב", Berakhot 24b, came back Genesis 24:72 - the amud mark as a number;
    # "בר׳ פ״ט מ״ב", Mishnah Berakhot 9:2, came back Genesis 9:42)
    if _HE_AMUD.search(citation) and not re.search(r"\.\d+[ab]", path) and not title.startswith("Jerusalem_Talmud"):
        return "the citation gives a Talmud page side (ע״א/ע״ב), the answer isn't a Talmud page"
    if _HE_PEREK.search(citation) and _HE_MISHNAH.search(citation) and not re.match(
            r"^(?:Mishnah_|Tosefta_|Jerusalem_Talmud_)", title):
        return "the citation gives a chapter and mishnah (פ״…מ״…), the answer isn't a Mishnah"
    if _TO_VERSE.search(citation) and "_on_" not in title and not _BY_VERSE.match(title):
        return "its numbers are the verse the work comments on, not the work's own"
    m = re.match(r"^(.+?)_on_Shulchan_Arukh", title)
    if m and not re.search(r"\bon\b|\bto\b|\bgloss|\bcomment", citation, re.I) and _has_responsa(m.group(1).replace("_", " ")):
        return "the author's responsa are numbered by the same sections; the citation doesn't say which"
    return None


def _guessed_something(citation, url):
    """True if the result fills in something the citation never said (see _guess_reason)."""
    return _guess_reason(citation, url) is not None


# --------------------------------------------------------------------------
# Checks against the text's structure on Sefaria (2026-12-08, from the mislink review): an answer
# Sefaria accepts as a reference may still point where there is no text, or at one part of a work
# with two parts numbered alike. Sefaria's /api/shape (how many segments each section holds) and
# the index's schema decide; both are asked once per work. Pure functions take the fetched data,
# so they are tested offline; _structure_reason fetches it.

_CHAPTER_WORD = re.compile(r"\b(?:chapter|chap\.|ch\.|perek|pereq)\s*\d", re.I)
# a numbered later part ("Part II", "Likutei Moharan Tinyana"): the unnamed default is part I
_NUMBERED_PART = re.compile(r"^(?:Part|Volume|Vol\.|Chelek|Helek|Book)\s+(?:[IVX]+|\d+)$|\bTin(?:y)?ana\b", re.I)
# a citation that names a later part: "Likutei Moharan II:25", "Part 2", "Tinyana 7"
_LATER_PART = re.compile(r"(?<![A-Za-z])(?:II|III|IV)(?![A-Za-z])|\btin(?:y)?ana\b|"
                         r"\b(?:part|vol(?:ume)?|chelek|helek)\.?\s*(?:[2-9]|ii|iii|iv|bet|beis)\b", re.I)


def _url_title_sections(url):
    """'https://www.sefaria.org/Berakhot.11a.13-14' -> ('Berakhot', ['11a', '13'])
    (the start of a range only)."""
    path = urllib.parse.unquote(url.split("sefaria.org/", 1)[-1]).split("?", 1)[0]
    parts = re.split(r"\.(?=\d)", path, maxsplit=1)
    title = parts[0]
    secs = parts[1].split("-", 1)[0].split(".") if len(parts) > 1 else []
    return title, [s for s in secs if s]


_PAREN_DAF = re.compile(r"^(?P<pre>[A-Za-z][A-Za-z'.,\s]*?)\s*\(\s*(?P<daf>\d+)(?P<side>[ab])\s*\)\s*$")


def _named_side(citation, url):
    """A clean "<work> (<daf><side>)" that Sefaria read, as written, as the whole daf or a range
    ("Shabbat (23a)" -> Shabbat.23, "Sanhedrin (59b)" -> Sanhedrin.59b-60a; 2026-12-28, #162-#164):
    (the spelling to ask, the URL it must give) for the side the citation names, only when
    Sefaria's answer contains that side; else None. Never the range's other end: the answer is
    narrowed to the side named, and only if Sefaria then gives that side of the same work."""
    m = _PAREN_DAF.match(citation.strip())
    if not m:
        return None
    path = urllib.parse.unquote(url.split("sefaria.org/", 1)[-1]).split("?", 1)[0]
    parts = re.split(r"\.(?=\d)", path, maxsplit=1)
    if len(parts) != 2:
        return None
    title, secs = parts
    daf, side = int(m.group("daf")), m.group("side")
    named = 2 * daf + (side == "b")

    def amud(s):                                 # "23a" -> 46, "23b" -> 47; anything else None
        a = re.fullmatch(r"(\d+)([ab])", s)
        return 2 * int(a.group(1)) + (a.group(2) == "b") if a else None
    if re.fullmatch(r"\d+", secs):              # the whole daf: both sides
        lo = hi = None
        if int(secs) == daf:
            lo, hi = named - (side == "b"), named + (side == "a")
    elif "-" in secs:                            # a range of amudim, no deeper level
        a, b = secs.split("-", 1)
        lo, hi = amud(a), amud(b)
    else:                                        # already one side, or deeper than a daf
        return None
    if lo is None or hi is None or not lo <= named <= hi:
        return None
    return f"{m.group('pre').strip(' ,.')} {daf}{side}", f"{BASE}/{title}.{daf}{side}"


def _no_text_reason(url, shape, talmud=False):
    """Why `url` points where `shape` (one entry of /api/shape) has no text, or None.
    talmud: the first number is a daf (shape counts amudim: 1a, 1b, 2a, ...)."""
    _, secs = _url_title_sections(url)
    if not secs or not isinstance(shape, dict) or shape.get("isComplex"):
        return None
    cur = shape.get("chapters")
    if cur is None:
        return None
    first = secs[0]
    m = re.fullmatch(r"(\d+)([ab]?)", first)
    if not m:
        return None
    if talmud or m.group(2):
        if not isinstance(cur, list):
            return None
        daf = int(m.group(1))
        amudim = [2 * daf - 2 + (m.group(2) == "b")] if m.group(2) else [2 * daf - 2, 2 * daf - 1]
        if daf < 1 or all(i >= len(cur) or not cur[i] for i in amudim):
            return f"Sefaria has no text at daf {first}"
        if len(amudim) > 1:
            return None         # a whole daf: the segment numbers below belong to one amud
        cur = cur[amudim[0]]
        shown, rest = [first], secs[1:]
    else:
        shown, rest = [], secs
    for s in rest:
        if not s.isdigit():
            return None
        n = int(s)
        shown.append(s)
        if isinstance(cur, list):
            if n < 1 or n > len(cur) or not cur[n - 1]:
                return f"Sefaria has no text at {':'.join(shown)}"
            cur = cur[n - 1]
        elif isinstance(cur, int):
            if n < 1 or n > cur:
                return f"Sefaria has no text at {':'.join(shown)}"
            cur = None
        else:
            return None
    return None


def _part_reason(citation, url, schema, sibling_shape=lambda name: None, default_length=None):
    """The answer is a work's unnamed default part, but another part numbered the same way, and
    at least as large (as many sections), has the same place: "Chaye Adam 67:8"
    (Chayei Adam has 69 klalim, its Shabbat and Festivals 155, with a 67:8 too; a Shabbat page
    meant that one). A smaller part (Pesikta Rabbati's Supplement A: 4 sections against 47;
    Sippurei Maasiyot's Additional Tales: 7 against 13) or a part that lacks the place leaves the
    default as the work. A later part that is only
    numbered (Likutei Moharan, Part II) leaves the default as part I, unless the citation names
    the later part ("II:25").
    sibling_shape(name): that part's /api/shape entry, or None if unknown (then it doesn't count)."""
    if not isinstance(schema, dict):
        return None
    nodes = schema.get("nodes") or []
    default = next((n for n in nodes if n.get("default")), None)
    if not default:
        return None

    def name(n):
        return next((t["text"] for t in n.get("titles", []) if t.get("primary") and t.get("lang") == "en"),
                    n.get("key", ""))
    alike = [n for n in nodes if n is not default and n.get("depth") == default.get("depth")
             and n.get("addressTypes") == default.get("addressTypes")]
    named = [name(n) for n in alike if name(n) and not _NUMBERED_PART.search(name(n))]

    def has_place(nm):
        sh = sibling_shape(nm)
        if not isinstance(sh, dict) or _no_text_reason(url, sh) is not None:
            return False
        n = sh.get("length")
        return not default_length or (isinstance(n, int) and n >= default_length)
    named = [nm for nm in named if has_place(nm)]
    if named:
        return (f"the work has another part numbered the same way ({named[0]}); "
                f"the citation doesn't say which")
    numbered = [name(n) for n in alike]
    if numbered and _LATER_PART.search(re.split(r"\d", citation, maxsplit=1)[0] + " "):
        return f"the citation names a later part ({numbered[0]}); the answer is the first"
    return None


def _chapter_daf_reason(citation, schema):
    """"Yoma Chapter 2" read as daf 2: the Talmud is numbered by daf, the citation gives a
    chapter (the writer meant the Mishnah's or the Gemara's chapter)."""
    if (isinstance(schema, dict) and (schema.get("addressTypes") or [None])[0] == "Talmud"
            and _CHAPTER_WORD.search(citation)
            and not re.search(r"\d\s*[ab]\b|\bdaf\b|\bamud\b", citation, re.I)):
        return "the Talmud is numbered by daf, and the citation gives a chapter"
    return None


def _fetch_or_none(path, polite=0.2):
    """_get_json, but an answer Sefaria refuses (4xx, or a 500 while it otherwise answers) is
    None: the structure check then has nothing to say. An outage raises ResolverUnavailable."""
    try:
        d = _get_json(path)
    except urllib.error.HTTPError as e:
        if 400 <= e.code < 500 or (e.code == 500 and _sefaria_up()):
            return None
        raise ResolverUnavailable(str(e)) from e
    except Exception as e:
        raise ResolverUnavailable(str(e)) from e
    return None if isinstance(d, dict) and d.get("error") else d


def _structure_reason(citation, url, polite=0.2):
    """Why the answer's place in the text's structure is wrong (see above), or None."""
    title, secs = _url_title_sections(url)
    if not secs:
        return None
    shape = _fetch_or_none("/api/shape/" + urllib.parse.quote(title, safe=",_'"), polite)
    shape = shape[0] if isinstance(shape, list) and shape else None
    if not isinstance(shape, dict):
        return None
    schema = None
    book = shape.get("book")
    if book and book == shape.get("title"):          # the whole work, or its default part
        raw = _fetch_or_none("/api/v2/raw/index/" + urllib.parse.quote(book.replace(" ", "_"), safe=",_'"), polite)
        schema = raw.get("schema") if isinstance(raw, dict) else None
    talmud = isinstance(schema, dict) and (schema.get("addressTypes") or [None])[0] == "Talmud"

    def sibling_shape(name):
        sh = _fetch_or_none("/api/shape/" + urllib.parse.quote(f"{book}, {name}".replace(" ", "_"), safe=",_'"),
                            polite)
        return sh[0] if isinstance(sh, list) and sh and isinstance(sh[0], dict) else None
    why = _chapter_daf_reason(citation, schema) or _part_reason(citation, url, schema, sibling_shape,
                                                                  shape.get("length"))
    if why:
        return why
    why = _no_text_reason(url, shape, talmud=talmud)
    # The shape is a screen: some works number segments straight through a book (the Zohar's
    # paragraphs), so its per-chapter counts don't fit. Sefaria's text API has the last word.
    if why and _has_text(url, polite):
        return None
    return why


def _has_text(url, polite=0.2):
    """Does Sefaria's text API return text for the answer's reference? Remembered in the memo
    as a yes/no only (the full answer is large). An outage raises ResolverUnavailable."""
    global _API_MEMO_DIRTY
    ref = urllib.parse.unquote(url.split("sefaria.org/", 1)[-1]).split("?", 1)[0]
    path = "/api/v3/texts/" + urllib.parse.quote(ref, safe=",_'.:-") + "?return_format=text_only"
    key = path + "#has_text"
    _spend()
    memo = _api_memo()
    if memo is not None and key in memo:
        return memo[key]
    req = urllib.request.Request(BASE + path, headers={"User-Agent": USER_AGENT})
    try:
        d = json.loads(_urlopen(req, timeout=30))
    except urllib.error.HTTPError as e:
        if 400 <= e.code < 500:
            try:
                d = json.loads(e.read())
            except ValueError:
                d = {"error": f"HTTP {e.code}"}
        elif e.code == 500 and _sefaria_up():
            d = {"error": "HTTP 500"}
        else:
            raise ResolverUnavailable(str(e)) from e
    except Exception as e:
        raise ResolverUnavailable(str(e)) from e
    # only Sefaria's own "We have no text for ..." counts; any other error leaves the answer be
    ok = not (isinstance(d, dict) and "no text" in str(d.get("error", "")).lower())
    if memo is not None:
        memo[key] = ok
        _API_MEMO_DIRTY = True
    return ok


CONVENTIONS = ("common", "strict")

_BARE_SECTION = re.compile(
    r"^\s*(?:O\.?\s?C[h.]?|O\"[CH]|OC|OH|Or(?:ach|ah)?\s*Ch?a[iy]+m|Y\.?\s?D\.?|Yo?\"D|YD|Yoreh\s+De'?ah|"
    r"E\.?\s?H\.?|E\"H|EH|Even\s+Ha-?\s?Ezer|C\.?\s?M\.?|Ch?\"M|CM|Choshen\s+Mishpat)\b", re.I)


def _bare_section(citation):
    from .rules import SECTION_SPELLING_RE
    return bool(_BARE_SECTION.match(citation)) or bool(
        re.match(r"^\s*(?:" + SECTION_SPELLING_RE.pattern + ")", citation, re.I)) or bool(
        re.match(r"^\s*(?:" + _HE_SECTION.pattern + ")", citation))


def _convention_used(citation, url):
    """Which ambiguity convention (if any) a result depends on. Sefaria's own
    aliases and Ref() behavior answer these the "common" way; "strict" mode
    declines them. Measured on ~19k web-mined citations (docs/notes/HANDOFF.md):
      bare_section   "YD 289" -> Shulchan Arukh (87% of writers meant that; 13% a
                     different work on that section)
      mishnah        "Kilayim 9:3" -> Mishnah (some meant the Yerushalmi or the
                     Mishneh Torah section of the same name)
      short_alias    "Ber 9" -> Berakhot via a 2-3 letter alias (writers also use
                     "Ber." for Bereshit)
    """
    path = urllib.parse.unquote(url.split("sefaria.org/", 1)[-1])
    if _bare_section(citation) and path.startswith("Shulchan_Arukh"):
        return "bare_section"
    if path.startswith("Mishnah_") and not re.search(r"mishn|\bM\.\s", citation, re.I):
        return "mishnah"
    work = re.split(r"\s*\(?\d", citation.strip(), maxsplit=1)[0]
    tokens = re.findall(r"[A-Za-z]+", work)
    if len(tokens) == 1 and len(tokens[0]) <= 3 and '"' not in work:
        return "short_alias"
    return None


class NotCached(Exception):
    """online=False and the citation isn't in the cache: no answer, and none is saved."""


def resolve(citation, cache=None, online=True, polite=0.2, conventions="common", linker_fallback=None):
    """Return a Sefaria URL for `citation`, or None.

    conventions: "common" (default) follows Sefaria's own conventions for three
    ambiguous patterns; "strict" leaves them unlinked (see _convention_used).
    The cache holds the common answer (citation -> url, None for a known
    miss); strict mode is applied on top, so one cache serves both.

    linker_fallback: off (None, the default). True, or a cutoff such as 0.99, asks Sefaria's
    linker about a citation citenorm leaves unlinked, and takes its answer when citenorm's
    checks pass and the calibrated confidence reaches the cutoff (True: 0.99). This gives up
    "never mislinked" at a measured rate (docs/EVALUATION.md); see citenorm/linker.py. Not
    with conventions="strict" (the linker follows Sefaria's conventions).

    Raises ResolverUnavailable if Sefaria or its title list couldn't be reached;
    nothing is cached then, so the citation is tried again next time.

    online=False answers from the cache only and never asks Sefaria; a citation not in the
    cache raises NotCached (it is not taken, or saved, as "no link")."""
    return resolve_info(citation, cache=cache, online=online, polite=polite, conventions=conventions,
                        linker_fallback=linker_fallback)["url"]


def resolve_info(citation, cache=None, online=True, polite=0.2, conventions="common", linker_fallback=None):
    """As resolve(), with where the answer came from: {"url", "via": "citenorm", "linker" or None,
    "confidence": the linker's calibrated confidence when it answered, else None}."""
    from . import linker
    if conventions not in CONVENTIONS:
        raise ValueError(f"conventions must be one of {CONVENTIONS}")
    cutoff = linker.cutoff_of(linker_fallback)
    if cutoff is not None and conventions == "strict":
        raise ValueError("linker_fallback can't be used with conventions='strict': the linker follows "
                         "Sefaria's conventions")
    url = _resolve_common(citation, cache=cache, online=online, polite=polite)
    conv = _convention_used(citation.strip(), url) if url else None
    if conv and conventions == "strict":
        _note("convention", f"{_short(url)} relies on a convention ({conv}); strict mode leaves it unlinked",
              convention=conv)
        return {"url": None, "via": None, "confidence": None}
    if conv:
        _note("convention", f"this reading follows Sefaria's convention ({conv}); "
              f"--conventions strict would leave it unlinked", convention=conv)
    if url or cutoff is None:
        return {"url": url, "via": "citenorm" if url else None, "confidence": None}
    ev = _linker_answer(citation, cache=cache, online=online, polite=polite)
    lurl, why = linker.decide(ev, cutoff)
    if lurl:
        _note("linker", f"Sefaria's linker reads it as {_short(lurl)} (one reading, confidence "
              f"{ev['confidence']:.3f}, at least {cutoff:g}): taken; the linker fallback can link "
              f"wrongly at a measured rate", via="linker", confidence=ev["confidence"])
        return {"url": lurl, "via": "linker", "confidence": ev["confidence"]}
    _note("linker", (f"Sefaria's linker reads it as {_short(ev['url'])}: not taken, {why}" if ev.get("url")
                     else f"linker fallback: {why}"), via="linker", reason=why,
          confidence=ev.get("confidence"))
    return {"url": None, "via": None, "confidence": None}


def _linker_answer(citation, cache=None, online=True, polite=0.2):
    """linker.evaluate() for the citation, through the cache (a key of its own)."""
    from . import linker
    citation = citation.strip()
    key = linker.CACHE_PREFIX + citation
    if cache is not None and key in cache:
        return cache.get(key)
    if not online:
        raise NotCached(citation)
    token, pace = _SPENT.set([0, 0]), _POLITE.set(polite or 0)
    try:
        ev = linker.evaluate(citation, polite)
    except _OverBudget as e:
        ev = {"url": None, "ref": None, "confidence": None, "checks": {}, "found": True,
              "refused": f"stopped after {_budget_text(e)}"}
    finally:
        _SPENT.reset(token)
        _POLITE.reset(pace)
    if cache is not None:
        cache.set(key, ev)
    return ev


def explain(citation, conventions="common", polite=0.2, linker_fallback=None):
    """Resolve `citation` without the cache and return what happened:
    {"citation", "url", "outcome", "steps": [{"step", "text", ...}, ...]}.
    outcome: "linked", "unlinked" or "unavailable" (Sefaria couldn't be reached)."""
    steps = []
    token = _TRACE.set(steps)
    try:
        url = resolve(citation, cache=None, polite=polite, conventions=conventions,
                      linker_fallback=linker_fallback)
        outcome = "linked" if url else "unlinked"
    except ResolverUnavailable as e:
        url, outcome = None, "unavailable"
        steps.append({"step": "error", "text": f"Sefaria couldn't be reached: {e}"})
    finally:
        _TRACE.reset(token)
    seen, uniq = set(), []          # the same suggestion comes back for each spelling tried
    for st in steps:
        if st["text"] not in seen:
            seen.add(st["text"])
            uniq.append(st)
    steps = uniq
    if outcome == "unlinked" and not any(st["step"] in ("rejected", "ambiguous", "convention", "linker")
                                         for st in steps):
        steps.append({"step": "none", "text": "no spelling or suggestion is a Sefaria reference with the same meaning"})
    return {"citation": citation.strip(), "url": url, "outcome": outcome, "steps": steps}


def _resolve_common(citation, cache=None, online=True, polite=0.2):
    citation = citation.strip()
    if cache is not None and citation in cache:
        _note("cache", "answer from the cache")
        return cache.get(citation)
    if not online:
        raise NotCached(citation)
    token, pace = _SPENT.set([0, 0]), _POLITE.set(polite or 0)
    try:
        url = _search(citation, polite)
    except _OverBudget as e:
        _note("budget", f"stopped after {_budget_text(e)} for this citation; "
              f"left unlinked", reason="request budget" if "requests" in _budget_text(e) else "comparison budget")
        url = None
    finally:
        _SPENT.reset(token)
        _POLITE.reset(pace)
    if cache is not None:
        cache.set(citation, url)
    return url


def _search(citation, polite):
    """The spellings, Sefaria's suggestions, the title list, then the checks: the URL or None."""
    url = None
    cands = rules.candidates(citation)
    _note("candidates", f"{len(cands)} spellings to try", candidates=cands)
    for cand in cands:
        try:
            url = _name(cand)
        except Exception as e:
            raise ResolverUnavailable(str(e)) from e
        if url:
            _note("matched", f"{cand!r} is a Sefaria reference -> {_short(url)}", via="spelling",
                  candidate=cand)
            break
        _note("tried", f"{cand!r}: not a reference", candidate=cand)
    if url and cand == cands[0]:
        side = _named_side(citation, url)
        if side:
            try:
                narrow = _name(side[0])
            except Exception as e:
                raise ResolverUnavailable(str(e)) from e
            if narrow and urllib.parse.unquote(narrow) == side[1]:
                _note("narrowed", f"{_short(url)} holds the side the citation names: {_short(narrow)}",
                      candidate=side[0])
                url = narrow
    if not url:
        url = _resolve_via_canonicalization(cands, polite)
    if not url:
        url = _resolve_bare_via_canonicalization(cands, citation, polite)
    if not url:
        url = _resolve_via_vocabulary(cands, polite)
    if url and _hilchot_is_ambiguous(citation, url):
        _note("rejected", f"{_short(url)}: rejected, another work in Sefaria has the same 'Hilchot' name",
              reason="ambiguous Hilchot")
        url = None
    why = _guess_reason(citation, url) if url else None
    if url and not why:
        why = _structure_reason(citation, url, polite)
    if why:
        _note("rejected", f"{_short(url)}: rejected, {why}", reason=why)
        url = None
    return url

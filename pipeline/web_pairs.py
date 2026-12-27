#!/usr/bin/env python3
"""Mine labeled (raw citation -> Sefaria ref) test pairs from the web, for free.

When a writer hyperlinks a citation to Sefaria, the anchor text is the citation
as a human wrote it ("Berachos 5a", "S\"A O\"C 271:1") and the href is the
correct ref (sefaria.org/Berakhot.5a). No LLM or hand labeling needed.

Sources (all CC BY-SA, bulk/API access only, no crawling):
  miyodeya   Judaism Stack Exchange data dump (archive.org), Posts.xml bodies
  wikipedia  en/he Wikipedia articles that link to sefaria.org (MediaWiki API)

Steps (each resumable; raw files live in pipeline/web_pairs_raw/, gitignored):
  python3 web_pairs.py miyodeya     # dump -> web_pairs_raw/miyodeya_pairs.jsonl
  python3 web_pairs.py miyodeya_api  # posts since the dump, via SE API -> miyodeya_api_pairs.jsonl
  python3 web_pairs.py stackexchange hermeneutics christianity history
                                    # other SE dumps -> web_pairs_raw/se_<site>_pairs.jsonl
  python3 web_pairs.py wikipedia    # API  -> web_pairs_raw/wikipedia_<lang>_pairs.jsonl
  python3 web_pairs.py verify [N]   # dedup, filter, sample N per source, verify the
                                    # gold ref live -> data/web_pairs.json
  python3 web_pairs.py eval         # run the resolver on data/web_pairs.json, score it
                                    # with benchmark.classify (correct/coarser/finer/WRONG)

The 7z dump is read with py7zr (python3 -m venv /tmp/wpvenv && /tmp/wpvenv/bin/pip
install py7zr; run the miyodeya step with /tmp/wpvenv/bin/python).
"""
import collections
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# this folder (jsonio) and the repository (citenorm), however the script is started
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from jsonio import dump_atomic  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(HERE, "web_pairs_raw")
# `--out PATH` (or WEB_PAIRS_OUT) lets a full run write elsewhere without clobbering the committed
# sample: python3 pipeline/web_pairs.py eval --out pipeline/web_pairs_raw/web_pairs_full.json
OUT = os.environ.get("WEB_PAIRS_OUT", os.path.join(ROOT, "data", "web_pairs.json"))
NAME_CACHE = os.path.join(RAW, "name_cache.json")
UA = "sefaria-citation-normalizer/0.1 (research; github.com/esafern)"
SEED = 20261124

# ---------------------------------------------------------------- href -> ref

_NON_TEXT = {"sheets", "topics", "texts", "search", "static", "profile", "collections",
             "api", "util", "groups", "visualize", "explore", "calendars", "translations",
             "donate", "about", "login", "register", "settings", "notifications", "updates",
             "people", "community", "story_editor", "admin", "my", "add", "edit", "activity",
             "william-davidson-talmud", "daf-yomi", "parashat-hashavua", "jobs", "team"}


def href_to_tref(url):
    """'https://www.sefaria.org/Shulchan_Arukh%2C_Orach_Chayim.271.1?lang=bi'
    -> 'Shulchan Arukh, Orach Chayim.271.1' (or None for non-text pages)."""
    try:
        u = urllib.parse.urlparse(html.unescape(url.strip()))
    except ValueError:
        return None
    host = (u.netloc or "").lower().split(":")[0]
    if not re.fullmatch(r"(?:[\w-]+\.)*sefaria\.org(?:\.il)?", host):
        return None
    path = u.path
    for _ in range(3):  # Wikipedia links are often double-encoded (%252C -> %2C -> ,)
        nxt = urllib.parse.unquote(path)
        if nxt == path:
            break
        path = nxt
    path = path.strip("/")
    if not path or path.split("/")[0].lower() in _NON_TEXT or "." not in path and "/" in path:
        return None
    tref = path.split("/")[0].replace("_", " ").strip()
    if not re.search(r"[A-Za-z\u0590-\u05FF]", tref):
        return None
    return tref


# Sefaria's side panel: `with=` names a panel, not always a work
_WITH_PANELS = {"all", "commentary", "translations", "translation open", "lexicon", "navigation",
                "about", "commentary connectionslist", "talmud", "halakhah", "sheets", "notes",
                "topics", "web pages", "manuscripts", "quoting commentary", "related", "midrash",
                "mishnah", "tanakh", "targum", "kabbalah", "chasidut", "musar", "responsa",
                "connectionslist", "version open", "versions", "search", "tools"}


# Hebrew names of commentators, read as their Latin titles' words
_HE_NAMES = {'רש"י': "Rashi", 'רמב"ן': "Ramban", 'רמב"ם': "Rambam", 'רד"ק': "Radak",
             "תוספות": "Tosafot", 'תוס\'': "Tosafot", "ספורנו": "Sforno", 'מלבי"ם': "Malbim",
             "אבן עזרא": "Ibn Ezra", "מצודת דוד": "Metzudat David", "מצודות דוד": "Metzudat David",
             "מצודת ציון": "Metzudat Zion", 'רלב"ג': "Ralbag", "אור החיים": "Or HaChaim",
             "בעל הטורים": "Baal HaTurim", "אונקלוס": "Onkelos", 'ר"ן': "Ran", 'רשב"א': "Rashba",
             'ריטב"א': "Ritva", 'מהרש"א': "Maharsha", "משנה ברורה": "Mishnah Berurah"}


# names writers use for a commentary whose Sefaria title is another
_ALIASES = {"shach": "Siftei Kohen", "taz": "Turei Zahav", "maharsha": "Chidushei Agadot",
            "netziv": "Haamek Davar", "natziv": "Haamek Davar", "tos": "Tosafot",
            "rabbeinu shimshon": "Rash MiShantz", "bartenura": "Bartenura", "unqelus": "Onkelos"}


def _title_and_place(tref):
    """'Rashi on Genesis.42.24.1' -> ('Rashi on Genesis', '42.24.1'); 'Yoma.82a' -> ('Yoma', '82a')."""
    m = re.match(r"^(.+?)(?:[ .](\d[\w.:\-]*))?$", tref.strip())
    return (m.group(1).strip(), m.group(2) or "") if m else (tref.strip(), "")


def named_layer(raw, href):
    """The commentary a link opens beside its text, when the citation names it: (tref, how) with
    how "p2" (Sefaria's second panel: its own reference) or "with" (a panel by name: "<name> on
    <the link's ref>", which Sefaria must confirm); else (None, why). href_to_tref reads the path
    alone, so "Rashi on Bereshis 42:24" linked to Genesis.42.24?p2=Rashi_on_Genesis.42.24.1 was
    labeled Genesis 42:24 (audit 2026-12-27). The commentary's book must be the link's own:
    "Rashi on Bereshis 20:1" linked to Exodus.20.1 with Rashi beside it stays as it is (the
    writer's link is wrong)."""
    from citenorm.resolve import _distinctive, _split_words, _matches_any, _translit, _book_group
    tref = href_to_tref(href)
    if not tref:
        return None, "no ref"
    try:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(html.unescape(href.strip())).query)
    except ValueError:
        return None, "bad link"
    title, place = _title_and_place(tref)
    text = raw.replace("\u05f4", '"').replace("\u05f3", "'")
    text = re.sub(r"(?<=[A-Za-z])['\u2019]s\b", "", text)          # Rashi's -> Rashi
    text0 = text
    text += " " + " ".join(v for k, v in _HE_NAMES.items() if k in text)
    text += " " + " ".join(v for k, v in _ALIASES.items()
                           if re.search(r"\b" + k + r"\b", text, re.I))
    words = _distinctive(_split_words(text.replace('"', "").replace("\u201d", "")))
    base_words = _distinctive(_split_words(title))

    def said(name):
        # every word of the name but the book's ("Rashi on Genesis" is named by "Rashi"; "Shir
        # HaShirim" doesn't name Shir HaShirim Rabbah), each matched strictly, or by its
        # consonants when both words are long (Tosfos = Tosafot; Rosh is not Rashi)
        own = [c for c in _distinctive(_split_words(name)) if not _matches_any(c, base_words)]
        return bool(own) and all(_matches_any(c, words) or any(
            len(c) >= 5 and len(w) >= 5 and c[:1] == w[:1] and _translit(c) == _translit(w)
            for w in words) for c in own)

    def after_place(name):
        # "Bamidbar 13:23 and Rashi there", "Megillah 12a with Rashi": the text cites the place and
        # then the commentary on it, two citations in one; its label stays the place's (the
        # writer's link opened the commentary beside it). "Rashi on Bamidbar 13:23" names the
        # commentary first. Only where the place is in digits.
        d = re.search(r"\d", text0)
        if not d:
            return False
        own = [c for c in _distinctive(_split_words(name)) if not _matches_any(c, base_words)]
        first = None
        for m in re.finditer(r"[A-Za-z'\u2019\"]+", text0):
            ks = _distinctive(_split_words(m.group(0).replace('"', "")))
            ks += _distinctive(_split_words(_ALIASES.get(m.group(0).lower().strip("'"), "")))
            if any(_matches_any(c, ks) or any(len(c) >= 5 and len(k) >= 5 and c[:1] == k[:1]
                                              and _translit(c) == _translit(k) for k in ks) for c in own):
                first = m.start()
                break
        for k, v in _HE_NAMES.items():
            if k in text0 and any(_matches_any(c, _distinctive(_split_words(v))) for c in own):
                first = min(first, text0.index(k)) if first is not None else text0.index(k)
        return first is not None and first > d.start()

    def same_place(p2_place):
        # the commentary's place begins with the link's ("Rashi on Genesis.4.23.1" beside
        # Genesis.4.24 is the writer's slip, not the citation)
        a, b = [x for x in place.split(".") if x], [x for x in p2_place.split(".") if x]
        n = 1 if a and re.fullmatch(r"\d+[ab]", a[0]) else 2
        n = min(n, len(a), len(b))
        return a[:n] == b[:n]

    def same_book(base):
        # "Genesis", "Torah, Exodus", "Bamidbar" for Numbers, "Berakhot" on "Rif Berakhot",
        # "Murderer and the Preservation of Life" on "Mishneh Torah, Murderer ..."
        bw = _distinctive(_split_words(base))
        return bool(bw) and (all(_matches_any(c, base_words) for c in bw)
                             or all(_matches_any(c, bw) for c in base_words))
    # the book first: a text that names a book of Tanakh other than the link's ("Rashi on
    # Bereshis 20:1" linked to Exodus 20:1) keeps its label; its link is the writer's slip
    from citenorm.rules import BOOKS
    english = {e.lower() for _, e in BOOKS if " " not in e}

    def book(w):
        return _book_group(w) or (w if w in english else None)
    link_books = {book(c) for c in base_words} - {None}
    named_books = {book(w) for w in words} - {None}
    if link_books and named_books and not named_books & link_books:
        return None, "the text names another book"
    p2 = (q.get("p2") or [None])[0]
    if p2:
        p2 = urllib.parse.unquote(p2).replace("_", " ").strip()
        p2_title, p2_place = _title_and_place(p2)
        # "Rashi on Genesis", "Riva on Torah, Exodus", "Bekhor Shor, Genesis"; else a work of its
        # own beside the text ("Mishnah Berurah" beside Shulchan Arukh OC): its first number must
        # be the text's
        m = re.match(r"^(.+?)(?: on |, )(.+)$", p2_title)
        who, base = (m.group(1), m.group(2)) if m else (p2_title, None)
        if not said(who):
            return None, "p2 not named"
        if after_place(who):
            return None, "the place cited, then the commentary"
        if place and not same_place(p2_place):
            return None, "p2 at another place"
        if base is None:
            if not place or p2_place.split(".")[0] != place.split(".")[0]:
                return None, "p2 on another book"
        elif not same_book(base) and not same_book(base.split(", ")[-1]):
            return None, "p2 on another book"
        return p2, "p2"
    if " on " in title:            # the link already opens a commentary
        return None, "nothing named"
    for w in q.get("with", []):
        name = urllib.parse.unquote(w).replace("_", " ").strip()
        if name.lower() in _WITH_PANELS or not said(name):
            continue
        if after_place(name):
            return None, "the place cited, then the commentary"
        # the place at a level the commentary shares: a commentary numbers its own comments, so
        # Tosafot on Shabbat 116a:11 is not Tosafot on the Gemara's 11th segment, nor Siftei
        # Kohen on Yoreh De'ah 242:13 the Shach on se'if 13: the daf, the siman, else
        # chapter and verse (Rashi on Genesis 23:4)
        parts = [x for x in place.split(".") if x]
        if parts and re.fullmatch(r"\d+[ab]", parts[0]) or title.startswith(("Shulchan Arukh", "Tur")):
            parts = parts[:1]
        return f"{name} on {title}" + ("." + ".".join(parts[:2]) if parts else ""), "with"
    return None, "nothing named"


# ---------------------------------------------------------------- anchors

_STOP = {"here", "link", "see", "source", "sources", "sefaria", "ibid", "there", "also",
         "english", "hebrew", "translation", "text", "full", "page", "this", "that", "it",
         "click", "online", "available", "inside", "original", "commentary", "loc", "cit",
         "op", "id", "the", "a", "an", "of", "on", "in", "and", "at", "sic"}


def anchor_ok(a):
    """A usable citation anchor: names a work (not 'here', 'ibid 5b', '5a', a URL)."""
    if not a or len(a) < 3 or len(a) > 120 or "://" in a or a.lower().startswith("www."):
        return False
    # a word, or an abbreviation unit like S"A / O"C / M.B. / Shu"t
    words = re.findall(r"[A-Za-z\u0590-\u05FF]+(?:[\"'\u2019\u05F4.][A-Za-z\u0590-\u05FF]+)*", a)
    has_num = bool(re.search(r"\d", a))
    return any(w.lower() not in _STOP and (len(w) >= 3 or not w.isalpha()
                                           or (has_num and len(w) == 2 and w.isupper()))
               for w in words)


_PAIRS = {"(": ")", "[": "]"}


def _closer_of_first(s):
    """The index of the bracket that closes s[0], or None."""
    depth = 0
    for i, ch in enumerate(s):
        if ch == s[0]:
            depth += 1
        elif ch == _PAIRS[s[0]]:
            depth -= 1
            if depth == 0:
                return i
    return None


def clean_anchor(a):
    """The link text, tags and edge punctuation off. A bracket at an edge goes only when its
    partner isn't in the text, or when the pair wraps the whole text: "Magen Avraham (4:20)"
    keeps its ")" (until 2026-12-27 it lost it, #123), "(Berakhot 5a)" loses both."""
    a = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", a)))
    while True:
        s = a.strip(" .,;:\u200f\u200e")
        if s and s[0] in _PAIRS and _closer_of_first(s) == len(s) - 1:
            s = s[1:-1]
        elif s and s[-1] in ")]" and s.count(s[-1]) > s.count({")": "(", "]": "["}[s[-1]]):
            s = s[:-1]
        elif s and s[0] in _PAIRS and s.count(s[0]) > s.count(_PAIRS[s[0]]):
            s = s[1:]
        if s == a:
            return s
        a = s


_GENERIC = {"mishna", "mishnah", "mishnayot", "gemara", "gemora", "talmud", "bavli", "verse",
            "pasuk", "posuk", "perek", "chapter", "daf", "amud", "ibid", "there", "siman",
            "seif", "halacha", "halakha", "halakhah", "se'if", "no", "number", "page", "see",
            "law", "laws", "rule", "and", "the", "of", "in", "on"}


def consistent(raw, tref):
    """Do the anchor and the href plausibly name the same place? The anchor must
    carry a number, every number in it must appear in the href's sections
    ('Yevamos 3b' -> Yevamot.3b.17 ok; 'Shabbat 105b' -> Joshua.24.31 no;
    'Mishna Brura 451:34' -> SA OC 451.4 no), and it must name something beyond
    generic words ('Mishna 2:10' needs context, so no)."""
    nums = re.findall(r"\d+[ab]?", raw)
    if not nums:
        return False
    sec = set(re.split(r"[.:\s,\-]+", tref.lower()))
    if not all(n.lower() in sec for n in nums):
        return False
    words = [w.lower() for w in re.findall(r"[A-Za-z]+(?:[\"'\u2019.][A-Za-z]+)*", raw)]
    return any(w not in _GENERIC and len(w) >= 2 and not re.fullmatch(r"[ab]", w) for w in words)


# ---------------------------------------------------------------- Mi Yodeya

_A = re.compile(r"<a\s[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", re.S | re.I)


# A Markdown link in a comment: [text](url "optional title")
_MD = re.compile(r"\[([^\]\n]{1,200})\]\((https?://[^)\s]*sefaria\.org[^)\s]*)(?:\s+\"[^\"]*\")?\)", re.I)


def mine_comments(site="judaism", source="miyodeya_comments"):
    """Comments in a Stack Exchange dump (Comments.xml). Their text is Markdown, so links are
    [text](url), not HTML. CC BY-SA like the posts; `where` points at the comment."""
    sitedir = os.path.join(RAW, site)
    path = os.path.join(sitedir, "Comments.xml")
    if not os.path.exists(path):
        import py7zr  # venv only; not needed once the file is extracted
        os.makedirs(sitedir, exist_ok=True)
        with py7zr.SevenZipFile(os.path.join(RAW, f"{site}.stackexchange.com.7z")) as z:
            z.extract(path=sitedir, targets=["Comments.xml"])
    out = open(os.path.join(RAW, f"{source}_pairs.jsonl"), "w", encoding="utf-8")
    n_comments = n_pairs = 0
    import xml.etree.ElementTree as ET
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag != "row":
            continue
        text = el.get("Text") or ""
        if "sefaria" in text:
            n_comments += 1
            for inner, href in _MD.findall(text):
                tref = href_to_tref(href)
                a = clean_anchor(inner)
                if tref and anchor_ok(a):
                    n_pairs += 1
                    out.write(json.dumps({"raw": a, "href": html.unescape(href), "tref": tref,
                                          "source": source,
                                          "where": f"https://{site}.stackexchange.com/posts/comments/{el.get('Id')}"},
                                         ensure_ascii=False) + "\n")
        el.clear()
    print(f"{source}: {n_comments} comments with sefaria links, {n_pairs} pairs")


def mine_stackexchange(site="judaism", source="miyodeya"):
    """Any Stack Exchange site dump: <site>.stackexchange.com.7z from archive.org."""
    dump = os.path.join(RAW, f"{site}.stackexchange.com.7z")
    sitedir = os.path.join(RAW, site)
    posts = os.path.join(sitedir, "Posts.xml")
    if site == "judaism" and os.path.exists(os.path.join(RAW, "Posts.xml")):
        posts = os.path.join(RAW, "Posts.xml")   # extracted before per-site dirs existed
    if not os.path.exists(posts):
        import py7zr  # venv only; not needed once the file is extracted
        os.makedirs(sitedir, exist_ok=True)
        with py7zr.SevenZipFile(dump) as z:
            z.extract(path=sitedir, targets=["Posts.xml"])
    out = open(os.path.join(RAW, f"{source}_pairs.jsonl"), "w")
    n_posts = n_pairs = 0
    import xml.etree.ElementTree as ET
    for _, el in ET.iterparse(posts, events=("end",)):
        if el.tag != "row":
            continue
        body = el.get("Body") or ""
        if "sefaria" in body:
            n_posts += 1
            for href, inner in _A.findall(body):
                tref = href_to_tref(href)
                a = clean_anchor(inner)
                if tref and anchor_ok(a):
                    n_pairs += 1
                    out.write(json.dumps({"raw": a, "href": html.unescape(href), "tref": tref,
                                          "source": source,
                                          "where": f"https://{site}.stackexchange.com/a/{el.get('Id')}"},
                                         ensure_ascii=False) + "\n")
        el.clear()
    print(f"{source}: {n_posts} posts with sefaria links, {n_pairs} pairs")


def mine_miyodeya_api(since=1712448000, suffix=""):
    """Mi Yodeya posts after the archive.org dump (2024-04), via the public SE API.
    No key: pages stop at 25, so slide the fromdate window instead of paging on.
    ~120 requests for 2024-04 -> 2026-11; well inside the 300/day keyless quota."""
    import gzip
    import urllib.error
    H = {"User-Agent": "curl/8.7.1 (sefaria-citation-normalizer research)", "Accept-Encoding": "gzip"}

    def fetch(params):
        q = urllib.parse.urlencode(params)
        for i in range(4):
            try:
                raw = urllib.request.urlopen(urllib.request.Request(
                    "https://api.stackexchange.com/2.3/posts?" + q, headers=H), timeout=60).read()
                return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
            except urllib.error.HTTPError as e:
                b = e.read()
                print("  HTTP", e.code, (gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b)[:160])
                time.sleep(30 * (i + 1))
        raise SystemExit("giving up")

    # a refresh (suffix) writes its own file, so it adds to the earlier pairs instead of
    # replacing them; verify() merges every *_pairs.jsonl and drops duplicates
    out = open(os.path.join(RAW, f"miyodeya_api{suffix}_pairs.jsonl"), "w")
    seen, total, n_pairs, last, quota = set(), 0, 0, since, None
    while True:
        for page in range(1, 26):
            d = fetch(dict(site="judaism", fromdate=since, filter="withbody", pagesize=100,
                           page=page, order="asc", sort="creation"))
            for p in d["items"]:
                if p["post_id"] in seen:
                    continue
                seen.add(p["post_id"])
                total += 1
                last = p["creation_date"]
                body = p.get("body", "")
                for href, inner in (_A.findall(body) if "sefaria" in body else []):
                    tref, a = href_to_tref(href), clean_anchor(inner)
                    if tref and anchor_ok(a):
                        n_pairs += 1
                        out.write(json.dumps({"raw": a, "href": html.unescape(href), "tref": tref,
                                              "source": "miyodeya_2024on",
                                              "where": f"https://judaism.stackexchange.com/a/{p['post_id']}"},
                                             ensure_ascii=False) + "\n")
            quota = d.get("quota_remaining")
            time.sleep(max(2.0, d.get("backoff", 0)))
            if not d.get("has_more"):
                break
        # an answer without quota_remaining (an error body) stops the run rather than crashing it
        if not d.get("has_more") or quota is None or quota < 30:
            break
        since = last
    print(f"miyodeya_2024on: {total} posts, {n_pairs} pairs, quota left {quota}")


# ---------------------------------------------------------------- Wikipedia

def _wapi(lang, **params):
    params.update(format="json", formatversion="2")
    host = lang if "." in lang else f"{lang}.wikipedia.org"     # "en", or a host: "en.wikiquote.org"
    url = f"https://{host}/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            d = json.load(urllib.request.urlopen(req, timeout=60))
            time.sleep(1.0)
            return d
        except Exception:
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(url)


_WEXT = re.compile(r"\[(https?://[^\s\]]*sefaria\.org[^\s\]]*)\s+([^\]]+)\]", re.I)
_CITE = re.compile(r"\{\{\s*cite[^{}]*?\burl\s*=\s*(https?://[^\s|}]*sefaria\.org[^\s|}]*)[^{}]*?\}\}", re.I | re.S)
_TITLE = re.compile(r"\|\s*title\s*=\s*([^|}]+)", re.I)


def mine_wikipedia(lang, suffix="", source=None):
    pages = set()
    for query in ("www.sefaria.org", "sefaria.org", "www.sefaria.org.il"):
        for proto in ("https", "http"):
            cont = {}
            while True:
                d = _wapi(lang, action="query", list="exturlusage", euquery=query,
                          euprotocol=proto, eunamespace=0, eulimit=500, **cont)
                pages.update(p["title"] for p in d["query"]["exturlusage"])
                if "continue" not in d:
                    break
                cont = d["continue"]
    pages = sorted(pages)
    print(f"wikipedia/{lang}: {len(pages)} articles link to Sefaria")
    source = source or f"wikipedia_{lang}"
    host = lang if "." in lang else f"{lang}.wikipedia.org"
    out = open(os.path.join(RAW, f"{source}{suffix}_pairs.jsonl"), "w")
    n = 0
    # up to 50 titles a request, fewer when they're long: long Hebrew titles made a URL the
    # server refused (Hebrew Wikisource)
    batches, cur = [], []
    for t in pages:
        if cur and (len(cur) == 50 or len(urllib.parse.quote("|".join(cur + [t]))) > 6000):
            batches.append(cur)
            cur = []
        cur.append(t)
    if cur:
        batches.append(cur)
    done = 0
    for batch in batches:
        done += len(batch)
        d = _wapi(lang, action="query", prop="revisions", rvprop="content", rvslots="main",
                  titles="|".join(batch))
        for p in d["query"]["pages"]:
            try:
                text = p["revisions"][0]["slots"]["main"]["content"]
            except (KeyError, IndexError):
                continue
            found = [(u, a) for u, a in _WEXT.findall(text)]
            for m in _CITE.finditer(text):
                t = _TITLE.search(m.group(0))
                if t:
                    found.append((m.group(1), t.group(1)))
            for href, a in found:
                a = clean_anchor(re.sub(r"'{2,}", "", a))
                tref = href_to_tref(href)
                if tref and anchor_ok(a):
                    n += 1
                    out.write(json.dumps({"raw": a, "href": href, "tref": tref,
                                          "source": source,
                                          "where": f"https://{host}/wiki/"
                                                   + urllib.parse.quote(p["title"].replace(" ", "_"))},
                                         ensure_ascii=False) + "\n")
        print(f"  {done}/{len(pages)} articles, {n} pairs", flush=True)


# ---------------------------------------------------------------- verify + eval

class SefariaUnavailable(RuntimeError):
    """Sefaria did not answer after the retries. The run stops: its callers read None as "not a
    reference" (a dead link, a pair needing help), and an outage must not be recorded as that
    (audit 2026-12-15, finding 4)."""


def _name(q, cache, path=None):
    """Sefaria's reference for q (/api/name), or None when q is not a reference. Answers are kept
    in `cache`, saved to `path` (each caller's own file) every 50 new answers and before an outage
    stops the run. No `path`: NAME_CACHE as it is when called (pipeline/remine.py points it at its
    own copy; a default bound at import saved there into this folder's file)."""
    path = path or NAME_CACHE
    if q not in cache:
        from citenorm.resolve import USER_AGENT
        # the project's User-Agent, as every citenorm request has (audit 2026-12-20, N1)
        req = urllib.request.Request("https://www.sefaria.org/api/name/" + urllib.parse.quote(q)
                                     + "?limit=0", headers={"User-Agent": USER_AGENT})
        err = None
        for attempt in range(4):
            try:
                d = json.load(urllib.request.urlopen(req, timeout=30))
                break
            except urllib.error.HTTPError as e:
                # a 500 while Sefaria otherwise answers is about this input (Sefaria issue #4186)
                from citenorm.resolve import _sefaria_up
                if e.code == 500 and _sefaria_up():
                    d = {}
                    break
                err = e
            except Exception as e:
                err = e
            time.sleep(5 * (attempt + 1))
        else:
            dump_atomic(cache, path)
            raise SefariaUnavailable(f"Sefaria did not answer {q!r} after 4 tries ({err}); "
                                     f"answers so far are saved in {path}: rerun later")
        cache[q] = d.get("ref") if d.get("is_ref") else None
        time.sleep(0.5)
        if len(cache) % 50 == 0:
            dump_atomic(cache, path)
    return cache[q]


# ---------------------------------------------------------------- Hebrew

_HEB_VAL = {c: v for c, v in zip("אבגדהוזחטיכלמנסעפצקרשת",
                                 [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 200, 300, 400])}
_AMUD = {'ע"א': "a", 'ע"ב': "b", "ע\u05f4א": "a", "ע\u05f4ב": "b"}
_HEB_LOCATOR = {"פרק", "פרקים", "משנה", "משניות", "הלכה", "דף", "עמוד", "סימן", "סימנים", "סעיף", "סעיפים",
                "פסוק", "פסוקים", "שם", "ראו", "ראה", "וראה", "עיין", "עמ", "מסכת", "תלמוד", "בבלי", "ירושלמי",
                "פרשת", "פרשה", "ספר", "חלק", "כרך", "אות", "הערה", "על", "של", "ב", "ו", "ל"}


def gematria(tok, marked=True):
    """A Hebrew numeral's value, or None. Numerals take a geresh or gershayim and their letters
    descend in value (קכ"ג = 123; ט"ו, ט"ז), with no final letters; abbreviations that use the
    same mark don't (רמב"ם has a final mem, שו"ע goes up)."""
    t = tok.replace("\u05f3", "'").replace("\u05f4", '"')
    if marked and not re.search(r"['\"]", t):
        return None
    letters = re.sub(r"['\"]", "", t)
    if not letters or len(letters) > 4 or any(c not in _HEB_VAL for c in letters):
        return None
    vals = [_HEB_VAL[c] for c in letters]
    if vals != sorted(vals, reverse=True) and letters not in ("טו", "טז"):
        return None
    return sum(vals)


def consistent_he(raw, tref):
    """consistent() for Hebrew-script anchors: every numeral (Hebrew or Arabic) must appear in
    the href, and the anchor must name a work, not only locator words ('פרק ה\' משנה י"א')."""
    toks = re.split(r"[\s,.:;()\[\]\-\u2013]+", raw.replace("\u05f4", '"').replace("\u05f3", "'"))
    sec = set(re.split(r"[.:\s,\-]+", re.sub(r"\b(I{1,3})\b", lambda m: str(len(m.group(1))), tref)))
    sec |= {re.sub(r"[ab]$", "", x) for x in sec}

    def found(n):
        return n in sec or re.sub(r"[ab]$", "", n) in sec
    nums, words, loose = [], [], 0
    for t in toks:
        t = t.strip("'\"")  if t.endswith(("'", '"')) and gematria(t) is None else t
        if not t or t in _AMUD:
            continue
        g = gematria(t)
        if g is not None:
            nums.append(str(g))
        elif re.fullmatch(r"\d+[ab]?", t):
            nums.append(t)
        elif re.search(r"[\u05d0-\u05ea]", t):
            # a short Hebrew word without a mark may be a number written plainly ("ברכות יז"):
            # it counts as one only if that number is in the link (so a word that happens to
            # spell a number can't make a pair pass)
            g2 = gematria(t, marked=False) if len(t) <= 3 else None
            if g2 is not None and found(str(g2)):
                loose += 1
            elif len(t) >= 2 and re.sub(r"['\"]", "", t) not in _HEB_LOCATOR:
                words.append(t)
    if (not nums and not loose) or not words:
        return False
    return all(found(n) for n in nums)


def verify_he():
    """Hebrew-script anchors (any CC BY-SA source) -> RAW/web_pairs_he.json, verified like verify()."""
    cache = json.load(open(NAME_CACHE, encoding="utf-8")) if os.path.exists(NAME_CACHE) else {}
    rows = []
    # Hebrew-script anchors from every CC BY-SA source (Hebrew Wikipedia, Wikisource and Wiktionary,
    # but also Mi Yodeya and English Wikipedia); Common Crawl pairs (cc_*) keep their own licenses
    for fn in sorted(f for f in os.listdir(RAW) if f.endswith("_pairs.jsonl") and not f.startswith("cc_")):
        rows += [json.loads(line) for line in open(os.path.join(RAW, fn), encoding="utf-8")]
    seen, out = set(), []
    for r in rows:
        r["tref"] = href_to_tref(r["href"])
        k = (r["raw"], r["tref"])
        if (not r["tref"] or k in seen or not re.search(r"[\u0590-\u05FF]", r["raw"])
                or not consistent_he(r["raw"], r["tref"])):
            continue
        seen.add(k)
        gold = _name(r["tref"], cache)
        if not gold:
            continue
        r["sefaria_ref"], r["clean"] = gold, bool(_name(r["raw"], cache))
        out.append(r)
    dump_atomic(cache, NAME_CACHE)
    path = os.path.join(RAW, "web_pairs_he.json")
    dump_atomic({"source": "Hebrew Wikipedia anchor-text -> href pairs", "license": "CC BY-SA",
                 "pairs": out}, path, indent=1)
    print(f"hebrew: {len(rows)} raw, {len(out)} kept -> {path}")


def verify(per_source):
    cache = json.load(open(NAME_CACHE, encoding="utf-8")) if os.path.exists(NAME_CACHE) else {}
    rows = []
    first = ["miyodeya_pairs.jsonl", "wikipedia_en_pairs.jsonl", "wikipedia_he_pairs.jsonl"]  # then the rest, alphabetically
    # CC BY-SA sources only: Common Crawl pairs (cc_*) carry each site's own license, so they're
    # kept for evaluation (pipeline/cc_pairs.py) and never enter the published set
    files = [f for f in os.listdir(RAW) if f.endswith("_pairs.jsonl") and not f.startswith("cc_")]
    for fn in sorted(files, key=lambda f: (f not in first, first.index(f) if f in first else 0, f)):
        if fn.endswith("_pairs.jsonl"):
            rows += [json.loads(l) for l in open(os.path.join(RAW, fn), encoding="utf-8")]
    # dedup on (raw, tref); Latin-script anchors only for now (Hebrew is a later tier)
    seen, uniq = set(), []
    for r in rows:
        r["tref"] = href_to_tref(r["href"])  # recompute with the current parser
        if not r["tref"]:
            continue
        k = (r["raw"], r["tref"])
        if (k not in seen and re.search(r"[A-Za-z]", r["raw"])
                and not re.search(r"[\u0590-\u05FF]", r["raw"]) and consistent(r["raw"], r["tref"])):
            seen.add(k)
            uniq.append(r)
    by_src = collections.defaultdict(list)
    for r in uniq:
        by_src[r["source"]].append(r)
    rnd = random.Random(SEED)
    out = []
    # original sources first, in their original order, so adding a source never
    # reshuffles an existing source's sample
    order = ["miyodeya", "wikipedia_en", "wikipedia_he"]
    for src, rs in sorted(by_src.items(), key=lambda kv: (kv[0] not in order,
                                                         order.index(kv[0]) if kv[0] in order else 0,
                                                         kv[0])):
        rnd.shuffle(rs)
        kept = 0
        for r in rs:
            if kept >= per_source:
                break
            gold = _name(r["tref"], cache)  # canonical form of the href; None = dead link
            if not gold:
                continue
            asis = _name(r["raw"], cache)    # does Sefaria already resolve the anchor as written?
            r["sefaria_ref"] = gold
            r["clean"] = bool(asis)          # True: no normalization needed (regression case)
            out.append(r)
            kept += 1
        print(f"{src}: {len(rs)} unique pairs, kept {kept} with a live gold ref", flush=True)
    dump_atomic(cache, NAME_CACHE)
    # atomic and UTF-8: a stop mid-write left a broken data/web_pairs.json (audit 2026-12-20, finding 9)
    dump_atomic({"source": "anchor-text -> href pairs from CC BY-SA sources; see `where` per row",
                 "license": "CC BY-SA (attribution: `where` URL per row)",
                 "pairs": out}, OUT, indent=1)
    m = sum(1 for r in out if not r["clean"])
    print(f"wrote {len(out)} pairs ({m} mangled, {len(out) - m} clean) -> {OUT}")


def _layer_noise(raw, url, gold):
    """True when ours and gold point at the same sections and differ only by a
    commentary layer the WRITER never named: 'Kidushin 81a' -> gold 'Ritva on
    Kiddushin 81a', ours 'Kiddushin 81a'. That's label noise (the writer linked
    the commentary they were reading), not a mislink. If the raw DOES name the
    commentator ('Tosfot Avodah Zarah 11a') and we dropped it, it stays WRONG."""
    from benchmark import ref_tokens
    from citenorm.resolve import _distinctive, _split_words, _matches_any, _translit
    ours = " ".join(ref_tokens(url))
    g = " ".join(ref_tokens(gold))
    raw_words = _distinctive(_split_words(raw.replace('"', "").replace("\u201d", "")))  # Rash"i = Rashi
    # Same location, different work: if every word of OUR title is in the text
    # and our title names more of the text than gold's does, the writer named a
    # work and linked its base text ('Midrash Sechel Tov to Genesis 26:34' linked
    # to Genesis 26:34). We followed the text, so it's label noise.
    def split(t):
        m = re.match(r"^(.*?)\s+([\d][\w:.\- ]*)$", t)
        return (m.group(1), m.group(2)) if m else (t, "")
    (ot, osec), (gt, gsec) = split(ours), split(g)
    if osec and osec.split(" ")[:2] == gsec.split(" ")[:2]:
        ow, gw = _distinctive(_split_words(ot)), _distinctive(_split_words(gt))
        o_in = all(_matches_any(w, raw_words) for w in ow)
        n_o = sum(_matches_any(w, raw_words) for w in ow)
        n_g = sum(_matches_any(w, raw_words) for w in gw)
        if o_in and n_o > n_g:
            return True
    for base, layered, gold_is_layered in ((ours, g, True), (g, ours, False)):
        m = re.match(r"^(.+?) on (.+)$", layered)
        if not m:
            continue
        b2 = m.group(2)
        if not ((b2 + " ").startswith(base + " ") or (base + " ").startswith(b2 + " ")):
            continue
        # Did the writer name the commentator? Same consonants and first letter is enough
        # here (Tosfos/Tosafot): this only decides how a link is scored, and the resolver's
        # stricter matcher (which keeps Challah != Kallah) would call a correct
        # "Tosfos Berachos 60b" -> Tosafot on Berakhot WRONG.
        def said(c):
            return _matches_any(c, raw_words) or any(
                c[:1] == w[:1] and _translit(c) == _translit(w) for w in raw_words)
        named = any(said(c) for c in _distinctive(_split_words(m.group(1))))
        # gold has a layer the writer never named -> label noise;
        # ours has a layer the writer DID name -> we're right, the link was coarse
        return (not named) if gold_is_layered else named
    return False


def evaluate():
    sys.path.insert(0, ROOT)
    from benchmark import classify
    from citenorm.resolve import resolve, Cache, ResolverUnavailable, save_api_memo
    # Sefaria's answers are memoized across runs (CITENORM_API_MEMO), so rescoring a changed
    # resolver asks Sefaria only the questions it hasn't asked before.
    os.environ.setdefault("CITENORM_API_MEMO", os.path.join(RAW, "api_memo.json"))
    # One resolver cache per output file: concurrent runs (a background full run and
    # a sample run) sharing one cache overwrite each other's entries on save, and a
    # cache filled by older code silently returns stale answers.
    from citenorm import code_fingerprint
    import subprocess
    tag = os.path.splitext(os.path.basename(OUT))[0]
    # Stamp the code at the start: a run takes hours, and reading the fingerprint or
    # commit at the end labels the scores with whatever the files say by then.
    fingerprint = code_fingerprint()
    commit = subprocess.run(["git", "rev-parse", "--short=8", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()
    # one cache per output AND per version of the resolver code
    cache = Cache(os.path.join(RAW, f"resolve_cache_{tag}.{fingerprint}.json"))
    pairs = json.load(open(OUT))["pairs"]
    tally = collections.defaultdict(collections.Counter)
    wrong = []
    for i, r in enumerate(pairs, 1):
        try:
            url = resolve(r["raw"], cache=cache, polite=0.3)
        except ResolverUnavailable:
            tally["errors"]["unavailable"] += 1      # not cached: retried on the next run
            continue
        k = classify(url, r["sefaria_ref"])
        if k == "WRONG" and _layer_noise(r["raw"], url, r["sefaria_ref"]):
            k = "label_noise"
        tally["clean" if r["clean"] else "mangled"][k] += 1
        r["ours"], r["outcome"] = url, k
        if k == "WRONG":
            wrong.append((r["raw"], url, r["sefaria_ref"], r["where"]))
        if i % 25 == 0:
            cache.save()
            save_api_memo()
            print(f"  {i}/{len(pairs)}", flush=True)
    cache.save()
    save_api_memo()
    stamp = {"commit": commit, "code_fingerprint": fingerprint,
             "errors": dict(tally.get("errors", {}))}
    # the scores first, the stamp that vouches for them last: a run stopped between the two
    # leaves the old stamp, which the release check then refuses (audit 2026-12-15, finding 9)
    dump_atomic(pairs, OUT.replace(".json", "_scored.json"), indent=1)
    dump_atomic(stamp, OUT.replace(".json", "_scored.meta.json"), indent=1, ensure_ascii=True)
    for kind, c in tally.items():
        n = sum(c.values())
        print(f"{kind:8} n={n}: " + ", ".join(f"{k} {c[k]}" for k in
              ("correct", "coarser", "finer", "label_noise", "WRONG", "unresolved")))
    for w in wrong:
        print("  WRONG", w)


if __name__ == "__main__":
    os.makedirs(RAW, exist_ok=True)
    if "--out" in sys.argv:            # the pairs file verify writes and eval scores
        i = sys.argv.index("--out")
        if i + 1 >= len(sys.argv):
            sys.exit("--out needs a path")
        OUT = os.path.abspath(sys.argv[i + 1])
        del sys.argv[i:i + 2]
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "miyodeya":
        mine_stackexchange()
    elif cmd == "comments":   # web_pairs.py comments [site ...]: Stack Exchange comments (Markdown links)
        for site in (sys.argv[2:] or ["judaism"]):
            mine_comments(site, "miyodeya_comments" if site == "judaism" else f"se_{site}_comments")
    elif cmd == "miyodeya_api":
        # web_pairs.py miyodeya_api [YYYY-MM-DD]: a refresh from that date, into its own file
        if len(sys.argv) > 2:
            import datetime
            d = datetime.datetime.strptime(sys.argv[2], "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
            mine_miyodeya_api(int(d.timestamp()), suffix="_from_" + sys.argv[2].replace("-", ""))
        else:
            mine_miyodeya_api()
    elif cmd == "stackexchange":   # web_pairs.py stackexchange hermeneutics christianity ...
        for site in sys.argv[2:]:
            mine_stackexchange(site, f"se_{site}")
    elif cmd == "wikipedia":
        for lang in (sys.argv[2:] or ["en", "he"]):
            mine_wikipedia(lang)
    elif cmd == "wikipedia_refresh":   # web_pairs.py wikipedia_refresh en he: today's links, own files
        stamp = time.strftime("_%Y%m%d")
        for lang in (sys.argv[2:] or ["en", "he"]):
            mine_wikipedia(lang, suffix=stamp)
    elif cmd == "wikimedia":   # web_pairs.py wikimedia en.wikiquote.org en.wiktionary.org ...
        for host in sys.argv[2:]:
            mine_wikipedia(host, source=host.split(".")[1] + "_" + host.split(".")[0])
    elif cmd == "verify_he":
        verify_he()
    elif cmd == "verify":
        verify(int(sys.argv[2]) if len(sys.argv) > 2 else 300)
    elif cmd == "eval":
        evaluate()
    else:
        print(__doc__)

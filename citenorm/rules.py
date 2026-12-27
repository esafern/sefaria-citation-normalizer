"""Deterministic transformation rules for Anglo-Orthodox Torah citations.

Each rule is a *candidate generator*: given a raw citation it yields plausible
normalized forms. It never has to be exactly right — the resolver proposes every
candidate to Sefaria's /api/name and keeps the first that resolves. This is why
approximate rules work: over-generation is cheap, Sefaria is the oracle.

The families and their weights come from a measured corpus (data/citation_dataset.json): of
~107 verified `raw -> Sefaria ref` pairs mined from Sefaria source sheets, about
half collapse into the families below; the other half is irreducible knowledge
(alternate names, English-translated titles, Hebrew) that no rule captures and
that belongs to the LLM/SLM tier.
"""
import re

from . import shared_dialect

# Prefixes / editions / structural words to strip from the front.
_STRIP_PREFIX = re.compile(
    r"^\s*(?:ArtScroll|Artscroll|Bomberg|Soncino|Koren|Steinsaltz|"
    r"William Davidson(?: Talmud)?|Vilna|Completes|Study Sheet|Source Sheet|"
    r"B\.?\s*Talmud|Babylonian Talmud|Talmud Bavli|Bavli|Talmud|"
    r"(?:The\s+)?Gem[ao]r[ao]h?(?: of)?|Gemera|"
    r"Mesechtas?|Mesechet|Meseches|Masechet|Masekhet|Masechta?|Maseches|Tractate|Seifer|Sefer)\s+",
    re.I)

# Words that may sit outside a parenthesized citation without changing what
# it refers to: "Talmud (Chagiga 13b:14)" == "Chagiga 13b:14".
_GENERIC_OUTER = {"talmud", "gemara", "bavli", "babylonian", "b", "see", "cf"}

# Trailing editorial noise: notes, s.v., page/verse tails, Hebrew dibur-hamatchil.
_STRIP_TAIL = re.compile(
    r"(?:,?\s*note[s]?\s+\d+.*"
    r"|\s*s\.?v\.?.*"
    r"|\s*\(sources?\s+[\d\- ]+\)"
    r"|\s*[֐-׿].*"           # a Hebrew tail (commentary quote); apostrophes kept (M'lachim)
    r"|\s+\d+\s*$)?$")   # trailing NOTE number ("15b 4"); space required so ":3" segments survive

# Word-final Ashkenazi / academic transliteration endings -> Sefaria's -ot form.
_ENDINGS = [("oth", "ot"), ("os", "ot"), ("us", "ut"), ("ois", "ot")]
# English words the ending rewrite must leave alone ("Exodus" is not "Exodut")
_ENGLISH_ENDINGS_EXEMPT = {"exodus", "genesis", "leviticus", "numbers", "moses", "chronicles",
                           "judges", "lamentations", "ecclesiastes", "maccabees", "psalms"}

# Small spelling swaps seen repeatedly. Tractate-name variants live in
# shared_dialect.TRACTATES instead (general dialect knowledge, shared with the twin repository;
# its TRACTATE_ALIASES list is not used here).
_SPELLING = [
    (r"\bPirke\b", "Pirkei"), (r"\bd'?e?[- ]?(?:Rebb?i|Rabb?i)\b", "DeRabbi"),
    (r"\bNoss?on\b", "Natan"), (r"\bNassan\b", "Natan"),
    (r"\bDerekh\b", "Derech"), (r"\bShul[hk]han\b", "Shulchan"), (r"\bShulkhan\b", "Shulchan"),
    (r"\bShemos\b", "Exodus"), (r"\bDevorim\b", "Deuteronomy"),
    (r"\bOlas\b", "Olat"), (r"\bChovos\b", "Chovot"),
    (r"\bShabbos\b", "Shabbat"), (r"\bToras\b", "Torat"),
    (r"\bHilchos\b", "Hilchot"), (r"\bTumas\b", "Tumat"),
    (r"\bNathan\b", "Natan"),
]

_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def _roman_to_int(s):
    s = s.lower()
    if not re.fullmatch(r"[ivxlc]+", s):
        return None
    total, prev = 0, 0
    for ch in reversed(s):
        v = _ROMAN[ch]
        total += -v if v < prev else v
        prev = max(prev, v)
    return total


# Hebrew/transliterated Tanakh book names -> Sefaria's English titles. A
# bounded list (the 24 books), not an open-ended spelling tail, so it's the
# acceptable kind of table. Deliberately omitted: Shoftim (also a parasha in
# Deuteronomy, so "Shoftim 12" is ambiguous), and Shmuel / Melachim / Divrei
# HaYamim, which split into I/II and can't be decided from the name alone.
# Torah books are safe even though they double as parasha names: every parasha
# lies inside its book, so chapter:verse means the same thing either way.
BOOKS = [
    (r"B'?e?r[ae]?['e]?i?sh(?:i|ee)?[ts]", "Genesis"),
    (r"Sh'?e?mo[ts]", "Exodus"),
    (r"Vayi[kq]ra", "Leviticus"),
    (r"B[ae]-?midbar", "Numbers"),
    (r"D'?e?v[ao]rim", "Deuteronomy"),
    (r"Yehoshua", "Joshua"),
    (r"Y'?e?sha[iy]ah?u?", "Isaiah"),
    (r"Yirm[ie]yahu?", "Jeremiah"),
    (r"Y'?e?[ch]?h?ezkel", "Ezekiel"),
    (r"Hoshea", "Hosea"), (r"Yoel", "Joel"), (r"Ovadi?y?ah?", "Obadiah"),
    (r"Yonah?", "Jonah"), (r"Mich?ah?", "Micah"), (r"Nachum", "Nahum"),
    (r"Chavakuk", "Habakkuk"), (r"Tz'?e?fan[iy]ah?", "Zephaniah"),
    (r"Chaggai", "Haggai"), (r"Z'?e?char[iy]ah?u?", "Zechariah"),
    (r"T'?e?h?ill?im", "Psalms"), (r"Mishle[iy]?", "Proverbs"),
    (r"Iyy?ov", "Job"), (r"Shir Ha-?[Ss]hirim", "Song of Songs"),
    (r"Eic?hah?|Echah?", "Lamentations"), (r"[KQ]oh[ae]le[ts]", "Ecclesiastes"),
    (r"Nech[ae]m[iy]ah?", "Nehemiah"),
]


# Other spellings of the Shulchan Arukh's section names and abbreviation. Kept here, not in
# shared_dialect.py (which the blog's copy must match byte for byte; that port is on hold).
# resolve.py's section checks use SECTION_SPELLING_RE, so `strict` mode still sees a bare
# section written this way.
SECTION_SPELLINGS = [
    (re.compile(r"\bY[oa]r[ae]h?\s+D[ae]['iy]{0,2}a?h?\b", re.I), "Yoreh Deah"),
    (re.compile(r"\bOr[ae]?[ck]?h\s+[CH]?h?[ae]y{0,2}[iy]?m\b", re.I), "Orach Chayim"),
    (re.compile(r"\bO'[hc]h?\b"), "OC"),
    (re.compile(r"\bSH\"A\b"), 'S"A'),
    (re.compile(r"\bShu\"A\b", re.I), 'S"A'),
    (re.compile(r"\bEH\"E\b", re.I), 'E"H'),      # Even HaEzer written EH"E
]
SECTION_SPELLING_RE = re.compile("|".join(p.pattern for p, _ in SECTION_SPELLINGS[:3]), re.I)


# The Shulchan Arukh's sections differ in length (Orach Chayim 697 simanim, Choshen Mishpat 427,
# Yoreh De'ah 403, Even HaEzer 178, on Sefaria), so a siman from 428 to 697 can only be in Orach
# Chayim: a fact, not a convention. resolve._guess_reason accepts a section inferred this way.
OC_ONLY = range(428, 698)
_SA_WORK = re.compile(r"^\s*(?:the\s+)?(?P<work>Shulchan\s+Aruch|Shulchan\s+Arukh|Shulhan\s+Arukh|S\"A|SA|S\.A\.|"
                      r"Rem[\"']?a|Rama|Ramah|Remah|Rema's\s+gloss|"
                      r"Aruch\s+Ha-?Shulchan|Arukh\s+Ha-?Shulchan|Arukh\s+HaShulkhan|A\"H)\b", re.I)
_SA_SECTION_NAME = re.compile(r"\b(?:Orach|Orah|O\.?\s?C|OC|O\"C|Yoreh|Y\.?\s?D|YD|Y\"D|Even|E\.?\s?H|EH|E\"H|"
                              r"Choshen|Hoshen|C\.?\s?M|CM|C\"M)\b", re.I)


def _strip_tail(s):
    """Strip editorial tails (notes, s.v., footnote numbers), but never the
    only number: "Megillah 15b 4" -> "Megillah 15b", while "Yalkut Shimoni
    1046" stays (stripping it lets Sefaria pick a default section)."""
    t = re.sub(_STRIP_TAIL, "", s).strip()
    return t if re.search(r"\d", t) or not re.search(r"\d", s) else s


def _numbers_to_colon(s):
    s = re.sub(r"(\d)\s*,\s*(\d)", r"\1:\2", s)
    return re.sub(r"(?<=\s)(\d+)\.(\d+)\b", r"\1:\2", s)   # "Hil. Melachim 11.1" -> 11:1


def candidates(citation, _memo=None):
    """Yield normalized candidate strings, most-promising first. The original is
    always first, so anything Sefaria already understands costs nothing.

    The rewrites below recurse on their results, and rewrites that apply together reach the same
    string by many orders: without a memo a 31-character citation took minutes (audit 2026-12-15,
    finding 1). `_memo` holds each string's list for one top-level call; the function is pure, so a
    remembered list is the list a fresh call would give, and the output is unchanged. Rewrites that
    stack ("A to B to C ...") still give distinct strings without end, so a call expands at most
    MAX_VARIANTS strings and returns at most MAX_CANDIDATES; every citation in the repository's
    data stays under both (at most 15 and 40, 2026-12-15), so neither changes an answer there."""
    top = _memo is None
    if top:
        _memo = {}

    def sub(variant):
        if variant not in _memo:
            if len(_memo) >= MAX_VARIANTS:
                return ()
            _memo[variant] = ()          # in progress: a cycle back to it adds nothing
            _memo[variant] = candidates(variant, _memo)
        return _memo[variant]

    out, seen = [], set()
    citation = citation.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')

    def add(s):
        s = re.sub(r"\s+", " ", s or "").strip(" .,;:-")
        if s and s not in seen:
            seen.add(s)
            out.append(s)

    add(citation)
    # Hebrew script: read the work and its structure (citenorm/hebrew.py); its English reference,
    # if it can be read without ambiguity, is tried right after the citation as written
    from . import hebrew
    for h in hebrew.candidates(citation):
        add(h)
    # Stray brackets inside a locator ("I Chronicles 1:]43-54"): clean them up
    # front so the precise form is tried before any truncated one.
    if re.search(r"[\[\]{}]", citation):
        # footnote markers go entirely ("11:1][1" -> "11:1", "Shabbat 31a [3]" -> "Shabbat 31a")
        c2 = re.sub(r"\]?\[\d+\]?\s*$|\[\d+\]", "", citation)
        # any other bracket: drop it, but never splice two numbers together
        c2 = re.sub(r"(?<=\d)\s*[\[\]{}]+\s*(?=\d)", " ", c2)
        c2 = re.sub(r"\s*[\[\]{}]+\s*", lambda m: " " if m.group(0).strip() != m.group(0) else "", c2)
        citation = c2.strip()
        add(citation)
    add(_numbers_to_colon(citation))
    # A number in closing parentheses after a number: "Menachos 10 (5)", "Bamidbar 6(3)",
    # "Hilchos Teshuvah, 3(8)" are chapter and mishnah, verse or halacha, as the unclosed
    # "Menachos 10 (5" is read; dropped as an aside, "Menachos 10" was Talmud page 10 (2026-12-27,
    # the re-mine). Tried before the trimmed forms. Not in Psalms, where "Psalm 9 (10)" is the
    # other numbering of the chapter.
    mc = re.match(r"^(?P<pre>.*[A-Za-z'].*?\s(?P<n>\d+))\s*\(\s*(?P<m>\d+)\s*\)\s*$", citation)
    if mc and not (re.search(r"\b(?:Psalms?|Tehillim|Tehilim|Ps)\b", mc.group("pre"), re.I)
                   and abs(int(mc.group("n")) - int(mc.group("m"))) == 1):
        for c in sub(f"{mc.group('pre')}:{mc.group('m')}"):
            add(c)
    # A daf in parentheses after the tractate: "Talmud Brachot (3a)", "Talmud, (Sukka 52b)"
    mc = re.match(r"^(?P<pre>[A-Za-z][A-Za-z'.,\s]*?)\s*\(\s*(?P<inner>[A-Za-z'.\s]*\d+[ab])\s*\)\s*$", citation)
    if mc:
        for c in sub(f"{mc.group('pre').strip(' ,.')} {mc.group('inner')}".strip()):
            add(c)

    base = citation
    # split a concatenated edition prefix: "ArtScrollBava Metzia" -> "ArtScroll Bava Metzia"
    base = re.sub(r"\b(ArtScroll|Artscroll)(?=[A-Z])", r"\1 ", base)
    # leading "N - " enumerations ("2 - Oral Torah Tur, ...")
    base = re.sub(r"^\s*\d+\s*[-.)]\s*(?:Oral Torah\s+)?", "", base)
    # "Mishnah of (Tractate) X" -> "Mishnah X". The word "Mishnah" is what
    # separates Mishnah Chagigah from Bavli Chagigah, so it must be kept, not
    # stripped like an edition prefix (stripping it mislinked to the Bavli).
    base = re.sub(r"^\s*Mishnah? of (?:Tractate\s+)?", "Mishnah ", base, flags=re.I)
    stripped = base
    for _ in range(3):  # peel stacked prefixes ("Artscroll Masechet ...")
        nxt = _STRIP_PREFIX.sub("", stripped, count=1)
        if nxt == stripped:
            break
        stripped = nxt
    # a trailing Hebrew year is a date, not a locator ("Mishpatim 5776")
    stripped = re.sub(r"\s+5[78]\d\d\s*$", "", stripped)
    stripped = _strip_tail(stripped)
    if stripped != base:
        add(_numbers_to_colon(stripped))

    # Casing/spacing: /api/name is case- and whitespace-sensitive and does
    # not fuzzy-match casing itself ("Chovot Halevavot" misses, "Chovot
    # HaLevavot" resolves to "Duties of the Heart"). Title-case every word,
    # then capitalize the letter right after a mid-word "Ha" definite
    # article ("Halevavot" -> "HaLevavot", "Hachinuch" -> "HaChinuch"), and
    # tidy comma/period spacing ("Zohar , vayigash" -> "Zohar, Vayigash").
    # Just an extra over-generated candidate; wrong casing simply won't
    # resolve.
    def _cap_ha(s):
        s = re.sub(r"\b([a-z])", lambda m: m.group(1).upper(), s)
        return re.sub(r"\bHa([a-z])", lambda m: "Ha" + m.group(1).upper(), s)

    def _fix_spacing(s):
        s = re.sub(r"\s+([,.;:])", r"\1", s)
        s = re.sub(r"([,.;:])(?=\S)", r"\1 ", s)
        # but not inside a locator: "4:2" stays "4:2", not "4: 2" (audit 2026-12-15, finding 12)
        return re.sub(r"(\d[:.]) (?=\d)", r"\1", s)

    for src in (citation, stripped):
        add(_numbers_to_colon(_fix_spacing(_cap_ha(src))))

    # spelling swaps (on both raw and prefix-stripped)
    # Colonize BEFORE tail-stripping: _STRIP_TAIL's trailing-footnote-number
    # rule (\s+\d+\s*$) can't tell "chapter, verse" from a stray trailing
    # number when they're both just "<space><digits>" at the end — converting
    # "N, N" to "N:N" first removes the ambiguity.
    for src in (base, stripped):
        sp = src
        for pat, rep in _SPELLING:
            sp = re.sub(pat, rep, sp, flags=re.I)
        for pat, rep in shared_dialect.TRACTATES:
            sp = re.sub(pat, rep, sp, flags=re.I)
        if sp != src:
            add(_strip_tail(_numbers_to_colon(sp)))

    # Spelled-out section names in other spellings ("yora daiya", "Orah Hayyim", "O'h"),
    # rewritten to the forms below handle. A fixed list of four names (LESSONS 7).
    respelled = citation
    for pat, full in SECTION_SPELLINGS:
        respelled = re.sub(pat, full, respelled)
    if respelled != citation:
        add(_numbers_to_colon(respelled))
        citation = respelled

    # The Rema's glosses are part of the Shulchan Arukh's text: "Rema to Shulchan Aruch Orach Chaim
    # 554:19", "Rama Yoreh De'ah 2:5" -> the Shulchan Arukh there. And with no section named, a siman
    # past 427 can only be Orach Chayim ("Rama 690:17", "Shulchan Aruch 608.2", "Aruch Hashulchan 529:4").
    m_sa = _SA_WORK.match(citation)
    if m_sa:
        rest = citation[m_sa.end():]
        rest = re.sub(r"^\s*(?:to|on|in|,)\s*(?:the\s+)?(?:Shulchan\s+Aru(?:ch|kh)|S\"A)?\s*,?\s*", " ", rest, flags=re.I)
        arukh_hashulchan = bool(re.match(r"A(?:ru|r)(?:ch|kh)\s+Ha|A\"H", m_sa.group("work"), re.I))
        base = "Arukh HaShulchan" if arukh_hashulchan else "Shulchan Arukh"
        if not _SA_SECTION_NAME.search(rest):
            nm = re.match(r"^\s*\(?\s*(\d+)(?:\s*[.:,]\s*(\d+))?", rest)
            if nm and int(nm.group(1)) in OC_ONLY:
                sec = "Orach Chaim" if arukh_hashulchan else "Orach Chayim"
                add(f"{base}, {sec} {nm.group(1)}" + (f":{nm.group(2)}" if nm.group(2) else ""))
        elif not arukh_hashulchan:
            add(_numbers_to_colon("Shulchan Aruch " + rest.strip()))

    # Shulchan Aruch section abbreviations (O.Ch., Y.D., E.H., C.M.)
    for pat, full in shared_dialect.SECTIONS:
        if re.search(pat, citation):
            expanded = re.sub(pat, full, citation)
            add(_numbers_to_colon(expanded))
            if not re.match(r"^\s*Shulchan", expanded, re.I):
                add(_numbers_to_colon("Shulchan Aruch, " + expanded.lstrip(", ")))
            else:
                add(_numbers_to_colon(re.sub(r"^(\s*Shulchan Aruch)\s+", r"\1, ", expanded)))

    # Structural corpus prefix: "Tosefta, X" -> "Tosefta X" (Sefaria's trie
    # rejects the comma); Yerushalmi/Tanchuma also get renamed to Sefaria's
    # corpus name. Runs early, before any candidate gets truncated by the
    # "trim to first ref" rule below, so the precise (untruncated) form is
    # proposed first. Composed over every candidate found so far.
    for cand in list(out):
        for pat, repl in shared_dialect.PREFIXES:
            nc = re.sub(pat, repl, cand, flags=re.I)
            if nc != cand:
                add(nc)

    # Ashkenazi/academic endings: rewrite the tractate-like leading word
    mw = re.match(r"^([A-Za-z']+)(\b.*)$", stripped)
    if mw:
        head, rest = mw.group(1), mw.group(2)
        for a, b in _ENDINGS:
            if head.lower().endswith(a) and head.lower() not in _ENGLISH_ENDINGS_EXEMPT:
                add(_numbers_to_colon((head[: -len(a)] + b + rest)))
        if head.lower() == "shabbos":
            add(_numbers_to_colon("Shabbat" + rest))

    # Rambam sections
    mr = re.match(r"^(?P<pre>.*)\b(?:Rambam|Maimonides|Mishneh Torah|Hil(?:chot|chos|khot)?|Laws of|Yad)\b[ ,.]*"
                  r"(?P<sec>[A-Za-z'’ ]+?)\s*(?P<nums>\d[\d:,\- ]*)$", citation, re.I)
    # only the Rambam's own words before the section: "Kesef Mishneh on Hilchos Teshuva 2:5" and
    # "Hasagot HaRa'avad; Hilchos Teshuvah 6:5" name a commentary on it, not the Mishneh Torah
    # (2026-12-27, the relabeled web pairs)
    if mr and re.sub(r"\b(?:Rambam|Maimonides|Mishneh|Torah|Yad|HaChazakah|Hilchot|Hilchos|Hilkhot|"
                     r"Hil|Laws?|of|the|see|cf|in|and)\b|[^A-Za-z]", "", mr.group("pre"), flags=re.I):
        mr = None
    if mr:
        key = re.sub(r"[^a-z]", "", mr.group("sec").lower())
        book = shared_dialect.RAMBAM_SECTIONS.get(key)
        if book:
            add(f"Mishneh Torah, {book} {_numbers_to_colon(mr.group('nums'))}")

    # Keep two levels before falling back to one: "Pirkei Avot 4:5:7" (one level
    # too deep for Sefaria) -> "Pirkei Avot 4:5", "Exod 13:9.7" -> "Exod 13:9",
    # "Yerushalmi Berachos 4:2. IV" -> "... 4:2". Coarser beats unlinked, but
    # the less coarse the better.
    m2 = re.match(r"^([A-Za-z'’.\- ]+?\s\d+[ab]?[:.]\s?\d+[ab]?(?:-\d+(?:[:.]\d+)?)?)(?=[:.,\s]|$)", stripped)
    if m2 and m2.group(1) != stripped:
        add(_numbers_to_colon(m2.group(1).replace(". ", ":").replace(".", ":")))

    # Trim to the first ref when several are jammed together
    # ("Chagigah 14b:8-9 15a:3-16a:4" -> "Chagigah 14b")
    mt = re.match(r"^([A-Za-z'’.\- ]+?\s\d+[ab]?)\b", stripped)
    if mt and mt.group(1) != stripped:
        add(mt.group(1))
        for a, b in _ENDINGS:  # apply ending-fix to the trimmed head too
            hw = re.match(r"^([A-Za-z']+)", mt.group(1))
            if hw and hw.group(1).lower().endswith(a) and hw.group(1).lower() not in _ENGLISH_ENDINGS_EXEMPT:
                add(hw.group(1)[:-len(a)] + b + mt.group(1)[len(hw.group(1)):])

    # Roman-numeral chapter/verse ("Genesis xxxvi 31-43")
    def _roman_sub(m):
        n = _roman_to_int(m.group(0))
        return str(n) if n else m.group(0)
    rom = re.sub(r"\b[ivxlcIVXLC]{2,}\b", _roman_sub, citation)
    if rom != citation:
        add(_numbers_to_colon(rom))

    # Wrapping parens around the whole reference ("Talmud (Chagiga 13b:14)",
    # "Rambam (Hilkhot Brakhot 1:16)"): flatten to "prefix inner" and to
    # "inner" alone, then recurse so the flattened form gets every rule
    # above for free (prefix strip, spelling, Rambam-section map, ...). Safe
    # against infinite recursion: the flattened forms have no parens left.
    mp = re.match(r"^(?P<pre>[A-Za-z][A-Za-z'.\s]*?)\s*\(\s*(?P<inner>[^()]+?)\s*\)\s*$", citation)
    if mp:
        pre, inner = mp.group("pre").strip(" ,."), mp.group("inner").strip()
        flats = [f"{pre} {inner}"]
        # "inner" alone only when the outside is a generic corpus word.
        # "Tosafos (Kesubos 30b)" must not become bare "Kesubos 30b": that
        # drops the commentary layer and links the Gemara instead.
        if all(w.lower() in _GENERIC_OUTER for w in re.findall(r"[A-Za-z]+", pre)):
            flats.append(inner)
        for flat in flats:
            for c in sub(flat):
                add(c)

    # --- 2026-11-24 batch, from the web-pairs gap analysis -------------------
    # Each rewrite produces a new string and recurses through every rule above.
    # Over-generation is safe: a candidate only counts if Sefaria verifies it,
    # and the canonicalization guard rejects anything that adds or drops meaning.
    def _also(variant):
        if variant and variant != citation:
            for c in sub(variant):
                add(c)

    # Two bare numbers separated by a space: "Masechet Ta'anit 4 3" -> "4:3"
    if re.search(r"[A-Za-z']\s+\d+\s+\d+\s*$", citation):
        _also(re.sub(r"(\d+)\s+(\d+)\s*$", r"\1:\2", citation))

    # Verse-part letters after a verse number: "Esther 9:20f", "Exodus 15:1b-18",
    # "Psalm 145:13a" -> 9:20, 15:1-18, 145:13. Only after a colon, so a Talmud
    # folio ("Shabbat 13a") is untouched.
    if re.search(r":\s?\d+[abf]\b", citation):
        _also(re.sub(r"(:\s?\d+)[abf]\b", r"\1", citation))

    # Link text cut off at an unclosed parenthesis: "Shabbat (23a", "Pirkei Avot (3:2"
    if citation.count("(") > citation.count(")"):
        _also(citation.replace("(", " "))

    # Wikipedia-style locators: "chapter 2, ¶ 3" -> "2:3", "chapter 24" -> "24",
    # "§ 1" / "# 594" -> "1" / "594", "chap. 10 mishna 3" -> "10:3"
    loc = re.sub(r",?\s*\b(?:chapter|chap\.?|ch\.|perek)\s*(\d+)\s*,?\s*"
                 r"(?:\u00b6|paragraph|para\.?|halacha|halakhah|halakha|mishna|mishnah|\u00a7)\s*(\d+)",
                 r" \1:\2", citation, flags=re.I)
    loc = re.sub(r",?\s*\b(?:chapter|chap\.?|perek)\s+(\d+)", r" \1", loc, flags=re.I)
    loc = re.sub(r"(?:\u00a7|#)\s*(\d+)", r" \1", loc)
    _also(loc)

    # Stray word-final apostrophe: "Hoshea' 14:2"
    _also(re.sub(r"(?<=[A-Za-z])'(?=\s|,|$)", "", citation))

    # Ashkenazi final s for tav beyond -os (handled above): Koheles, Bereshis, Megillas
    _also(re.sub(r"\b(?!Genesis\b|Moses\b|Ramses\b|Exodus\b|Chronicles\b|Judges\b|Ecclesiastes\b|Lamentations\b|Maccabees\b)([A-Za-z]{3,}[aei])s\b", r"\1t", citation))

    # "SA"/"S.A."/"Sh\"A"/"Shu\"A" before a section name -> Shulchan Arukh
    sa = re.sub(r"^\s*(?:S\.?\s?A\.?|Sh\.?\s?A\.?|SH?U?\"A|Sh\"A|Shu\"A)\s+"
                r"(?=(?:Orach|Yoreh|Even|Choshen|O\.?\s?[CH]\b|Y\.?\s?D\b|E\.?\s?H\b|C\.?\s?M\b))",
                "Shulchan Arukh, ", citation)
    sa = re.sub(r"\bO\.?\s?H\b", "Orach Chayim", sa) if sa != citation else sa
    _also(sa)

    # Hebrew book names -> English (Ohr HaChaim to Shemot 23:2 -> ... Exodus 23:2).
    # A "Rabbah" right after the name means the midrash, which Sefaria titles in
    # Hebrew (Bereshit Rabbah), so those are left alone.
    bk = citation
    for pat, eng in BOOKS:
        # only in book position: at the start or after on/to/of/a comma or
        # paren, and followed by a chapter number ("Rabbeinu Yonah 3:5" stays)
        bk = re.sub(rf"(?:^|(?<=\bon )|(?<=\bto )|(?<=\bof )|(?<=, )|(?<=\())\s*(?:{pat})(?=\s+\d)",
                    eng, bk, flags=re.I)
    _also(bk)

    # Commentator "X to Y" -> "X on Y" (Prisha to Tur ..., Malbim to Micah ...)
    if re.search(r"\s+to\s+", citation):
        _also(re.sub(r"\s+to\s+", " on ", citation))

    # Quoted Hebrew abbreviations (the dotted forms are handled in SECTIONS).
    ab = citation
    for pat, rep in [(r'\bB"M\b', "Bava Metzia"), (r'\bB"K\b', "Bava Kamma"),
                     (r'\bB"B\b', "Bava Batra"), (r'\bB"R\b', "Bereshit Rabbah"),
                     (r'\bO"[CH]\b', "Orach Chayim"), (r'\bYo?"D\b', "Yoreh Deah"),
                     (r'\bE"H\b', "Even HaEzer"), (r'\bC[h]?"M\b', "Choshen Mishpat"),
                     (r'\bRash"i\b', "Rashi"), (r'\bM"B\b', "Mishnah Berurah")]:
        ab = re.sub(pat, rep, ab)
    _also(ab)

    # Corpus prefixes and junk around the citation
    pre = re.sub(r"^\s*(?:BT|B\.|Bavli)\s+", "", citation)
    pre = re.sub(r"^\s*JT\s+", "Jerusalem Talmud ", pre)
    pre = re.sub(r"^\s*Sefaria:?\s+|\s*@\s*sefaria\.org\s*$", "", pre, flags=re.I)
    _also(pre)

    # Midrash Tanchuma by parasha: "Midrash Tanhuma Ki Sisa 9" -> "Midrash Tanchuma, Ki Sisa 9"
    tn = re.sub(r"\bTanhuma\b", "Tanchuma", citation, flags=re.I)
    tn = re.sub(r"^\s*(?:Midrash\s+)?Tanchuma,?\s+(?!Buber)", "Midrash Tanchuma, ", tn, flags=re.I)
    _also(tn)

    # I/II books written with a marker: "Shmuel A 9:2", "Sh'muel B 15:4",
    # "Melachim A 1:24", "Samuel 1 13:1", "Shemuel I:26:6", "Shmuel 1:1:3-4"
    two = {r"Sh'?e?muel|Samuel": "Samuel", r"M'?e?la[ck]h?im|Kings": "Kings",
           r"Divrei Ha-?[Yy]amim|Chronicles": "Chronicles"}
    for pat, eng in two.items():
        # The marker must be unambiguous: a letter/roman marker, or a digit followed
        # by a full chapter:verse ("Samuel 1 13:1", "Shmuel 1:1:3-4"). "Melachim 1:5"
        # is chapter 1 verse 5 of an unnamed book, not I Kings 5.
        mm = re.match(rf"^\s*(?:Sefer\s+)?(?:{pat})\s*(?:(A|Alef|Aleph|I)|(B|Bet|Beis|II))"
                      rf"(?:\s+|:)(\d+(?:[:.]\d+.*)?)$", citation, flags=re.I) or \
             re.match(rf"^\s*(?:Sefer\s+)?(?:{pat})\s*(?:(1)|(2))(?:\s+|:)(\d+[:.]\d+.*)$",
                      citation, flags=re.I)
        if mm:
            num = "I" if mm.group(1) else "II"
            _also(f"{num} {eng} {mm.group(3)}")

    # Torah commentaries Sefaria titles as "X, Book" or "X on Torah, Book"
    if re.search(r"\s+(?:on|to)\s+", citation) and "Torah, " not in citation:
        _also(re.sub(r"\s+(?:on|to)\s+", ", ", citation, count=1))
        _also(re.sub(r"\s+(?:on|to)\s+", " on Torah, ", citation, count=1))

    # Commentaries that exist only on Orach Chayim: the section name is noise
    # ("Magen Avraham OC 189:1" -> "Magen Avraham 189:1"). Bounded list.
    if re.match(r"^\s*(Magen Avraham|Mishnah Berurah|Mishna Brura|Biur Halacha|"
                r"Be'?ur Halakhah|Shaar HaTziyun|Eliyah? Rabbah?|Machatzit HaShekel)\b", citation, re.I):
        _also(re.sub(r"[\s,(]+(?:O\.?\s?C\.?|O\"C|OC|Orach Ch?a[iy]+m)\b", " ", citation, flags=re.I))

    # Leading filler: "in Eruvin 43b", "See Rashi to Genesis 19:1"
    _also(re.sub(r"^\s*(?:see also|see|cf\.?|in)\s+", "", citation, flags=re.I))

    # "MT, Kings and Wars 11.1" -> "Mishneh Torah, Kings and Wars 11:1"
    _also(re.sub(r"^\s*MT,?\s+", "Mishneh Torah, ", citation))

    # A citation that STARTS with Hilchot/Hilchos ("Hilchos Eidus 4:1") is the
    # Rambam by near-universal convention (Sefaria's own bare "Hilchot Teshuva"
    # alias assumes the same). Rewrite to Sefaria's "Rambam, Hilchot X" alt-title
    # form; the canonicalization pass then fixes the spelling (Eidus -> Edut).
    m = re.match(r"^\s*(?:(?:Rambam|Mishneh Torah|Mishnah Torah)[,:]?\s+(?:in\s+)?)?"
                 r"(?:Hilchot|Hilchos|Hilkhot|Hil\.)\s+(.+)$", citation, flags=re.I)
    if m:
        _also("Rambam, Hilchot " + m.group(1))

    # --- named works with their own numbering (bounded; from the development set's misses) ---
    # Sefer HaChinukh by mitzvah number: "Chinuch 253", "Sefer ha-Chinuch, precept 538"
    m = re.match(r"^\s*(?:Sefer\s+)?(?:ha-?\s?)?Chinu(?:ch|kh)\b\W*(?:in\s+)?(?:mitzv\w*|precept|"
                 r"(?:positive|negative)\s+commandment)?\s*#?\s*(\d+(?::\d+)?)\b", citation, re.I)
    if m:
        add(f"Sefer HaChinukh {m.group(1)}")
    # Sefer HaMitzvot with its part named (a bare number could be positive or negative: no reading)
    m = re.match(r"^\s*(?:(?:Rambam|Maimonides)[,']?s?\s*)?Sefer\s+Ha-?Mitzv(?:os|ot|oth)\b\W*(?P<part>"
                 r"Shoresh|Shorashim|Root|Prohibition|Negative(?:\s+Commandment)?|Lav|Lo\s+Ta'?aseh|"
                 r"Positive(?:\s+Commandment)?|Aseh|Mitzvat\s+Aseh)\W*(?P<n>\d+)", citation, re.I)
    if m:
        part = m.group("part").lower()
        kind = ("Shorashim" if part.startswith(("shoresh", "shorashim", "root")) else
                "Positive Commandments" if part.startswith(("positive", "aseh", "mitzvat")) else
                "Negative Commandments")
        add(f"Sefer HaMitzvot, {kind} {m.group('n')}")
    # "Midrash Rabbah" + a book: that book's Rabbah ("Midrash Rabba Gen. 56:3")
    m = re.match(r"^\s*(?:Midrash|Medrash)\s+Rabb?ah?\s+(?:on\s+)?(?P<book>[A-Za-z' ]+?)\.?\s+(?P<loc>\d[\d:.,\s]*)$",
                 citation, re.I)
    if m:
        b = m.group("book").lower().replace("'", "")
        rabbah = next((r for keys, r in _RABBAH_BOOKS if any(b.startswith(k) for k in keys)), None)
        if rabbah:
            add(_numbers_to_colon(f"{rabbah} {m.group('loc').strip()}"))
    # a part numbered in Roman numerals or written out: "Moreh Nevukhim I:18", "Part 3, 32", "3;41"
    p2 = re.sub(r"\bPart\s+(I{1,3}|IV|\d+)\s*[,:]\s*(?=\d)", lambda m: f"{_roman_to_int(m.group(1)) or m.group(1)}:", citation)
    p2 = re.sub(r"(?<=\s)(I{1,3})\s*[:,]\s*(?=\d)", lambda m: f"{_roman_to_int(m.group(1))}:", p2)
    p2 = re.sub(r"(\d)\s*;\s*(\d)", r"\1:\2", p2)
    p2 = re.sub(r"(?<=\s)\(\s*(?=\d)", "", p2)        # "(Part 2, 30:2" - never "6:5(6" -> "6:56"
    if p2 != citation:
        add(p2.strip())
    # the Kitzur Shulchan Arukh: "KSA 139:7", "Kitzur SHU"A 128:13", "Kitzur 196:9"
    m = re.match(r"^\s*(?:KSA|K\.S\.A\.|Kitzur(?:\s+(?:SHU\"A|Sh\"A|S\"A|SA|Shulchan\s+Aru(?:ch|kh)))?)\s*,?\s*\(?\s*(\d+(?::\d+)?)\b",
                 citation, re.I)
    if m:
        add(f"Kitzur Shulchan Arukh {m.group(1)}")
    # "chapter 10, Halacha 9" / "chapter 3, Law 6" -> 10:9, 3:6
    p3 = re.sub(r"\b[Cc]hapter\s+(\d+)\s*[,~]?\s*(?:Law|Halacha|Halakhah|Halachah|Halakha)\s+(\d+)", r"\1:\2", citation)
    if p3 != citation:
        add(re.sub(r"\s*~\s*", " ", p3).strip())

    out = _specific_first(out)
    return out[:MAX_CANDIDATES] if top else out


# Bounds on one citation's candidates (see candidates()); each candidate can cost a request to Sefaria.
MAX_VARIANTS = 64
MAX_CANDIDATES = 48


# Midrash Rabbah by book: the words a writer uses for the book -> Sefaria's title (bounded)
_RABBAH_BOOKS = [
    (("gen", "bereishis", "bereshit", "bereishit", "bereshis"), "Bereshit Rabbah"),
    (("ex", "shemos", "shemot"), "Shemot Rabbah"),
    (("lev", "vayikra"), "Vayikra Rabbah"),
    (("num", "bamidbar", "bemidbar"), "Bamidbar Rabbah"),
    (("deut", "devarim", "dvarim"), "Devarim Rabbah"),
    (("ruth", "rus"), "Ruth Rabbah"),
    (("esther", "esth"), "Esther Rabbah"),
    (("lam", "eichah", "eicha", "echah"), "Eikhah Rabbah"),
    (("eccl", "kohelet", "koheles", "qoh"), "Kohelet Rabbah"),
    (("song", "shir"), "Shir HaShirim Rabbah"),
]


def _specific_first(cands):
    """Stable reorder: a candidate whose locator is a strict prefix of another
    candidate's locator for the same work ("Esther 9" vs "Esther 9:20") goes
    after it, so the precise form is tried first and the truncation is only a
    fallback."""
    def split(c):
        m = re.match(r"^(.*?[A-Za-z'’)])\s*,?\s+(\d[\d:ab\-\s]*)$", c)
        if not m:
            return None, None
        return m.group(1).casefold(), [t for t in re.split(r"[:\s]+", m.group(2).strip()) if t]
    parsed = [split(c) for c in cands]
    out, deferred = [], []
    for i, c in enumerate(cands):
        head, nums = parsed[i]
        less_specific = head is not None and any(
            h == head and n is not None and len(n) > len(nums) and n[:len(nums)] == nums
            for j, (h, n) in enumerate(parsed) if j != i)
        (deferred if less_specific else out).append(c)
    return out + deferred

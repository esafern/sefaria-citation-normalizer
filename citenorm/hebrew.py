"""Hebrew-script citations: candidate Sefaria references for rules.candidates().

The same design as the English rules: propose, and let Sefaria verify. A Hebrew citation is
read as a work plus a structure:
  the work       a title of the core corpora (he_titles.json: Tanakh, Mishnah, Bavli,
                 Yerushalmi, Tosefta, Midrash Rabbah, Targumim - Sefaria's own Hebrew titles),
                 found exactly, by acronym (ב״מ = בבא מציעא, במד״ר = במדבר רבה), or by an
                 abbreviation that is the prefix of exactly one title (גיט׳ = גיטין);
  the structure  a daf with or without its side (ס״ג ע״ב, ה., דף ה), a chapter and mishnah
                 (פ״ז מ״ב, פרק ז משנה ב), or plain numbers (chapter and verse).
The structure picks the corpus: בר׳ with a daf is Berakhot, with chapter and verse Bereshit.
When the work or the structure leaves more than one reading, nothing is proposed (an
unlinked citation, never a guessed one). Each candidate is an English Sefaria reference,
checked by Sefaria like any other.
"""
import json
import os
import re

_NIQQUD = re.compile(r"[\u0591-\u05C7]")
_HEB = re.compile(r"[\u05d0-\u05ea]")
_VAL = dict(zip("אבגדהוזחטיכלמנסעפצקרשת",
                [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 200, 300, 400]))
_FINAL = str.maketrans("ךםןףץ", "כמנפצ")
_PREFIX_LETTERS = "ובדכלמשה"
_DROP = {"מס'", "מסכת", "מסכתא", "גמ'", "גמרא", "בגמ'", "בגמרא", "דף", "ספר", "בספר", "עיין", "ועיין", "ראה",
         "וראה", "עי'", "ע'", "ועי'", "במס'", "ובמס'", "במסכת", "תלמוד", "בבלי", "בבבלי", "הבבלי"}
_HINTS = {
    "mishnah": {"משנה", "משנ'", "מתני'", "מתניתין", "במשנה", "משנת"},
    "yerushalmi": {"ירושלמי", "ירוש'", "ירו'", "בירושלמי", "ירושל'", "י'"},
    "tosefta": {"תוספתא", "תוספ'", "תוספת'", "בתוספתא"},
    "targum": {"תרג'", "תרגום", "ת"},
}
_TARGUMS = {"יב\"ע": "Jonathan", "יונתן": "Jonathan", "ירוש'": "Jerusalem", "ירושלמי": "Jerusalem",
            "אונק'": "Onkelos", "אונקלוס": "Onkelos"}
_TABLE = None
# Midrash Rabbah's acronyms are a fixed set with settled meanings; by initials alone ב"ר would
# also fit Bamidbar Rabbah
_RABBAH = {'ב"ר': "Bereshit Rabbah", 'בר"ר': "Bereshit Rabbah", 'שמו"ר': "Shemot Rabbah", 'ש"ר': "Shemot Rabbah",
           'ויק"ר': "Vayikra Rabbah", 'וי"ר': "Vayikra Rabbah", 'במד"ר': "Bamidbar Rabbah", 'במ"ר': "Bamidbar Rabbah",
           'דב"ר': "Devarim Rabbah", 'קה"ר': "Kohelet Rabbah", 'שהש"ר': "Shir HaShirim Rabbah",
           'איכ"ר': "Eikhah Rabbah", 'רו"ר': "Ruth Rabbah", 'אס"ר': "Esther Rabbah", 'אסת"ר': "Esther Rabbah"}


def _norm(s):
    s = _NIQQUD.sub("", s)
    for a, b in (("\u05f3", "'"), ("\u05f4", '"'), ("\u201d", '"'), ("\u201c", '"'), ("\u2019", "'"),
                 ("\u2018", "'"), ("`", "'")):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip()


def _key(w):
    """A word without marks, final letters folded: for comparing titles."""
    return re.sub(r"['\"]", "", w).translate(_FINAL)


def number(tok, marked_only=False):
    """A Hebrew numeral's value ('ס"ג' = 63, 'טו' = 15, "ג'" = 3), or an Arabic one; else None."""
    if re.fullmatch(r"\d+", tok):
        return int(tok)
    t = tok.translate(_FINAL)
    marked = bool(re.search(r"['\"]", t))
    if marked_only and not marked:
        return None
    letters = re.sub(r"['\"]", "", t)
    if not letters or len(letters) > 4 or any(c not in _VAL for c in letters):
        return None
    vals = [_VAL[c] for c in letters]
    if vals != sorted(vals, reverse=True) and letters not in ("טו", "טז"):
        return None
    return sum(vals)


def _table():
    """base Hebrew name (as word keys) -> [(kind, English title, extra)]."""
    global _TABLE
    if _TABLE is not None:
        return _TABLE
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "he_titles.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}        # no table (a copy without the data file): no Hebrew candidates, never a crash
    t = {}
    for en, v in data.items():
        kind = v["kind"]
        extra = None
        if kind == "targum":
            extra = ("Jonathan" if "Jonathan" in en else "Jerusalem" if "Jerusalem" in en else
                     "Onkelos" if "Onkelos" in en else "Aramaic")
        for he in v["he"]:
            if re.search(r"['\"]", _norm(he).split()[-1] if _norm(he).split() else ""):
                continue         # an acronym or abbreviation as a title (ב"מ, בר'): matched by the acronym
                                 # and prefix rules against full names, never exactly - marks removed, ב"מ
                                 # would equal the abbreviation במ', and Sefaria files בר' under Genesis
                                 # though in rabbinic writing it is as often Berakhot
            words = _norm(he).replace(",", " ").split()
            # the base name: the title without its corpus word (משנה כלאים -> כלאים)
            while words and (words[0] in ("משנה", "תוספתא", "תלמוד", "ירושלמי", "ירו'", "ירוש'", "בבלי",
                                          "תרגום", "יונתן", "אונקלוס", "ירושלמי,") or words[0] == "על"):
                words = words[1:]
            if words and words[0] == "על":
                words = words[1:]
            if not words:
                continue
            k = tuple(_key(w) for w in words)
            t.setdefault(k, set()).add((kind, en, extra))
    _TABLE = {k: sorted(v) for k, v in t.items()}
    return _TABLE


def _acronym_fits(acr, words):
    """Do the acronym's letters split into prefixes of the words, in order (מו"ק = מועד קטן)?"""
    letters = _key(acr)

    def go(i, j):
        if j == len(words):
            return i == len(letters)
        for n in range(1, len(letters) - i + 1):
            if words[j].startswith(letters[i:i + n]) and go(i + n, j + 1):
                return True
        return False
    return len(words) >= 2 and go(0, 0)


def _works(tokens):
    """Readings of the work named by these tokens: [(kind, English, extra)]."""
    table = _table()
    if len(tokens) == 1 and tokens[0] in _RABBAH:
        return [("rabbah", _RABBAH[tokens[0]], None)]
    k = tuple(_key(w) for w in tokens)
    # exact, unless a word is marked as an abbreviation; a single letter with a geresh is a book's
    # number, not an abbreviation (שמואל ב')
    if k in table and not any(re.search(r"['\"]", w) and len(_key(w)) > 1 for w in tokens):
        return table[k]
    if len(tokens) == 1:
        w = tokens[0]
        if '"' in w:                                     # an acronym
            hits = [r for base, rs in table.items() if _acronym_fits(w, base) for r in rs]
            if hits:
                return sorted(set(hits))
        if w.endswith("'") or True:                      # an abbreviation: a unique title prefix
            p = _key(w)
            if len(p) >= 2:
                hits = [r for base, rs in table.items() if len(base) == 1 and base[0].startswith(p) for r in rs]
                if w.endswith("'") or len({b for b in table if len(b) == 1 and b[0].startswith(p)}) == 1:
                    return sorted(set(hits))
    elif len(tokens) == 2 and all(w.endswith("'") for w in tokens):   # two abbreviated words
        p = tuple(_key(w) for w in tokens)
        return sorted({r for base, rs in table.items() if len(base) == 2
                       and all(b.startswith(q) for b, q in zip(base, p)) for r in rs})
    return []


def _structures(tokens):
    """Possible readings of the numbers: ("daf", (n, side)), ("mishnah", (perek, mishnah)),
    ("perek", (perek,)), ("plain", numbers). "שבת צ' א'" may be a daf and its side or two plain
    numbers, so both are returned; the work decides."""
    one = _structure(tokens)
    out = [one] if one else []
    if len(tokens) == 2 and tokens[1] in ("א'", "ב'") and one and one[0] == "daf":
        plain = _structure(tokens, side_letters=False)
        if plain:
            out.append(plain)
    return out


def _structure(tokens, side_letters=True):
    """(kind of structure, numbers): 'daf' (n, side or None), 'mishnah' (perek, mishnah),
    'plain' (numbers), or None."""
    side, perek, mishnah, nums = None, None, None, []
    daf_next = False
    for i, t in enumerate(tokens):
        if t in ('ע"ג', 'ע"ד'):
            return None             # a Venice column (the Yerushalmi's pages): no mapping to halachot
        side_follows = any(x in ('ע"א', 'ע"ב') or re.fullmatch(r".+[.:]", x) for x in tokens[i + 1:])
        if t in ("דף", "דף:") or (t == "ד'" and side_follows):
            daf_next = True         # "ד' פ"ז ע"א" is daf 87a, not daf 4 and perek 7; but ד' without a page
            continue                # side is the number 4 ("תרג׳ תה׳ ד׳ א׳", Targum to Psalms 4:1)
        if daf_next:
            daf_next = False
            n = number(t)
            if n is None:
                return None
            nums.append(n)
            continue
        if t in ('ע"א', 'ע"ב'):
            side = "a" if t.endswith("א") else "b"
            continue
        if (side_letters and t in ("א'", "ב'") and nums and side is None and i == len(tokens) - 1
                and len(nums) == 1):
            side = "a" if t.startswith("א") else "b"      # "שבת צ' א'" (a daf, then its side)
            continue
        m = re.fullmatch(r"(.+?)([.:])", t)
        if m and number(m.group(1)) is not None:          # "ה." "ה:" a daf and its side
            nums.append(number(m.group(1)))
            side = "a" if m.group(2) == "." else "b"
            continue
        if t.startswith("פ") and len(t) > 1 and '"' in t and number(t[1:]) is not None:
            perek = number(t[1:])                         # פ"ז, פי"א
            continue
        if t[:1] in ("מ", "ה") and len(t) > 1 and '"' in t and number(t[1:]) is not None and perek is not None:
            mishnah = number(t[1:])                       # מ"ב, or the Yerushalmi's halacha ה"ח (only after a
            continue                                      # perek: מ"ב alone is Mishnah Berurah)
        if t in ("פרק", "פ'") and i + 1 < len(tokens):
            continue
        if t in ("משנה", "מ'", "הלכה", "ה'") and perek is not None:
            continue
        n = number(t)
        if n is not None:
            if tokens[i - 1:i] in (["פרק"], ["פ'"]):
                perek = n
            elif tokens[i - 1:i] in (["משנה"], ["מ'"], ["הלכה"], ["ה'"]) and perek is not None:
                mishnah = n
            else:
                nums.append(n)
            continue
        return None                                      # a word we can't read: no reading
    if perek is not None and mishnah is not None and not nums and side is None:
        return ("mishnah", (perek, mishnah))
    if perek is not None and mishnah is None and not nums and side is None:
        return ("perek", (perek,))
    if side is not None and len(nums) == 1 and perek is None and mishnah is None:
        return ("daf", (nums[0], side))
    if nums and perek is None and mishnah is None and side is None and len(nums) <= 3:
        return ("plain", tuple(nums))
    return None


def candidates(citation):
    """English Sefaria references a Hebrew citation may stand for; [] when it can't be read
    unambiguously."""
    if not _HEB.search(citation):
        return []
    s = _norm(citation)
    s = re.sub(r"[()\[\],;]", " ", s)
    s = re.sub(r"\bד\"ה\b.*$", "", s)                    # "s.v." and the words after it
    toks = s.split()
    hints = set()
    while toks and (toks[0] in _DROP or any(toks[0] in h for h in _HINTS.values())):
        for kind, h in _HINTS.items():
            if toks[0] in h:
                hints.add(kind)
        toks = toks[1:]
    targum = None
    if "targum" in hints and toks and toks[0] in _TARGUMS:
        targum, toks = _TARGUMS[toks[0]], toks[1:]
    for n_work in (1, 2, 3):                             # the work is the first 1-3 words
        if len(toks) <= n_work - 1:
            break
        work, rest = toks[:n_work], toks[n_work:]
        readings = _works(work)
        if not readings and n_work == 1 and work[0][0] in _PREFIX_LETTERS and len(work[0]) > 2:
            readings = _works([work[0][1:]])             # ובמס' -> במס'... ב"מ -> one prefix letter
        if not readings:
            continue
        found = []
        for st in _structures(rest):
            found += _refs(readings, st, hints, targum)
        if len(set(found)) == 1:
            return found[:1]
        if len(set(found)) > 1:
            return []                                     # two readings fit: abstain
    return []


def _refs(readings, st, hints, targum):
    kind, nums = st
    # a chapter alone ("בסנהדרין פ"ז") is as often the Bavli's chapter as the Mishnah's: only
    # when the citation says משנה
    want = {"daf": {"bavli"}, "mishnah": {"mishnah"}, "perek": {"mishnah"} if "mishnah" in hints else set(),
            "plain": {"tanakh", "rabbah", "bavli", "targum"}}[kind]
    if "yerushalmi" in hints:
        want = {"yerushalmi"} if kind in ("mishnah", "perek", "plain") else set()
    elif "tosefta" in hints:
        want = {"tosefta"} if kind in ("mishnah", "perek", "plain") else set()
    elif "mishnah" in hints:
        want = {"mishnah"} if kind in ("mishnah", "perek", "plain") else set()
    elif "targum" in hints:
        want = {"targum"} if kind == "plain" else set()
    else:
        want -= {"targum"}               # a book's targum shares its name: only when תרג׳ is written
    # a corpus that can't take these numbers isn't a reading: a daf with no side is one number,
    # the Tanakh, Midrash Rabbah and Targumim take one to three
    fits = {"bavli": len(nums) == 1, "tanakh": 1 <= len(nums) <= 3, "rabbah": 1 <= len(nums) <= 3,
            "targum": 1 <= len(nums) <= 3}
    rs = [r for r in readings if r[0] in want and (kind != "plain" or fits.get(r[0], False))]
    if targum:
        rs = [r for r in rs if r[2] == targum] or [r for r in rs if r[2] == "Onkelos" and targum == "Onkelos"]
    elif "targum" in hints:
        # no named targum: Onkelos for the Torah, else the book's own Aramaic targum
        rs = [r for r in rs if r[2] in ("Onkelos", "Aramaic")]
    titles = sorted({r[1] for r in rs})
    kinds = {r[0] for r in rs}
    if len(titles) != 1:
        if kind == "plain" and kinds == {"bavli"} and len(titles) == 1:
            pass
        return []                                         # no reading, or more than one
    t, k = titles[0], next(iter(kinds))
    if kind == "daf":
        return [f"{t} {nums[0]}{nums[1]}"]
    if kind in ("mishnah",):
        return [f"{t} {nums[0]}:{nums[1]}"]
    if kind == "perek":
        return [f"{t} {nums[0]}"]
    if k == "bavli":
        return [f"{t} {nums[0]}"] if len(nums) == 1 else []   # a daf with no side given
    return [f"{t} {':'.join(str(n) for n in nums)}"]

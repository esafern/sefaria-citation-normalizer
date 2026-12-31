#!/usr/bin/env python3
"""Offline regression tests for the normalizer: no network.

Every case here came from a real failure found with the web-pairs test set or the
benchmark (2026-11-23/24). Two kinds:

  GUARD:      citenorm.resolve._keeps_all_words(source, canonical_title) must accept
              same-name-different-spelling and reject anything that changes meaning.
  CANDIDATES: citenorm.rules.candidates(raw) must (or must not) propose a string.

Run: python3 test_rules_offline.py   (exit 1 on any failure)

No network, and none of the user's caches: the suite runs on a stand-in title list in a temporary
CITENORM_CACHE, and any request to Sefaria or elsewhere fails the run (audit 2026-12-20, S3: the
GUESSED cases reached _has_responsa, which downloaded Sefaria's title list when it wasn't cached).
"""
import atexit
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.request

_CACHE = tempfile.mkdtemp(prefix="citenorm-rules-test-")
atexit.register(shutil.rmtree, _CACHE, True)
os.environ["CITENORM_CACHE"] = _CACHE
# the list must pass resolve._MIN_TITLES; no case depends on a real title (checked: the same results
# with Sefaria's whole list)
with open(os.path.join(_CACHE, "titles.json"), "w", encoding="utf-8") as _f:
    json.dump({"books": [f"Stand-in Work {i}" for i in range(10000)]}, _f)


def _no_network(*args, **kwargs):
    raise RuntimeError(f"test_rules_offline.py made a network request: {args[:1]!r}")


urllib.request.urlopen = _no_network
import citenorm.resolve as _R  # noqa: E402
_R._get_json = _no_network

from citenorm.resolve import _keeps_all_words, _book_group, _guessed_something, _convention_used, _guard_reason, _guess_reason
from citenorm.rules import candidates
from benchmark import classify

# (source, canonical title, should accept?, why)
GUARD = [
    ('S"A', "S.S.", False, "a quoted acronym is one word (S\"A is not Song of Songs)"),
    ('Rash"i on Genesis', "Rashi on Genesis", True, "Rash\"i = Rashi"),
    # 2026-11-30: look-alikes the skeleton couldn't separate
    ("Orach", "Rokeach", False, "leading vowel"),
    ("Ohel", "Hall", False, "leading vowel"),
    ("Tosfot Berakhot", "Tosefta Berakhot", False, "final vowel"),
    ("Mishnah Bovo Kamo", "Mishnah Bava Kamma", True, "Ashkenazi o for a in short words"),
    ("Rambam, hilkhos Yesodei haTorah", "Rambam, Hilkhot Yesodey haTorah", True, "final y is a vowel"),
    ("Makos", "Makhsh.", False, "a loose tractate shape needs a real tractate name on one side"),
    ("Likkutei Torah, Massei", "Likkutei Torah, Matot", False, "Massei and Matot share a loose shape"),
    ("Megilla", "Megillah", True, "silent final h"),
    ("Shabbos", "Shabbat", True, "kamatz a/o in a longer word"),
    # tractate names, loosely but only against the 63 (and only when one fits)
    ("Yuma", "Yoma", True, "u/o in a tractate name"),
    ("Kiddusin", "Kiddushin", True, "s/sh in a tractate name"),
    ("Baba Mesia", "Bava Metzia", True, "s/tz in a tractate name"),
    ("Kelim", "Kilayim", False, "two tractates fit: strict"),
    ("Kallah", "Challah", False, "kaf vs chet still"),
    # 2026-11-29: book names matched loosely, but only against the Tanakh's Hebrew names
    ("Yirmiya", "Jeremiah", True, "Yirmiya = Yirmiyahu"),
    ("Yechezkayl", "Ezekiel", True, "a respelled Yechezkel"),
    ("Yereim", "Jeremiah", False, "Yirmiyahu's skeleton, not its ending (Sefer Yereim)"),
    ("Yehashaya", "Yehoshua", False, "Yehoshua's skeleton, not its ending"),
    ("Shmita", "Shemot", False, "Shemot's skeleton, but a final vowel (Shemitah is not Exodus)"),
    ("Maharam Shik", "Maharam on Sukkah", False, "Sukkah's loose shape, not its final vowel"),
    ("Ezer", "Ezra", False, "under 6 letters: Even HaEzer is not Ezra"),
    ("Yad Malachi", "Malachi", False, "Malachi is left out (Yad Malachi)"),
    # a section the writer named implies the Shulchan Arukh; repeated words keep their order
    ("Kaf Hachayim Orach Chayim", "Kaf HaChayim on Shulchan Arukh, Orach Chayim", True, "OC named"),
    ("Kaf Hachayim", "Kaf HaChayim on Shulchan Arukh, Orach Chayim", False, "no section named"),
    ("Aruch Hashulchan", "Shulchan Arukh", False, "still a reorder"),
    # spelling / casing only: accept
    ("Berakoth", "Berakhot", True, "academic spelling"),
    ("Kesubos", "Ketubot", True, "Ashkenazi s for tav"),
    ("Bava Metziah", "Bava Metsia", True, "tz/ts, final h"),
    ("Mo'ed Qatan", "Moed Katan", True, "q/k, apostrophe"),
    ("Tosfot Avodah Zarah", "Tosafot on Avodah Zarah", True, "connector 'on' may be added"),
    ("Yad, Yesodey Hatorah", "Rambam, Yesodey haTorah", True, "Rambam name group"),
    ("Rosh Ha-Shanah", "Rosh Hashanah", True, "hyphenated article"),
    ("Kav HaYosher , chapter", "Kav HaYashar", False, "accepted loss: yosher/yashar vowel patterns differ; the looser match that allowed it also made Deot = Deut"),
    ("Rambam, Hilchot Eidus", "Rambam, Hilchot Edut", True, "Ashkenazi vowels"),
    ("Rambam, Hilchot Tfila", "Rambam, Hilchot Tefilah and Birkat Kohanim", True, "MT compound title"),
    ("Abarbanel on Genesis", "Abarbanel on Torah, Genesis", True, "'on Torah,' structure"),
    ("Guide for the Perplexed, Introduction", "Guide for the Perplexed", True, "source may drop 'Introduction'"),
    # dropped words: reject
    ("Kaf Hachaim Palagi", "Kaf HaChayim on Shulchan Arukh, Orach Chayim", False, "drops the author"),
    ("Kaf Hachaim YD", "Kaf HaChayim on Shulchan Arukh, Orach Chayim", False, "drops the section"),
    ("Maharik. Tosfot Avodah Zarah", "Avodah Zarah", False, "drops the commentary layer"),
    ("Sefer Hamitzvot Lav", "Sefer HaMitzvot, Shorashim", False, "drops Lav"),
    ("Hamitzvot of Rambam", "Sefer Hamitzvot of Rasag", False, "wrong author"),
    ("Hilchot Berachot", "Berachot", False, "'hilchot' is not droppable (would become Bavli/Mishnah)"),
    # added words / numbers / order: reject
    ("Moreh Nevuchim", "Guide for the Perplexed, Prefatory Remarks", False, "adds a section"),
    ("Aruch Hashulchan", "Arukh HaShulchan, Yoreh De'ah", False, "picks a section"),
    ("Shmuel", "I Samuel", False, "picks I vs II"),
    ("MB IN", "MB, Introduction", False, "adds Introduction"),
    ("HaIkkarim", "Sefer HaIkkarim, Introduction", False, "adds Introduction"),
    ("Yesodei Hatorah", "Sefer Yesodei HaTorah", False, "'Sefer' may not be added: different book"),
    ("Pirkei Avot, Commentary on", "German Commentary on Pirkei Avot", False, "prefixes another work"),
    ("Aruch Hashulchan YD", "Shulchan Aruch YD", False, "reordered words = different book"),
    ("Guide for the Perplexed, part", "Guide for the Perplexed, Part 1", False, "adds a number"),
    ("Rambam, Hilchot Tfila", "Rambam, Hilchot Teshuva", False, "different section"),
    ("Bekhorot", "Berakhot", False, "similar spelling, different tractate"),
    # transliteration collisions found in the full web run (2026-11-25)
    ("Challah", "Tractate Kallah", False, "chet vs kaf"),
    ("Deot", "Deut", False, "De'ot (Rambam) is not Deut(eronomy)"),
    ("Kilayim", "Mishnah Kelim", False, "different tractates"),
    ("Edus", "Mishnah Eduyot", False, "Edut vs Eduyot"),
    ("Rambam, Hilchot Megillah", "Rambam, Hilchot Me'ilah", False, "Megillah vs Me'ilah"),
    ("Bartenura Shabbat", "Bartenura on Sheviit", False, "Shabbat vs Sheviit"),
    ("Ibn Ezra on Eikha", "Ibn Ezra on Mikha", False, "Eicha vs Micha"),
    ("Mishna Orlah", "Mishneh Torah", False, "Mishnah vs Mishneh, Orlah vs Torah"),
    ("Rambam", "Yad.", False, "Yad. is tractate Yadayim"),
    ("Rambam, Hilchot Eidus", "Rambam, Hilchot Edut", True, "tzere ei = e"),
    ("Meshech Chochma (Vaera", "Meshech Chochma, Vayera", False, "Va'era vs Vayera: different parashot"),
    ("Hilchos Torah", "Hilchos Talmud Torah", False, "'Talmud' may only be added as a leading corpus word"),
    ("Torah Babylonian Talmud, Yevamot", "Talmud Yevamot", False, "'Torah' dropped"),
    ("Yevamot", "Talmud Yevamot", True, "leading corpus word may be added"),
    ("Kaf Hachaim", "Kaf HaChayim", True, "Chaim = Chayim"),
    ("Rabbeinu Bachya", "Rabbeinu Bahya", True, "academic h for chet"),
    ("Ohr HaChaim on Exodus", "Or HaChaim on Exodus", True, "silent h: Ohr = Or"),
    ("Yad", "Yah", False, "short words still need to match"),
    ("Ibn Ezra to", "Ibn Ezra on Ezra", False, "a word once in the source, twice in the title: the book of Ezra added"),
    ("Ibn Ezra on Ezra", "Ibn Ezra on Ezra", True, "twice in both"),
]

# (raw, string that MUST be among candidates, or None) and (raw, string that must NOT be)
MUST = [
    # a number or a daf in closing parentheses (2026-12-27)
    ("Hilchos Teshuvah, 3(8)", "Hilchot Teshuvah, 3:8"),
    ("Talmud, (Sukka 52b)", "Sukka 52b"),
    ("Menachos 10 (5)", "Menachot 10:5"),
    ("Beraishis 33 (14)", "Genesis 33:14"),
    # the casing fix keeps the locator whole (audit 2026-12-15, finding 12: it gave "4: 2")
    ("Chovot Halevavot 4:2", "Chovot HaLevavot 4:2"),
    # works with their own numbering (2026-12-02)
    ("Chinuch 253", "Sefer HaChinukh 253"),
    ("Sefer HaChinukh in 243:1", "Sefer HaChinukh 243:1"),
    ("Sefer HaMitzvoth, Prohibition 10", "Sefer HaMitzvot, Negative Commandments 10"),
    ("Sefer HaMitzvos, Shoresh 2", "Sefer HaMitzvot, Shorashim 2"),
    ("Midrash Rabba Gen. 56:3", "Bereshit Rabbah 56:3"),
    ("Moreh Nevukhim I:18", "Moreh Nevukhim 1:18"),
    ("More Nevuhim 3;41", "More Nevuhim 3:41"),
    ("KSA 139:7", "Kitzur Shulchan Arukh 139:7"),
    ("Mishneh Torah, Laws of Kings, chapter 3, Law 6", "Mishneh Torah, Laws of Kings, 3:6"),
    # a siman past 427 can only be Orach Chayim; the Rema is the Shulchan Arukh's text
    ("Rama 690:17", "Shulchan Arukh, Orach Chayim 690:17"),
    ("Shulchan Aruch 608.2", "Shulchan Arukh, Orach Chayim 608:2"),
    ("Aruch Hashulchan 529:4", "Arukh HaShulchan, Orach Chaim 529:4"),
    ("Rama Yoreh De'ah 2:5", "Shulchan Aruch Yoreh Deah 2:5"),
    # Hebrew script (citenorm/hebrew.py)
    ("גיט׳ ס״ג ע״ב", "Gittin 63b"),
    ("כלא׳ פ״ז מ״ב", "Mishnah Kilayim 7:2"),
    ("בר׳ פ״ט מ״ב", "Mishnah Berakhot 9:2"),
    ("בר׳ כ״ד ע״ב", "Berakhot 24b"),
    ("ב״ר מ״ד", "Bereshit Rabbah 44"),
    ("תרג׳ יב״ע בר׳ י״ח א׳", "Targum Jonathan on Genesis 18:1"),
    ("שמואל ב׳ ח, ד", "II Samuel 8:4"),
    ("ירוש׳ שקל׳ פ״ה ה״ח", "Jerusalem Talmud Shekalim 5:8"),
    ("בזבחים ד' פ\"ז ע\"א", "Zevachim 87a"),
    ("משנה כלאים פ\"ז", "Mishnah Kilayim 7"),
    ("תרג׳ תה׳ ד׳ א׳", "Aramaic Targum to Psalms 4:1"),
    ("קוה״ר ד׳ א׳", "Kohelet Rabbah 4:1"),
    ('EH"E 21', 'E"H 21'),
    ('Shu"A EH"E 177', 'Shulchan Arukh, Even HaEzer 177'),
    ("yora daiya 240.17", "Yoreh Deah 240:17"),
    ("Shulhan Arukh O'h 101:2", "Shulhan Arukh OC 101:2"),
    ("Orah Hayyim 196:1", "Orach Chayim 196:1"),
    ('SH"A Y"D 91:1', 'S"A Y"D 91:1'),
    ("Shabbat (23a", "Shabbat 23a"),
    ("Kitzur Shulchan Aruch, chapter 2, \u00b6 3", "Kitzur Shulchan Aruch 2:3"),
    ("Mishnah Sanhedrin chap. 10 mishna 3", "Mishnah Sanhedrin 10:3"),
    ("Hoshea' 14:2", "Hoshea 14:2"),
    ("Koheles Rabbah 7:16", "Kohelet Rabbah 7:16"),
    ("SA Yoreh Deah 69:16", "Shulchan Arukh, Yoreh Deah 69:16"),
    ("Hilchos Eidus 4:1", "Rambam, Hilchot Eidus 4:1"),
    ("Ohr HaChaim to Shemot 23:2", "Ohr HaChaim on Exodus 23:2"),
    ('B"M 59b', "Bava Metzia 59b"),
    ("BT Yoma 35b", "Yoma 35b"),
    ("Tehillim 23:1", "Psalms 23:1"),
    ("Shmuel A 9:2", "I Samuel 9:2"),
    ("Sh'muel B 15:4", "II Samuel 15:4"),
    ("Samuel 1 13:1", "I Samuel 13:1"),
    ("Magen Avraham OC 189:1", "Magen Avraham 189:1"),
    ("MT, Kings and Wars 11.1", "Mishneh Torah, Kings and Wars 11:1"),
    ("Pirkei Avot 4:5:7", "Pirkei Avot 4:5"),
    ("Esther 9:20f", "Esther 9:20"),
    ("Deuteronomy 5:6-21. Myth 3", "Deuteronomy 5:6-21"),
    ("I Chronicles 1:]43-54", "I Chronicles 1:43-54"),
    ("Mishpatim 5776", "Mishpatim"),
    ("Masechet Ta'anit 4 3", "Ta'anit 4:3"),
    ("Mishneh Torah Hilchos Melachim uMilchamot 11:1][1", "Mishneh Torah Hilchos Melachim uMilchamot 11:1"),
    ("Mishnah of Tractate Chagigah", "Mishnah Chagigah"),
]
MUST_NOT = [
    ("Vayikra Rabba 6:5(6", "Vayikra Rabba 6:56", "never splice two numbers"),
    ("Sefer Hamitzvos #301", "Sefer HaMitzvot, Negative Commandments 301", "no part named: positive or negative?"),
    ("Shulchan Aruch 294:2", "Shulchan Arukh, Orach Chayim 294:2", "294 is in every section: no inference"),
    ("ירוש׳ בר׳ פ״ב ה׳ ע״ג", "Jerusalem Talmud Berakhot 2:73", "a Venice column, not halacha 73"),
    ("בזבחים ד' פ\"ז ע\"א", "Zevachim 4a", "ד' is daf: 87a"),
    ("בבבלי בסנהדרין פ\"ז", "Mishnah Sanhedrin 7", "a chapter alone is as often the Bavli's"),
    ("בר׳ י״ח א׳", "Berakhot 18a", "Berakhot 18a or Genesis 18:1: abstain"),
    ("בר׳ י״ח א׳", "Genesis 18:1", "Berakhot 18a or Genesis 18:1: abstain"),
    ("ב״ר מ״ד", "Genesis 44", "ב\"ר is Bereshit Rabbah"),
    ("Mishnah of Tractate Chagigah", "Chagigah", "dropping 'Mishnah' linked the Bavli"),
    ("Yalkut Shimoni 1046", "Yalkut Shimoni", "only number stripped -> Sefaria picks a volume"),
    ("Vayigash 5", "Vayigash", "only number stripped -> parasha range"),
    ("Theodicy Tosafos ( Kesubos 30b sv. din )", "Kesubos 30b", "paren unwrap dropped Tosafos"),
    ("Rabbeinu Yonah 3:5", "Rabbeinu Jonah 3:5", "book-name map applied to a person"),
    ("Shmuel 23:8", "I Samuel 23:8", "no I/II marker: must not guess"),
    ("Exodus 15:1b-18", "Exodut 15:1-18", "(cosmetic) only Ashkenazi endings, never English words"),
    ("Melachim 1:5", "I Kings 5", "'1:5' is chapter:verse, not a book marker"),
    ("Mishneh Torah Hilchos Melachim uMilchamot 11:1][1", "Mishneh Torah Hilchos Melachim uMilchamot 11:11", "footnote marker spliced into the locator"),
    ("Kesef Mishneh on Hilchos Teshuva 2:5", "Mishneh Torah, Repentance 2:5", "the Hilchot rewrite dropped the commentator"),
    ("Hasagot HaRa'avad; Hilchos Teshuvah 6:5", "Mishneh Torah, Repentance 6:5", "the Hilchot rewrite dropped the commentator"),
    ("Psalm 9 (10)", "Psalm 9:10", "in Psalms a chapter in parentheses is the other numbering"),
]
# (raw, a candidate that must come BEFORE another)
ORDER = [
    ("Esther 9:20f", "Esther 9:20", "Esther 9"),
    ("Pirkei Avot 4:5:7", "Pirkei Avot 4:5", "Pirkei Avot 4"),
    # a number in closing parentheses is read as the unclosed one: before the trimmed form
    ("Menachos 10 (5)", "Menachot 10:5", "Menachot 10"),
    ("Beraishis 33 (14)", "Genesis 33:14", "Genesis 33"),
]
# Rewrites that stack must not blow up (audit 2026-12-15, finding 1): each of these took from seconds
# to minutes and gave hundreds of candidates (one request to Sefaria each) before the memo and caps.
BOUNDS = [
    'see Koheles to Shemos\' (B"M 2 3',
    "see " + "Koheles to " * 15 + 'Shemos\' (B"M 2 3',
    " on ".join("ABCDEFGHIJKLM") + " 1:2",
    # Repeated words, up to the demo's and the API's input lengths (audit 2026-12-24).
    "Rambam " * 14 + "x",
    "Rambam " * 16 + "x",
    "Rambam " * 42 + "x",
    "Hil " * 50 + "1x",
    "Yad " * 50 + "1!",
    "Laws of " * 25 + "3?",
    "Mishneh Torah, " * 13 + "1a",
    "Mishneh Torah, " * 20 + "1a",
]
# results that guess something the citation never said (resolve._guessed_something)
# An alias matched by spelling that stands for one part of a work (_alias_picks_a_part)
ALIAS_PART = [
    ("Tosefta Kelim", "Tosefta Keilim", "https://www.sefaria.org/Tosefta_Kelim_Kamma.5.7", True),
    ("Rambam, Hilchot Edut", "Rambam, Hilchot Edut", "https://www.sefaria.org/Mishneh_Torah,_Testimony.4.1", False),
    ("Kesubos", "Ketubot", "https://www.sefaria.org/Ketubot.30b", False),
]

GUESSED = [
    ("Rama 690:17", "https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.690.17", False),
    ("Shulchan Aruch 294:2", "https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.294.2", True),
    # Hebrew structure marks (Sefaria read these as written into Genesis)
    ("בר׳ כ״ד ע״ב", "https://www.sefaria.org/Genesis.24.72", True),
    ("בר׳ פ״ט מ״ב", "https://www.sefaria.org/Genesis.9.42", True),
    ("ברכות כ״ד ע״ב", "https://www.sefaria.org/Berakhot.24b", False),
    ("ירוש׳ כלא׳ פ״א כ״ז ע״א", "https://www.sefaria.org/Jerusalem_Talmud_Kilayim.1.3.2", False),
    ("ברכות פ״ט מ״ב", "https://www.sefaria.org/Mishnah_Berakhot.9.2", False),
    ("מ״ב סימן א", "https://www.sefaria.org/Mishnah_Berurah.1", False),
    # "<midrash> to <verse>": the numbers are the verse, not the midrash's section (Jastrow)
    ("Ruth R. to II, 15", "https://www.sefaria.org/Ruth_Rabbah.2.15", True),
    ("Midr. Till. to Ps. CXVIII, 20", "https://www.sefaria.org/Midrash_Tehillim.118.20", True),
    ("Rashi to Devarim 21:27", "https://www.sefaria.org/Rashi_on_Deuteronomy.21.27", False),
    ("Gen. R. s. 96", "https://www.sefaria.org/Bereshit_Rabbah.96", False),
    ("on II Samuel 8:4", "https://www.sefaria.org/II_Samuel.8.4", False),
    ("Koh. R. to VI, 1", "https://www.sefaria.org/Kohelet_Rabbah.6.1", False),
    ("Biur Halachah to 553:2", "https://www.sefaria.org/Biur_Halacha.553.2", False),
    ("Kaf Hachayim OC 23:1", "https://www.sefaria.org/Kaf_HaChayim_on_Shulchan_Arukh,_Orach_Chayim.23.1", False),
    ("Kaf Hachayim Yore Dea 23:1", "https://www.sefaria.org/Kaf_HaChayim_on_Shulchan_Arukh,_Yoreh_De'ah.23.1", False),
    ("Brakhot 11:13", "https://www.sefaria.org/Berakhot.11a.13", True),
    ("Megilla (9:22", "https://www.sefaria.org/Megillah.9a.22", True),
    ("Shabbat 31a", "https://www.sefaria.org/Shabbat.31a", False),
    ("Kaf HaHayim 92:8", "https://www.sefaria.org/Kaf_HaChayim_on_Shulchan_Arukh,_Orach_Chayim.92.8", True),
    ("Kaf Hachaim OC 103:5", "https://www.sefaria.org/Kaf_HaChayim_on_Shulchan_Arukh,_Orach_Chayim.103.5", False),
    ("Magen Avraham 189:1", "https://www.sefaria.org/Magen_Avraham.189.1", False),
    # the section named in Hebrew (Hebrew Wikipedia's template; 2026-12-13)
    ('שולחן ערוך, אורח חיים, סימן רע"א, סעיף א\'', "https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.271.1", False),
    ('בחו"מ סי\' ל"ז ס"ט', "https://www.sefaria.org/Shulchan_Arukh,_Choshen_Mishpat.37.9", False),
    ('שולחן ערוך יו״ד רפ״ט', "https://www.sefaria.org/Shulchan_Arukh,_Yoreh_De'ah.289", False),
    ('שולחן ערוך סימן רע"א', "https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.271", True),
    ('אורחות חיים רע"א', "https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.271", True),   # a different word
]
# which ambiguity convention a result relies on ("strict" mode declines these)
CONVENTION = [
    ("yora daiya 240.17", "https://www.sefaria.org/Shulchan_Arukh,_Yoreh_De'ah.240.17", "bare_section"),
    ("Orah Hayyim 196:1", "https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.196.1", "bare_section"),
    ("YD 289", "https://www.sefaria.org/Shulchan_Arukh,_Yoreh_De'ah.289", "bare_section"),
    ("Shulchan Aruch YD 289", "https://www.sefaria.org/Shulchan_Arukh,_Yoreh_De'ah.289", None),
    ("Kilayim 9:3", "https://www.sefaria.org/Mishnah_Kilayim.9.3", "mishnah"),
    ("Mishnah Kilayim 9:3", "https://www.sefaria.org/Mishnah_Kilayim.9.3", None),
    ("Ber 9", "https://www.sefaria.org/Berakhot.9", "short_alias"),
    ('B"M 59b', "https://www.sefaria.org/Bava_Metzia.59b", None),
    ("Berakhot 9a", "https://www.sefaria.org/Berakhot.9a", None),
    ('או"ח סימן רע"א', "https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.271", "bare_section"),
    ('שולחן ערוך, אורח חיים, סימן רע"א', "https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.271", None),
]
# Structure checks (resolve._no_text_reason, _part_reason, _chapter_daf_reason), from the
# 2026-12-02 mislink review; shapes and schemas cut down from Sefaria's answers of 2026-12-08
_SHAPE_MB = {"title": "Mishnah Berakhot", "book": "Mishnah Berakhot", "chapters": [5, 8, 6, 7, 5, 8, 5, 8, 5]}
_SHAPE_TANCHUMA = {"title": "Midrash Tanchuma, Vaetchanan", "book": "Midrash Tanchuma", "chapters": [1, 1, 1, 1, 1, 1]}
_SHAPE_BEKHOROT = {"title": "Bekhorot", "book": "Bekhorot", "chapters": [0, 0, 12, 22, 19]}
_SHAPE_LM = {"title": "Likutei Moharan", "book": "Likutei Moharan",
             "chapters": [[3, 11, 4], [4, 2, 3, 5, 3, 2, 4, 15, 7]]}
NO_TEXT = [
    ("https://www.sefaria.org/Mishnah_Berakhot.2.25", _SHAPE_MB, False, "Sefaria has no text at 2:25"),
    ("https://www.sefaria.org/Mishnah_Berakhot.2.8", _SHAPE_MB, False, None),
    ("https://www.sefaria.org/Mishnah_Berakhot.2.4-25", _SHAPE_MB, False, None),   # the start decides
    ("https://www.sefaria.org/Midrash_Tanchuma,_Vaetchanan.2.2", _SHAPE_TANCHUMA, False, "Sefaria has no text at 2:2"),
    ("https://www.sefaria.org/Bekhorot.1", _SHAPE_BEKHOROT, True, "Sefaria has no text at daf 1"),
    ("https://www.sefaria.org/Bekhorot.2", _SHAPE_BEKHOROT, True, None),
    ("https://www.sefaria.org/Bekhorot.2b.22", _SHAPE_BEKHOROT, True, None),
    ("https://www.sefaria.org/Bekhorot.2b.23", _SHAPE_BEKHOROT, True, "Sefaria has no text at 2b:23"),
    ("https://www.sefaria.org/Likutei_Moharan.2.25", _SHAPE_LM, False, "Sefaria has no text at 2:25"),
    ("https://www.sefaria.org/Likutei_Moharan.2.8.15", _SHAPE_LM, False, None),
    ("https://www.sefaria.org/Likutei_Moharan.1.3.5", _SHAPE_LM, False, "Sefaria has no text at 1:3:5"),
    ("https://www.sefaria.org/Mishnah_Berakhot.2.25", {"isComplex": True, "chapters": []}, False, None),
]


def _node(title, depth, types, default=False):
    n = {"titles": [{"lang": "en", "text": title, "primary": True}], "depth": depth, "addressTypes": types}
    if default:
        n = {"default": True, "key": "default", "depth": depth, "addressTypes": types}
    return n


_SCHEMA_CA = {"nodes": [_node("Author's Introduction", 1, ["Integer"]), _node("", 2, ["Integer", "Siman"], True),
                        _node("Shabbat and Festivals", 2, ["Integer", "Siman"])]}
_SCHEMA_LM = {"nodes": [_node("Introduction", 1, ["Integer"]), _node("", 3, ["Integer"] * 3, True),
                        _node("Part II", 3, ["Integer"] * 3), _node("Additions from Manuscript", 2, ["Integer"] * 2)]}
_SCHEMA_MESILAT = {"nodes": [_node("Introduction", 1, ["Integer"]), _node("", 2, ["Chapter", "Integer"], True)]}
_SCHEMA_PR = {"nodes": [_node("", 2, ["Integer", "Section"], True), _node("Supplement A", 2, ["Integer", "Section"]),
                        _node("Supplement B", 1, ["Integer"])]}
# sibling shapes: Chayei Adam's Shabbat and Festivals (155 klalim; the default has 69), Pesikta
# Rabbati's Supplement A (4 sections; the default has 47)
_SIBLINGS = {"Shabbat and Festivals": {"length": 155, "chapters": [12, 9, 27, 5, 23] + [8] * 150},
             "Supplement A": {"length": 4, "chapters": [5, 12, 7, 8]}}
# (raw, url, schema, default part's length, rejected?)
PART = [
    ("Chaye Adam 67:8", "https://www.sefaria.org/Chayyei_Adam.67.8", _SCHEMA_CA, 69, True),
    ("Nishmas Adam 20:2", "https://www.sefaria.org/Nishmat_Adam.20.2", _SCHEMA_CA, 68, True),
    ("Chaye Adam 67:9", "https://www.sefaria.org/Chayyei_Adam.67.9", _SCHEMA_CA, 69, False),   # Shabbat 67 has 8
    ("Chaye Adam 67:8", "https://www.sefaria.org/Chayyei_Adam.67.8", _SCHEMA_CA, 200, False),  # a smaller sibling
    ("Pesikta Rabbati 3:1", "https://www.sefaria.org/Pesikta_Rabbati.3.1", _SCHEMA_PR, 47, False),
    ("Likutei Moharan 2:6", "https://www.sefaria.org/Likutei_Moharan.2.6", _SCHEMA_LM, 286, False),
    ("Likutei Moharan II:5", "https://www.sefaria.org/Likutei_Moharan.2.5", _SCHEMA_LM, 286, True),
    ("Likutei Moharan Tinyana 5", "https://www.sefaria.org/Likutei_Moharan.5", _SCHEMA_LM, 286, True),
    ("Mesilat Yesharim 3", "https://www.sefaria.org/Mesilat_Yesharim.3", _SCHEMA_MESILAT, 27, False),
    ("Genesis 1:1", "https://www.sefaria.org/Genesis.1.1", {"depth": 2, "addressTypes": ["Perek", "Pasuk"]}, 50, False),
]
_SCHEMA_TALMUD = {"depth": 2, "addressTypes": ["Talmud", "Integer"]}
CHAPTER_DAF = [
    ("Yoma Chapter 2", _SCHEMA_TALMUD, True),
    ("Bava Kama Chapter 8", _SCHEMA_TALMUD, True),
    ("Shabbos perek 2", _SCHEMA_TALMUD, True),
    ("Berakhot chapter 1, 2a", _SCHEMA_TALMUD, False),
    ("Yoma 2", _SCHEMA_TALMUD, False),
    ("Mishnah Yoma Chapter 2", {"depth": 2, "addressTypes": ["Perek", "Mishnah"]}, False),
]
# --explain: the reasons given in plain words
REASONS = [
    (_guard_reason, ("Kaf Hachaim Palagi", "Kaf HaChaim"), "drops 'Palagi'"),
    (_guard_reason, ("Shmuel", "Shmuel I"), "adds 'I'"),
    (_guard_reason, ("Aruch Hashulchan YD", "Shulchan Aruch YD"), "changes the word order"),
    (_guard_reason, ("Guide for the Perplexed, part", "Guide for the Perplexed, Part 1"), "adds the number 1"),
    (_guard_reason, ("Berakoth", "Berakhot"), None),
    (_guess_reason, ("Brakhot 11:13", "https://www.sefaria.org/Berakhot.11a.13"),
     "it picks a side of the Talmud page (a or b) the citation doesn't give"),
]
# scoring
# The web-pairs scorer's label-noise rule (pipeline/web_pairs._layer_noise): (raw, ours, gold, noise?)
LAYER = [
    # the writer named Tosafot (as "Tosfos") and we linked it; the link went to the daf
    ("Tosfos Berachos 60b", "https://www.sefaria.org/Tosafot_on_Berakhot.60b", "Berakhot 60b:2", True),
    ("Tosefos to Taanis 9a", "https://www.sefaria.org/Tosafot_on_Taanit.9a", "Taanit 9a:1", True),
    # the writer named no work; we followed the convention and the link went to the Tur
    ("YD 124:1", "https://www.sefaria.org/Shulchan_Arukh,_Yoreh_De'ah.124.1", "Tur, Yoreh De'ah 124:1", False),
    # the writer named Tosafot and we dropped it: still wrong
    ("Tosfot Avodah Zarah 11a", "https://www.sefaria.org/Avodah_Zarah.11a", "Tosafot on Avodah Zarah 11a:1", False),
]

SCORE = [
    ("https://www.sefaria.org/Shabbat.88", "Shabbat 88a", "coarser"),
    ("https://www.sefaria.org/Bava_Metzia.85b", "Bava Metzia 85a:23-85b:1", "coarser"),
    ("https://www.sefaria.org/Leviticus.13.12-13", "Leviticus 13:12", "coarser"),
    ("https://www.sefaria.org/Mishneh_Torah,_Marriage.1.1", "Mishneh Torah, Marriage 1", "finer"),
    ("https://www.sefaria.org/Shabbat.88", "Shabbat 89a", "WRONG"),
    ("https://www.sefaria.org/Genesis.1.27", "Genesis 1:2", "WRONG"),
]


# A clean "<work> (<daf><side>)" read by Sefaria as the whole daf or a range: narrowed to the side
# named, only when the answer contains it (#164). (citation, Sefaria's answer, expected or None)
NAMED_SIDE = [
    ("Shabbat (23a)", "https://www.sefaria.org/Shabbat.23", ("Shabbat 23a", "https://www.sefaria.org/Shabbat.23a")),
    ("Berachos (44b)", "https://www.sefaria.org/Berakhot.44", ("Berachos 44b", "https://www.sefaria.org/Berakhot.44b")),
    ("Sanhedrin (59b)", "https://www.sefaria.org/Sanhedrin.59b-60a",
     ("Sanhedrin 59b", "https://www.sefaria.org/Sanhedrin.59b")),
    ("Rashi on Gittin (67b)", "https://www.sefaria.org/Rashi_on_Gittin.67b-68a",
     ("Rashi on Gittin 67b", "https://www.sefaria.org/Rashi_on_Gittin.67b")),
    # already the side named; another daf; a range without the side; deeper than a daf
    ("Yoma (88a)", "https://www.sefaria.org/Yoma.88a", None),
    ("Shabbat (23a)", "https://www.sefaria.org/Shabbat.24", None),
    ("Sanhedrin (59a)", "https://www.sefaria.org/Sanhedrin.59b-60a", None),
    ("Sanhedrin (60b)", "https://www.sefaria.org/Sanhedrin.59b-60a", None),
    ("Shabbat (23a)", "https://www.sefaria.org/Shabbat.23a.5-23b.2", None),
    # not a daf alone in the parentheses
    ("Talmud (Sanhedrin 91b)", "https://www.sefaria.org/Sanhedrin.91", None),
    ("Shabbat 23a", "https://www.sefaria.org/Shabbat.23", None),
    ("Genesis (23)", "https://www.sefaria.org/Genesis.23", None),
]


def _named_side_search():
    """_search takes the side only when Sefaria gives that side of the same work (stand-in
    answers), and keeps its first answer otherwise."""
    import urllib.parse
    answers = {"Shabbat (23a)": "Shabbat.23", "Shabbat 23a": "Shabbat.23a",
               "Sanhedrin (59b)": "Sanhedrin.59b-60a", "Sanhedrin 59b": "Bogus_Sanhedrin.59b",
               "Yoma (21a)": "Yoma.21"}

    def get(path, timeout=15):
        q = urllib.parse.unquote(path.split("/api/name/", 1)[-1])
        return {"is_ref": True, "url": answers[q]} if q in answers else {"is_ref": False, "completions": []}
    saved = _R._get_json, _R._structure_reason
    _R._get_json, _R._structure_reason = get, (lambda *a, **k: None)
    fails = []
    try:
        for cit, want in [("Shabbat (23a)", "Shabbat.23a"), ("Sanhedrin (59b)", "Sanhedrin.59b-60a"),
                          ("Yoma (21a)", "Yoma.21")]:
            got = _R.resolve(cit, polite=0)
            if got != f"{_R.BASE}/{want}":
                fails.append(f"NAMED_SIDE search {cit!r}: {got}, expected {want}")
    finally:
        _R._get_json, _R._structure_reason = saved
    return fails


def _compare_budget_case():
    """The title-list pass's word matches per citation are bounded by COMPARE_BUDGET (audit
    2026-12-27, item 1; kept private until the demo archive 8cdf70e0 was live): a citation whose
    first word 200,000 titles share would need over 450,000 matches, so it is left unlinked, the
    budget named as the reason, in a few seconds. Sefaria stood in: never a reference."""
    import resource
    saved = _R._TITLE_INDEX, _R._get_json
    _R._TITLE_INDEX = {_R._skeleton("alpha"): [f"Alpha Standin Title Number{i}" for i in range(200_000)]}
    _R._get_json = lambda path, timeout=15: (_R._spend(), {"is_ref": False, "completions": [],
                                                         "completion_objects": []})[1]
    try:
        t = resource.getrusage(resource.RUSAGE_SELF).ru_utime
        r = _R.explain("Alpha Beta Gamma 3:5", polite=0)
        cpu = resource.getrusage(resource.RUSAGE_SELF).ru_utime - t
    finally:
        _R._TITLE_INDEX, _R._get_json = saved
    reasons = [st.get("reason") for st in r["steps"]]
    if r["outcome"] != "unlinked" or "comparison budget" not in reasons or cpu > 5:
        return [f"COMPARE_BUDGET: {r['outcome']}, reasons {reasons}, {cpu:.1f}s CPU"]
    return []


# The loose matches of a book or tractate name must not reach another book (audit 2026-12-30, 5-H1
# and the Maharam Shik case; Board item 1): resolve() over a stand-in title list and stand-in
# answers, from Sefaria's of 2026-12-30. (citation, expected answer's path or None)
LOOSE_BOOK = [
    ("Yereim (26)", None),            # Sefer Yereim, not Jeremiah 26
    ("Yereyim 45", None),             # Sefer Yereim, not Jeremiah 45
    ("Yehashaya 23:10", None),        # the writer linked Isaiah 23:10; was Joshua 23:10
    ("Maharam Shik 44", None),        # a responsa, not Maharam on Sukkah
    ("Maharam Shik 51", None),
    # the loose matches still link what they are for
    ("Yirmiya 50:4", "Jeremiah.50.4"),
    ("Yechezkayl 40:6", "Ezekiel.40.6"),
    ("Yishaya 49:14", "Isaiah.49.14"),
    ("Yuma 87a", "Yoma.87a"),
    ("Kiddusin 30a", "Kiddushin.30a"),
]


def _loose_book_cases():
    import urllib.parse
    titles = ["Jeremiah", "Joshua", "Yehoshua", "Isaiah", "Ezekiel", "Yoma", "Kiddushin",
              "Sefer Yereim", "Maharam", "Maharam on Sukkah", "Maharam on Beitzah", "Teshuvot Maharam"]
    is_ref = re.compile(r"^(Jeremiah|Joshua|Yehoshua|Isaiah|Ezekiel|Yoma|Kiddushin|Maharam on Sukkah) (\d+[ab]?)(?::(\d+))?$")
    books = {"Yehoshua": "Joshua"}
    # Sefaria's suggestions for the names (a part of them)
    suggest = {"Yereim": ["Sefer Yereim"], "Yereyim": ["Sefer Yereim"], "Kiddusin": ["Kiddushin"],
               "Maharam Shik": ["Teshuvot Maharam", "Maharam on Beitzah", "Maharam"]}

    def get(path, timeout=15):
        q = urllib.parse.unquote(path.split("/api/name/", 1)[-1])
        m = is_ref.match(q)
        if not m:
            s = suggest.get(q, [])
            return {"is_ref": False, "completions": s,
                    "completion_objects": [{"title": t, "key": t, "type": "ref", "is_primary": True} for t in s]}
        book = books.get(m.group(1), m.group(1))
        url = book.replace(" ", "_") + "." + m.group(2) + ("." + m.group(3) if m.group(3) else "")
        return {"is_ref": True, "url": url, "book": book}
    saved = _R._get_json, _R._structure_reason, _R._load_titles, _R._TITLE_INDEX
    _R._get_json, _R._structure_reason, _R._load_titles, _R._TITLE_INDEX = (
        get, (lambda *a, **k: None), (lambda: titles), None)
    fails = []
    try:
        for cit, want in LOOSE_BOOK:
            got = _R.resolve(cit, polite=0)
            if got != (want and f"{_R.BASE}/{want}"):
                fails.append(f"LOOSE_BOOK {cit!r}: {got}, expected {want}")
    finally:
        _R._get_json, _R._structure_reason, _R._load_titles, _R._TITLE_INDEX = saved
    return fails


def main():
    fails = []
    for src, canon, want, why in GUARD:
        if _keeps_all_words(src, canon) != want:
            fails.append(f"GUARD {src!r} -> {canon!r}: expected {want} ({why})")
    for raw, cand in MUST:
        if cand not in candidates(raw):
            fails.append(f"MUST {raw!r}: missing {cand!r}")
    for raw, cand, why in MUST_NOT:
        if cand in candidates(raw):
            fails.append(f"MUST_NOT {raw!r}: has {cand!r} ({why})")
    for raw, first, second in ORDER:
        c = candidates(raw)
        if first in c and second in c and c.index(first) > c.index(second):
            fails.append(f"ORDER {raw!r}: {first!r} should precede {second!r}")
    from citenorm.resolve import _alias_picks_a_part
    for head, alias, url, want in ALIAS_PART:
        if _alias_picks_a_part(head, alias, url) != want:
            fails.append(f"ALIAS_PART {head!r} via {alias!r} -> {url}: expected {want}")
    for raw, url, want in GUESSED:
        if _guessed_something(raw, url) != want:
            fails.append(f"GUESSED {raw!r} -> {url}: expected {want}")
    from citenorm.resolve import _no_text_reason, _part_reason, _chapter_daf_reason
    for url, shape, talmud, want in NO_TEXT:
        got = _no_text_reason(url, shape, talmud=talmud)
        if got != want:
            fails.append(f"NO_TEXT {url}: expected {want!r}, got {got!r}")
    for raw, url, schema, n, want in PART:
        if bool(_part_reason(raw, url, schema, _SIBLINGS.get, n)) != want:
            fails.append(f"PART {raw!r} -> {url}: expected {want}")
    for raw, schema, want in CHAPTER_DAF:
        if bool(_chapter_daf_reason(raw, schema)) != want:
            fails.append(f"CHAPTER_DAF {raw!r}: expected {want}")
    for fn, args, want in REASONS:
        if fn(*args) != want:
            fails.append(f"REASON {fn.__name__}{args}: expected {want!r}, got {fn(*args)!r}")
    for raw, url, want in CONVENTION:
        if _convention_used(raw, url) != want:
            fails.append(f"CONVENTION {raw!r} -> {url}: expected {want}")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipeline"))
    from web_pairs import _layer_noise
    for raw, url, gold, want in LAYER:
        if _layer_noise(raw, url, gold) != want:
            fails.append(f"LAYER {raw!r} -> {url} vs {gold!r}: expected label noise={want}")
    for url, label, want in SCORE:
        if classify(url, label) != want:
            fails.append(f"SCORE {url} vs {label!r}: expected {want}")
    import signal, time

    def _too_slow(*_):
        raise TimeoutError
    old_handler = signal.signal(signal.SIGALRM, _too_slow)
    for raw in BOUNDS:
        t = time.time()
        signal.alarm(10)
        try:
            n = len(candidates(raw))
        except TimeoutError:
            n = None
        finally:
            signal.alarm(0)
        if n is None or n > 48 or time.time() - t > 2:
            fails.append(f"BOUNDS {raw[:40]!r}: {n} candidates in {time.time() - t:.1f}s")
    signal.signal(signal.SIGALRM, old_handler)
    fails += _compare_budget_case()
    for cit, url, want in NAMED_SIDE:
        if _R._named_side(cit, url) != want:
            fails.append(f"NAMED_SIDE {cit!r} -> {url}: expected {want}, got {_R._named_side(cit, url)}")
    fails += _named_side_search()
    fails += _loose_book_cases()
    if _book_group("bereishis") != "genesis" or _book_group("shoftim") is not None:
        fails.append("BOOKS: bereishis->genesis, shoftim excluded")
    total = len(GUARD) + len(MUST) + len(MUST_NOT) + len(ORDER) + len(BOUNDS) + len(GUESSED) + len(CONVENTION) + len(REASONS) + len(SCORE) + len(LAYER) + len(ALIAS_PART) + 1 + len(NO_TEXT) + len(PART) + len(CHAPTER_DAF) + 1 + len(NAMED_SIDE) + 1 + len(LOOSE_BOOK)
    for f in fails:
        print("FAIL", f)
    print(f"{total - len(fails)}/{total} passed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Final most-wanted builder: robust presence test + curated annotation.

Uses presence.check (prefix/fuzzy match against ref completions) over the most-
cited works, minus a small set of works I verified present under an abbreviation
or embedded layer that the trie can't reach by prefix. Emits JSON + a readable
markdown brief for Sefaria, tiered into public-domain (digitize) vs modern
(license).

A script only: it builds on import (module-level code), so importing it is refused.
"""
import json, os, re, sys

if __name__ != "__main__":
    # importing it ran the whole networked build (2026-12-20, found checking an import)
    raise ImportError("pipeline/build_final.py is a script: run it, don't import it")
import presence
from jsonio import dump_atomic
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from citenorm import rules

_GEMARA = re.compile(r"^(?:Gemara|Talmud|Masechet|Masekhet|Mishnah|Mishna|Sefer)\s+", re.I)
_SUBPART = re.compile(r'\s+(?:M"?Z|E"?A|A"?A|S"?K)\b.*$')  # Pri Megadim sub-commentaries etc.


def is_present(name, cache):
    """Second-chance: try the raw name, a Gemara/Sefer-stripped form, sub-part-
    stripped form, and the normalizer's candidate spellings. Any hit => present."""
    forms = {name, _GEMARA.sub("", name), _SUBPART.sub("", name)}
    for f in list(forms):
        for c in rules.candidates(f):
            forms.add(c)
    for f in forms:
        p = presence.check(f, cache=cache)["present"] if len(f) >= 3 else False
        if p:
            return True
        if p is None:
            return None          # Sefaria didn't answer: not known absent
    return False

HERE = os.path.dirname(__file__)
ranked = json.load(open(os.path.join(HERE, "work_frequency.json")))["ranked"]
cache_path = os.path.join(HERE, "presence_cache.json")
cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}

TOP = 250      # verify the top-N works by citation frequency (a rank cutoff)
PAGES = 640    # size of the mined corpus (the whole mineable Halachipedia)
ENGLISH = re.compile(r"\bHalachos of\b|\bLaws of\b|Handbook|by Rabbi|\bThe \b|Melachos|Guide", re.I)

# Verified present by hand (trie can't reach them by prefix): abbreviations and
# layers embedded in a parent work. Checked live against /api/name.
VERIFIED_PRESENT = {"benishchai", "gra", "shaarhatziyun", "shaarhatzion",
                    "nodehbeyehuda", "nodabeyehuda", "maggidmishna", "chokyaakov"}

# Re-verified live against /api/name (2026-07): present on Sefaria under a title
# the presence trie can't reach by prefix (an abbreviation, a reordered/embedded
# form, or a "Responsa/Teshuvot..." prefix). Routed to the present-under-variant
# section, never listed as absent. Value = the authoritative Sefaria title.
KNOWN_PRESENT = {
    "sma": "Me'irat Einayim on Shulchan Arukh, Choshen Mishpat",
    "sama": "Me'irat Einayim on Shulchan Arukh, Choshen Mishpat",
    "rabbenuyonah": "Rabbeinu Yonah on Berakhot; Sha'arei Teshuvah",
    "rashbaresponsa": "Teshuvot haRashba (parts I-VII)",
    "rambamseferhamitzvot": "Sefer HaMitzvot",
    "rambamhilchosmachalasasuros": "Mishneh Torah, Forbidden Foods",
    "rambammishnehtorahhilchottefillahubirkatcohanimchapter":
        "Mishneh Torah, Prayer and the Priestly Blessing",
    "meiripesachim": "Meiri on Pesachim",  # cited "Meiri Pesachim ... s.v.", present
    "radvaz": "Teshuvot HaRadbaz Volume 1",  # responsa present (queried spelling missed it)
    "radbaz": "Teshuvot HaRadbaz Volume 1",
}

# Not Hebrew seforim Sefaria would license — English practical guides or a
# kashrut agency, not a text. Dropped from the list entirely.
NON_TEXT = {"stark", "shabboskitchen", "childreninhalacha",
            "bishulyisroel", "bishulyisroelpages"}

# Section markers severed from a parent work by the extractor, not works
# themselves: "Vezot Habracha" is a parsha section of Ben Ish Chai / Maharam Shik
# / etc.; "Purim" is the Purim volume of Chazon Ovadia. (Confirmed in the raw
# Halachipedia citations.) The parent-attributed variants are folded elsewhere;
# these bare fragments can't be attributed, so they're dropped. ("Purim" is the
# one exception — always Chazon Ovadia Purim — so it's re-attributed via ALIAS.)
NOISE = {"vezothabracha", "vezothabrachap",
         # halachic concepts / a person / a shiur, mis-detected as works
         "dvarcharif", "dvarcharifp", "lashonhara", "klishmelachtoleissur",
         "niddahshiur", "ravschachter"}

# Spelling twins / abbreviations the fuzzy collapse missed -> canonical display.
ALIAS = {
    "yachavadaat": "Yechave Daat", "chelkesbinyomin": "Chelkat Binyamin",
    "shtigrotmoshe": "Igrot Moshe", "shtshevethalevi": "Shevet Halevi",
    "rivivotephraim": "Rivevot Efraim",
    "vehanhagot": "Teshuvot VeHanhagot", "vihanhagot": "Teshuvot VeHanhagot",
    "teshuvosvhanhagos": "Teshuvot VeHanhagot",
    # Parent stripped by the extractor, but every raw occurrence is "Chazon Ovadia
    # Purim" -> re-attribute the demand to the parent rather than drop it.
    "purim": "Chazon Ovadyah",
    # Spelling/shu"t twins surfaced by the 640-page corpus:
    "shtyabiaomer": "Yabia Omer", "igrosmosheoc": "Igrot Moshe",
    "shtyechavedaat": "Yechave Daat", "rivevotephraim": "Rivevot Efraim",
}
# Section-volumes that fold into their parent work (one work to license/digitize).
# Prefix-keyed so every spelling variant of the parent collapses too.
FOLD = {"yalkutyosef": "Yalkut Yosef", "chazonovad": "Chazon Ovadyah",
        "hazonovad": "Chazon Ovadyah"}


def remap(name):
    """Collapse spelling twins and section-volumes to one canonical work name
    before clustering, so the count and citation totals aren't fragmented."""
    k = normkey(name)
    if k in ALIAS:
        return ALIAS[k]
    for pk, disp in FOLD.items():
        if k.startswith(pk):
            return disp
    return name

# Author era for the top works -> tier. PD = public domain (digitize); MOD =
# modern/in-copyright (license). Keyed by normalized work name.
ERA = {
    "yalkutyosef": ("Yitzchak Yosef", "MOD"), "yalkutyosefmoadim": ("Yitzchak Yosef", "MOD"),
    "shemiratshabbatkehilchata": ("Y.Y. Neuwirth (d.2013)", "MOD"),
    "halachabrurah": ("David Yosef", "MOD"), "halachaberura": ("David Yosef", "MOD"),
    "yabiaomer": ("Ovadia Yosef (d.2013)", "MOD"), "yechavedaat": ("Ovadia Yosef (d.2013)", "MOD"),
    "chazonovadyah": ("Ovadia Yosef (d.2013)", "MOD"), "chazonovadia": ("Ovadia Yosef (d.2013)", "MOD"),
    "taharathabayit": ("Ovadia Yosef (d.2013)", "MOD"),
    "chelkatbinyamin": ("on Hilchot Basar b'Chalav, modern", "MOD"),
    "piskeiteshuvot": ("Simcha Rabinowitz, modern", "MOD"),
    # Was MOD; Wikidata-confirmed d.1953 = 73 years ago (>70y threshold as of
    # 2026) -> reclassified PD 2026-08-05. See pipeline/wikidata_deathdates.py
    # and docs/notes/HANDOFF.md item 2 -- these eras age and need periodic re-checking,
    # not just one-time classification.
    "chazonish": ("A.Y. Karelitz (d.1953)", "PD"),
    "orletzion": ("Ben Zion Abba Shaul (d.1998)", "MOD"),
    "shevethalevi": ("S.H. Wosner (d.2015)", "MOD"),
    "badeihashulchan": ("modern, on Yoreh De'ah", "MOD"),
    "minchatyitzchak": ("Y.Y. Weiss (d.1989)", "MOD"),
    "halichotshlomo": ("S.Z. Auerbach (d.1995)", "MOD"),
    "minchatshlomo": ("S.Z. Auerbach (d.1995)", "MOD"),
    "niteigavriel": ("Gavriel Zinner, modern", "MOD"),
    "toratribbit": ("modern", "MOD"), "menuchatahava": ("modern", "MOD"),
    "toratamoadim": ("modern", "MOD"), "torathamoadim": ("modern", "MOD"),
    "britehuda": ("Y. Blau (d.2013)", "MOD"), "brityehuda": ("Y. Blau (d.2013)", "MOD"),
    "ginzeihakodesh": ("modern", "MOD"),
    "igrotmoshe": ("Moshe Feinstein (d.1986)", "MOD"),
    "tziteliezer": ("E. Waldenberg (d.2006)", "MOD"), "tzitzeliezer": ("E. Waldenberg (d.2006)", "MOD"),
    "taharathabayitv": ("Ovadia Yosef (d.2013)", "MOD"),
    "birkeiyosef": ("Chida (d.1806)", "PD"),
    "prichadash": ("H. da Silva (d.1698)", "PD"),
    "chavotdaat": ("Y. Lorberbaum (d.1832)", "PD"),
    # ---- Tier-3 tail hand-classified 2026-07 (era by author death year) ----
    # Public domain (author d. >70y ago):
    "hagahotmaimoniyot": ("Meir HaKohen (13c)", "PD"),
    "betefraim": ("E.Z. Margolis (d.1828)", "PD"),
    "knessethagedola": ("Chaim Benveniste (d.1673)", "PD"),
    "maamarmordechai": ("Mordechai Carmi (d.1825)", "PD"),
    "darkeiteshuva": ("Tzvi Hirsch Shapira (d.1913)", "PD"),
    "ravyah": ("Eliezer b. Yoel HaLevi (d.1225)", "PD"),
    "hagahotashri": ("Israel of Krems (14c)", "PD"),
    "avneinezer": ("Avraham Bornsztain (d.1910)", "PD"),
    "sidreitahara": ("Elchanan Ashkenazi (d.1780)", "PD"),
    "tureievenroshhashana": ("Aryeh Leib Ginzburg (d.1785)", "PD"),
    "rabbenuyerucham": ("Yerucham b. Meshullam (14c)", "PD"),
    "maharamshik": ("Moshe Schick (d.1879)", "PD"),
    "mishkenotyakov": ("Yaakov of Karlin (d.1844)", "PD"),
    "gesherhachaim": ("Y.M. Tucazinsky (d.1955)", "PD"),
    "hatrumah": ("Baruch b. Isaac of Worms (13c)", "PD"),
    "daattorah": ("Maharsham / S. Schwadron (d.1911)", "PD"),
    # Modern / in-copyright:
    "rivevotefraim": ("Efraim Greenblatt (d.2014)", "MOD"),
    "beermoshe": ("Moshe Stern (d.1997)", "MOD"),
    "orchotshabbatv": ("modern", "MOD"),
    "minchatasher": ("Asher Weiss, modern", "MOD"),
    "teshuvotvehanhagot": ("Moshe Sternbuch, modern", "MOD"),
    "mishnehhalachot": ("Menashe Klein (d.2011)", "MOD"),
    "birkathashem": ("modern", "MOD"),
    "ashreihaish": ("rulings of R. Elyashiv, modern", "MOD"),
    "chutshani": ("Nissim Karelitz (d.2019)", "MOD"),
    "shalmeiyehuda": ("modern (R. Elyashiv)", "MOD"),
    "hartzvi": ("Tzvi Pesach Frank (d.1960)", "MOD"),
    "chelkatyakov": ("Mordechai Y. Breisch (d.1976)", "MOD"),
    "horahbrurah": ("modern", "MOD"),
    "ateretpaz": ("Pinchas Zvichi, modern", "MOD"),
    "isheiyisrael": ("A.Y. Pfoifer, modern", "MOD"),
    "shevethakehati": ("Shammai Gross, modern", "MOD"),
    "milvehhashem": ("modern", "MOD"),
    "tiltuleishabbat": ("modern", "MOD"),
    "nishmatavraham": ("A.S. Abraham (d.2010)", "MOD"),
    "shulchanshlomo": ("S.Z. Auerbach (d.1995)", "MOD"),
    "divreiyatziv": ("Y.Y. Halberstam (d.1994)", "MOD"),
    "dorhamelaktimv": ("modern", "MOD"),
    "aznidbaru": ("Binyamin Zilber (d.2008)", "MOD"),
    "agurbohalecha": ("modern", "MOD"),
    "yaskilavdi": ("Ovadia Hedaya (d.1969)", "MOD"),
    "maharshag": ("Shmuel Engel (d.1935)", "PD"),
    # Disambiguated from the raw Halachipedia citation context:
    "mekorchaim": ("Chavot Yair / Yair Bacharach (d.1702)", "PD"),  # cited by OC siman
    "halichotolam": ("Yitzchak Yosef, modern", "MOD"),  # parsha-ordered, multi-volume
    # ---- new works surfaced by the full 640-page corpus (era by author death) ----
    "yadmalachi": ("Malachi HaKohen (d.1772)", "PD"),
    "sdeichemed": ("C.C. Medini (d.1904)", "PD"),
    "maharamchalavahpesachim": ("Maharam Chalava (14c)", "PD"),
    "rokeach": ("Eleazar of Worms (d.1238)", "PD"),  # was d.1230; Wikidata-corrected 2026-08-05
    "yafehlelev": ("Yitzchak Palache (d.1907)", "PD"),
    "machzikbracha": ("Chida (d.1806)", "PD"),
    "pitcheichoshen": ("Yaakov Blau (d.2013)", "MOD"),
    "otzarhaposkim": ("modern rabbinical institute", "MOD"),
    "nefeshharav": ("H. Schachter on R. Soloveitchik, modern", "MOD"),
    "mishpiteiaretz": ("modern (Torah VeHaaretz)", "MOD"),
    "amotshelhalacha": ("modern", "MOD"),
    "yismachlevv": ("modern", "MOD"),   # cited by vol./page/note -> contemporary
    "matnatyadofn": ("modern", "MOD"),  # cited by footnote number -> contemporary
}


def normkey(w):
    return re.sub(r"[^a-z]", "", w.lower())


absent = []
present_variant = []
unavailable = []          # Sefaria didn't answer: neither present nor absent (audit 2026-12-15, finding 4)
for name, n, linked in ranked[:TOP]:
    k = normkey(name)
    if linked or k in VERIFIED_PRESENT:
        continue
    if k in NON_TEXT or k in NOISE:
        continue  # English guide / non-text source, or mis-detected holiday/parsha
    if k in KNOWN_PRESENT:                  # re-verified live: present under a variant title
        present_variant.append((name, n, KNOWN_PRESENT[k]))
        continue
    if ENGLISH.search(name):
        continue  # english handbooks tracked separately
    r = presence.check(name, cache=cache)
    if r["present"]:
        present_variant.append((name, n, r["match"]))
    elif r["present"] is None:
        unavailable.append(name)
    else:
        second = is_present(name, cache)   # second-chance normalized/stripped forms
        if second:
            present_variant.append((name, n, "(via normalization)"))
        elif second is None:
            unavailable.append(name)
        else:
            absent.append((remap(name), n))  # fold twins/section-volumes before clustering
dump_atomic(cache, cache_path)
if unavailable:
    sys.exit(f"Sefaria did not answer for {len(unavailable)} works ({', '.join(unavailable[:5])}); "
             f"nothing written (answers so far are cached): rerun later")

# merge spelling-variant duplicates, incl. fuzzy (Chazon Ovadyah / Chazon Ovadia)
import difflib

def canon(k):  # collapse common transliteration twins before comparing
    k = k.replace("y", "i").replace("w", "v")
    k = re.sub(r"(.)\1+", r"\1", k)   # doubled letters
    return k.rstrip("h")

absent.sort(key=lambda x: -x[1])
clusters = []  # [canonical_name, total_n, canon_key]
for name, n in absent:
    ck = canon(normkey(name))
    for c in clusters:
        if ck == c[2] or difflib.SequenceMatcher(None, ck, c[2]).ratio() >= 0.9:
            c[1] += n
            break
    else:
        clusters.append([name, n, ck])
absent = sorted(((c[0], c[1]) for c in clusters), key=lambda x: -x[1])

# Cross-check absent clusters against the present-under-variant list: a spelling
# the /api/name trie missed can leave siblings of a resolving work stranded in
# "absent" (e.g. "Eliya Rabba" while "Eliyah Rabba" resolved to Eliyah Rabbah on
# Shulchan Arukh). If an absent cluster canon-matches a present entry, it's really
# present -> move it to excluded so the work isn't double-listed.
# only cross-check against entries with a concrete matched title; "(via
# normalization)" is itself a fuzzy resolution and too weak to reclassify on.
_present_canon = {canon(normkey(c)): m for c, n, m in present_variant
                  if m and m != "(via normalization)"}
_kept = []
for name, n in absent:
    ck = canon(normkey(name))
    hit = next((m for pk, m in _present_canon.items()
                if ck == pk or difflib.SequenceMatcher(None, ck, pk).ratio() >= 0.9), None)
    if hit:
        present_variant.append((name, n, hit))
    else:
        _kept.append((name, n))
absent = _kept

def era(nm):  # exact, then fuzzy, ERA lookup so spelling variants inherit the tier
    k = normkey(nm)
    if k in ERA:
        return ERA[k]
    for ek, val in ERA.items():
        if difflib.SequenceMatcher(None, k, ek).ratio() >= 0.9:
            return val
    return ("", "?")

pd = [(nm, n) for nm, n in absent if era(nm)[1] == "PD"]
mod = [(nm, n) for nm, n in absent if era(nm)[1] == "MOD"]
unk = [(nm, n) for nm, n in absent if era(nm)[1] == "?"]

out = {"absent_ranked": [{"work": nm, "citations": n,
        "author": era(nm)[0], "tier": era(nm)[1]}
        for nm, n in absent],
       "present_under_variant_spelling": present_variant,
       "total_absent_citations": sum(n for _, n in absent),
       "note": f"Ranked by citation frequency across the full {PAGES}-page Halachipedia corpus."}
json.dump(out, open(os.path.join(HERE, "..", "data", "sefaria_most_wanted.json"), "w"),
          ensure_ascii=False, indent=1)

def clean(nm):  # strip extraction noise: trailing lone letters / volume / fn markers
    return re.sub(r"\s+(?:[a-zA-Z]|fn|fnt|no)$", "", nm).strip()


# ---- markdown brief ----
md = []
md.append("# Halachipedia's most-cited works that Sefaria doesn't have\n")
md.append("_A candidate priority list for Sefaria's library team._\n")
md.append(f"**Method.** From the full {PAGES}-page Halachipedia corpus (every substantial "
          f"content page), we extracted the "
          f"footnote citations, ran each through Sefaria's own `find-refs` linker, and kept "
          f"what it detected as a citation but couldn't resolve to a text. We reduced each to "
          f"its base work, counted how often it's cited, and confirmed absence via `/api/name` "
          f"(a work is 'present' if any real ref title matches, allowing for transliteration and "
          f"for titles stored under a `Teshuvot`/`Responsa` prefix). Every candidate was "
          f"re-verified live against `/api/name` (2026-07): works present under a variant or "
          f"abbreviated spelling were excluded (see the tail), spelling twins and section-volumes "
          f"were merged into one work, and mis-detected non-texts were dropped.\n")
md.append(f"**Result.** {len(absent)} works, {sum(n for _,n in absent)} citations. Split by why "
          f"they're missing:\n")
md.append("_See also: `ANALYSIS.md` — most-cited works, genre profile, and "
          "the present-but-untranslated gap._\n")

md.append("## Tier 1 — Public domain, not yet digitized\n")
md.append("_Author died >70 years ago; Sefaria can add these without licensing._\n")
md.append("| Citations | Work | Author |\n|---:|---|---|")
for nm, n in pd:
    md.append(f"| {n} | {clean(nm)} | {era(nm)[0]} |")

md.append("\n## Tier 2 — Modern / in-copyright\n")
md.append("_Recent authorities; would require a licensing arrangement. Ranked by demand._\n")
md.append("| Citations | Work | Author |\n|---:|---|---|")
for nm, n in mod:
    md.append(f"| {n} | {clean(nm)} | {era(nm)[0]} |")

if unk:
    md.append("\n## Tier 3 — Absent, era not yet classified\n")
    md.append("_Detected as absent; author/copyright status not hand-checked. Longer tail._\n")
    md.append("| Citations | Work |\n|---:|---|")
    for nm, n in unk:
        md.append(f"| {n} | {clean(nm)} |")

md.append("\n## Excluded: present under a variant spelling\n")
md.append("_Flagged absent by exact match but found on Sefaria after normalization — NOT wanted._\n")
md.append("| Cited-as | Actually on Sefaria as |\n|---|---|")
for nm, n, match in sorted(present_variant, key=lambda x: -x[1])[:40]:
    md.append(f"| {nm} | {match} |")

md.append(f"\n---\n_Caveats: covers the {PAGES} substantial Halachipedia pages (stub/short pages "
          "excluded); work-name extraction "
          "is heuristic; frequency reflects Halachipedia's Anglo-Orthodox canon, not Sefaria's "
          "whole user base. Only the top works by frequency are verified against Sefaria, so the "
          "least-cited tail may be incomplete. Counts are lower bounds — a work also present under "
          "one spelling and "
          "absent under another is undercounted here. Era is classified by author death year "
          "(work-level, from the citation context where the title alone is ambiguous)._\n")
open(os.path.join(HERE, "..", "data", "SEFARIA-MOST-WANTED.md"), "w").write("\n".join(md))

print(f"{len(absent)} genuinely-absent works, {sum(n for _,n in absent)} citations")
print(f"  Tier1 public-domain: {len(pd)}   Tier2 modern: {len(mod)}   Tier3 unclassified: {len(unk)}")
print(f"  {len(present_variant)} excluded (present under variant spelling)")
print(f"  -> data/SEFARIA-MOST-WANTED.md, data/sefaria_most_wanted.json\n")
print("TOP 25 ABSENT:")
for nm, n in absent[:25]:
    a, t = era(nm)
    print(f"  {n:4}  [{t:3}]  {clean(nm):30} {a}")

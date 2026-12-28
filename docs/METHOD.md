# How citenorm works, and what building it showed

People who write about Jewish texts in English cite them in many dialects: `Berachos 5a`,
`S"A O"C 271:1`, `Hilchos Eidus 4:1`, `Ohr HaChaim to Shemot 23:2`, `Pirke De-Rabbi Eliezer,
chapter 24`. Sefaria's linker finds many of these in running text but can't resolve them, because
its titles are spelled one way (`Berakhot`, `Mishneh Torah, Testimony`). citenorm turns such a
citation into the right Sefaria link, or leaves it unlinked when it can't be sure.

## Don't compute the canonical name; propose and let Sefaria verify

Sefaria's canonical title for a work is hard to predict. Sometimes it's a transliteration
(`Berakhot`), sometimes an English translation (`Mishneh Torah, Testimony`), sometimes an author's
name (`Or HaChaim on Exodus`). A rule set that tries to compute it needs endless special cases.

citenorm doesn't try. Rules **propose** many plausible rewrites of a citation: Ashkenazi to
Sephardi endings (`-os` to `-ot`), Hebrew book names to English, abbreviations (`S"A O"C`, `B"M`,
`Hil.`), locator styles (`chapter 2, ¶ 3`, `9:20f`), editions and prefixes stripped (`ArtScroll`,
`Gemara`). Sefaria's own `/api/name` then says which rewrites are real references. A bad rewrite
simply doesn't resolve, so the rules can be generous.

When no rewrite resolves as written, citenorm asks Sefaria for its closest titles (autocomplete
suggestions, and its full list of about 67,000 titles) and tries those.

## The risk is in choosing, so every choice is checked

Over-generating is safe. Mislinks come from **choosing**: taking a suggested title that changed
the citation's meaning. Reading thousands of wrong answers showed the same few failures, and each
became an explicit check. A suggestion is rejected if it:

- **drops a word** the writer wrote (`Kaf Hachaim Palagi` is not *Kaf HaChayim*; `Tosfot Avodah
  Zarah` is not *Avodah Zarah*)
- **adds a word** (`Moreh Nevuchim` is not *Guide for the Perplexed, Prefatory Remarks*; `Shmuel`
  is not *I Samuel*)
- **reorders words** (*Arukh HaShulchan* is not *Shulchan Arukh*)
- **adds a number or a part** (`Noda B'Yehuda` is not *Noda BiYehudah I*)
- **fills in what the text didn't say**: a Talmud side (`11:13` to `11a:13`), a Shulchan Arukh
  section, a volume
- **matches only a look-alike spelling** (`Challah` is not `Kallah`, `Deot` is not `Deut`,
  `Kilayim` is not `Kelim`): spellings are compared by Hebrew transliteration rules, not by
  string similarity

An answer Sefaria accepts as a reference is also checked against the text's structure (its
`/api/shape` and index, once per work). It is rejected if it:

- **points where there is no text** (`Ber 2.25` is not *Mishnah Berakhot 2:25*: that chapter has
  8 mishnayot; confirmed with Sefaria's text API, since some works number paragraphs straight
  through a book)
- **reads a chapter as a daf** (`Yoma Chapter 2` is not *Yoma 2*)
- **picks one of two like-numbered parts** (`Chaye Adam 67:8`: the first part, or *Shabbat and
  Festivals*, which is larger and has a 67:8 too?), or the first part when the citation names a
  later one (`Likutei Moharan II:5`)

Canonicalizing may change spelling and casing, never meaning. When the text doesn't make the
choice (`Shmuel 23:8`: I or II Samuel?), the citation stays unlinked.

Three patterns are ambiguous but resolved by a strong convention: a Shulchan Arukh section with no
work named (`YD 289`), a tractate with chapter:mishnah (`Kilayim 9:3`), and 2-3 letter
abbreviations (`Ber`). They're measured (87% of writers who write `YD 289` mean the Shulchan
Arukh) and made a setting: `common` follows Sefaria's convention, `strict` leaves them unlinked.

## Labels for free: people who link to Sefaria

Correctness needs labeled data, and hand-labeling is slow. But whenever a writer hyperlinks a
citation to Sefaria, the link text is the citation as written and the link target is the right
answer. Mi Yodeya (the Judaism Stack Exchange), English Wikipedia and other Stack Exchange sites,
all openly licensed and downloadable in bulk, gave **19,227** verified pairs with no manual
labeling. They're published as a dataset:
https://huggingface.co/datasets/esafern/torah-citations-to-sefaria.

Each answer is scored as correct, coarser (the chapter, not the verse), finer, **wrong**, or
unlinked. Wrong is the number that matters. Two refinements kept the wrong list honest:
- **label noise** (the writer linked the commentary they were reading, or used Christian verse
  numbering) is counted apart from errors;
- every fix is run against the **whole** set, not just the case that prompted it. Three of our own
  fixes caused new mislinks that only the broad data caught.

## Results

On the 7,097 citations Sefaria does **not** resolve as written (full set, code af901bd8d9,
2026-12-28, its texts' brackets and commentary labels fixed; development numbers; on a held-out set never developed on, wrong links stay near 1% but more is
left unlinked, see [EVALUATION.md](EVALUATION.md)):

| correct | coarser | finer | label noise | wrong | unlinked |
|---|---|---|---|---|---|
| 2,892 (41%) | 1,788 (25%) | 11 | 54 | 54 (0.8%) | 2,298 (32%) |

Most of the wrong ones follow one of the three conventions, or are cases where the writer's text
and link disagree (a typo'd verse, a commentary named but the verse linked). A few are open
resolver issues, tracked. What stays unlinked is mostly genuinely ambiguous, or needs knowledge
the rules don't have (English titles of works, rare works). Details: [EVALUATION.md](EVALUATION.md).

A further test: 462 real citations of 70 of the 71 works that Halachipedia cites and Sefaria
doesn't have (Rokeach is left out: Sefaria's "Rokeach on Song of Songs", a different work, makes
the live presence check skip it). Any link there is wrong by construction. citenorm links none
of them.

## What else it found

- **Sefaria bugs, with data:** `Ref()` title matching is case-sensitive beyond the first letter
  (Sefaria-Project #1016; all 1,097 case-variant title groups checked, a fix is safe); titles
  containing a hyphen can never resolve (#4150); some title-data errors (an alias attached to the
  wrong book). Sefaria closed #1016 and #4150 on 2026-11-30 (the linker, not `Ref()`, is to be the
  front door for citations as written); numbers after an alternate-structure title answer 500
  (#4186, open).
- **What Sefaria is missing:** the 71 works Halachipedia cites that Sefaria lacks, ranked by 6,771
  citations and split into public domain (digitize) and modern (license):
  [SEFARIA-MOST-WANTED.md](../data/SEFARIA-MOST-WANTED.md).
- **Lessons** from building it: [notes/LESSONS.md](notes/LESSONS.md).

## Limits

English and transliterated citations only (Hebrew script is planned). It resolves one citation at
a time; finding citations in running text is Sefaria's linker's job (or a later addition). It
needs Sefaria's API at run time, politely paced and cached.

An opt-in setting, off by default, asks Sefaria's linker about what this method leaves unlinked
and takes a reading it gave one way, without context, past the checks above, at a calibrated
confidence of 0.99 or more. That is not "propose, then verify": the linker chooses, so it can
link wrongly, at a measured rate ([EVALUATION.md](EVALUATION.md), "citenorm as a careful client
of the linker").

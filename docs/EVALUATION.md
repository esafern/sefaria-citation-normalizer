# How citenorm is evaluated

## The test sets

1. **Web pairs** (primary). Citations that people hyperlinked to Sefaria, so each one's
   correct answer was chosen by its writer, not by us. Collected by `pipeline/web_pairs.py` from
   Mi Yodeya, English Wikipedia and three other Stack Exchange sites; filtered so the link text
   names a work and every number in it appears in the link; each target verified live.
   About 19,000 pairs in total ([DATASET.md](DATASET.md)); a fixed 1,588-pair sample is
   committed as `data/web_pairs.json`. The sample stays stable when sources are added.
2. **Benchmark** (`benchmark.py`, `data/citation_dataset.json`). 139 citations from Sefaria
   source sheets that Sefaria's linker detected but couldn't resolve. Smaller and older; 32
   labels were originally derived from early rules and were hand-reviewed in 2026-11.
3. **Offline regression cases** (`test_rules_offline.py`). 100 cases, each from a real failure
   (a mislink caught, or a correct link lost). No network; run in CI.

## How an answer is scored

Each answer is compared with the label as a reference, and gets one outcome:

| Outcome | Meaning |
|---|---|
| correct | the same reference |
| coarser | contains the label (the chapter for a verse; the whole daf for one side; a range that includes the point). Not a mislink. |
| finer | inside the label (the label was less specific than the text) |
| label_noise | same location, but writer and link disagree about a commentary layer the writer did or didn't name ("Kidushin 81a" linked to Ritva on Kiddushin; "Rashi in Breishit 29:25" linked to the verse) |
| **WRONG** | anything else: the number that must stay at zero |
| unresolved | left unlinked (the safe failure) |

`clean` rows are those Sefaria's `/api/name` already resolves as written; `mangled` rows need
normalizing and are the real test. Clean-row WRONGs are Sefaria's own reading of text that
already resolves, where the writer linked something else (e.g. `OC 426` linked to the Tur).

## Current results (2026-11-25)

Sample (`data/web_pairs.json`, 1,588 pairs), current code:

| | n | correct | coarser | finer | label noise | WRONG | unresolved |
|---|---|---|---|---|---|---|---|
| mangled | 616 | 257 | 156 | 1 | 18 | 7 | 177 |
| clean | 972 | 675 | 250 | 0 | 31 | 15 | 1 |

The 7 mangled WRONG: 2 bare Shulchan Arukh sections and 1 Mishnah-by-default (the
"conventions"; `strict` mode leaves them unlinked), and 4 where the writer's link disagrees with
their own text (a typo'd verse, Christian verse numbering, "with Rashi", a commentary named but
the verse linked).

Benchmark (139): 97 correct, 1 coarser, 2 finer, **0 WRONG**, 39 unresolved.

Full set: a full run (19,227 pairs) on the code of 2026-11-24 found 156 mangled WRONG; every
one was reviewed, the resolver causes were fixed (the transliteration matcher, inferred Talmud
sides and Shulchan Arukh sections, and others; see `docs/notes/HANDOFF.md`), and the remaining
95 are conventions, label noise and Sefaria-side data errors.

**Full rerun on current code (2026-11-27, code b938f50b68, 19,227 pairs):**

| | n | correct | coarser | finer | label noise | WRONG | unresolved |
|---|---|---|---|---|---|---|---|
| mangled | 7,240 | 2,688 | 1,680 | 11 | 241 | **104** | 2,516 |
| clean | 11,977 | 8,082 | 3,425 | 18 | 246 | 183 | 23 |

Against the 2026-11-24 code, mangled WRONG fell from 156 to 104; the price is 163 links (103
correct, 60 coarser) now left unlinked, the intended trade. The 23 unresolved clean rows are
deliberate abstentions on Sefaria's conventions (`Ber.`, `Hilchos Talmud Torah`, `Kaf HaChaim`
without a section) plus a few misses (URL-style text, `Orah Hayyim 196:1`). 10 pairs can't be
scored: Sefaria's `/api/name` answers HTTP 500 for some "Commentator, Hebrew-book chapter:verse"
inputs (`Chizkuni, Bereshis 38:9`; `Chizkuni, Genesis 38:9` is fine), which the resolver takes
for an outage.

**Full rerun after the 2026-11-30 resolver changes (code 33fb894e14, development numbers):**

| | n | correct | coarser | finer | label noise | WRONG | unresolved |
|---|---|---|---|---|---|---|---|
| mangled | 7,250 | 2,773 | 1,741 | 11 | 255 | **94** | 2,376 |
| clean | 11,977 | 8,085 | 3,425 | 18 | 246 | 183 | 20 |

Against the 2026-11-27 code: 85 more correct and 59 more coarser, none lost; Sefaria's 500s on
single inputs no longer leave citations without an answer (0, was 18). The one new mangled WRONG
(`Shach in Yore Dea 242:13` -> Siftei Kohen) is right: Shach is Siftei Kohen's acronym, which the
scorer doesn't know.

**2026-12-02 (code of 148cc52 and its fixes, development):** mangled correct 2,875, coarser 1,759,
WRONG 95 (one spliced number, fixed since), unresolved 2,253; against 2026-12-01: +99 correct, -117
unresolved, none lost, clean rows unchanged. From bounded rules for works with their own numbering
(Sefer HaChinukh, Sefer HaMitzvot parts, Midrash Rabbah by book, the Guide's parts, the Kitzur), a
Shulchan Arukh siman past 427 read as Orach Chayim, and the Rema read as the Shulchan Arukh.

**2026-12-08, structure checks (code bb036c6c1f against 24007191ac, development, whole set):**

| | n | correct | coarser | finer | label noise | WRONG | unresolved |
|---|---|---|---|---|---|---|---|
| mangled | 7,250 | 2,871 | 1,756 | 11 | 252 | **65** (was 94) | 2,295 |
| clean | 11,977 | 8,077 | 3,424 | 18 | 241 | 142 (was 183) | 75 |

An answer pointing where Sefaria has no text, a chapter read as a daf, or one of two like-numbered
parts is now left unlinked (METHOD.md). 70 WRONG answers became unlinked; so did 10 label-noise
rows and 17 links the scorer counted right: 11 to places Sefaria's text API says have no text (the
writer linked an empty page, as we did: `Tosefta Sotah 4:7`, `Seder Olam Rabba 2:2`, `Yoreh Deah
195:20`), one bogus range (`Likutey Moharan III-17` -> Likutei Moharan 3-17), and 5 by the
like-numbered-parts check (Chayei Adam, Nishmat Adam, Shivchei HaRan, whose second parts are as
large as the first; it prevented 2 WRONG here and 2 in the Halachipedia review). The benchmark:
WRONG 0; `Avot D'Rabbi Natan 7:17a` (finer before) is unlinked, as 7:17 has no text.

## Development and held-out numbers

The resolver is improved by reading its failures on the sets above, so their numbers are
**development** numbers: fixes are measured on the data they were made from, and come out
optimistic. Each fix is checked on the whole set, which guards against new mislinks, not
against overfitting.

A **held-out** set is kept apart (`pipeline/holdout.py`, since 2026-11-30): web pairs mined after
2026-11-24 and Stack Exchange comments (both never developed on) whose text isn't in the
development set, and a second sample of 2,000 Jastrow and
Sefaria-linker citations, none from the first. It's scored only at milestones and reported next to
the development numbers. Its failures aren't read while developing; if one is fixed anyway, that row
moves to development and a fresh held-out sample is drawn.

**First held-out scores** (2026-11-30, code 33fb894e14; failures not read):

| | n | correct | coarser | WRONG | unresolved |
|---|---|---|---|---|---|
| web, mangled | 189 | 54 (29%) | 35 (19%) | 2 (1.1%) | 91 (48%) |
| web, clean | 230 | 162 | 60 | 3 | 0 |
| Jastrow | 1,000 | 592 | 154 | 0 | 254 |
| Sefaria linker | 1,000 | 775 | 23 | 1 | 201 |

Against development (mangled: 38% correct, 1.3% WRONG, 33% unresolved): the wrong-link rate holds
on data never developed on; coverage doesn't fully (48% unresolved), partly overfitting and partly
register (most held-out web pairs are Stack Exchange comments, terser than posts).

**Held-out scores, 2026-12-02** (code 24007191ac; the web part grew to 382 mangled pairs with Stack
Exchange comments and Wikiquote, so it isn't directly comparable with the first scoring):

| | n | correct | coarser | WRONG | unresolved |
|---|---|---|---|---|---|
| web, mangled | 382 | 197 (52%) | 72 (19%) | 2 (0.5%) | 104 (27%) |
| web, clean | 296 | 226 | 61 | 4 | 0 |
| Jastrow | 1,000 | 642 | 154 | 0 | 204 |
| Sefaria linker | 1,000 | 785 | 24 | 1 | 190 |

## Hebrew

Citations in Hebrew script, labeled by Sefaria (its links in Radak's Sefer HaShorashim and Krupnik's
dictionary of the Talmud, and its linker's Hebrew spans on its own library; `pipeline/sefaria_pairs.py`
`extract_hebrew`). Development sample 2,000, held-out 2,000 (no overlap), code dc3c381114:

| | correct | coarser | WRONG | unresolved |
|---|---|---|---|---|
| Krupnik, development (846) | 321 | 252 | 1 | 272 (32%) |
| Krupnik, held-out (839) | 289 | 254 | 4 (0.5%) | 292 (35%) |
| Radak, development / held-out | 150 of 154 / 159 of 161 | 0 | 0 | 4 / 2 |
| Sefaria linker, development (1,000) | 177 | 118 | 1 | 704 (70%) |
| Sefaria linker, held-out (1,000) | 165 | 130 | 4 (0.4%) | 700 (70%) |

Before the Hebrew rules (`citenorm/hebrew.py`), Krupnik was 88% unresolved with 7 WRONG: Sefaria
reads some Hebrew as written into nonsense (Berakhot 24b as "Genesis 24:72"), which the Hebrew
structure checks now refuse. Much of what the linker sample leaves unresolved needs context
(`שם`, `כדלקמן`, a tractate named earlier).

## Running it

```bash
python3 test_rules_offline.py                        # offline
python3 benchmark.py --strict                        # networked, ~minutes with a warm cache
python3 pipeline/web_pairs.py eval                   # networked; per-output cache in pipeline/web_pairs_raw/
WEB_PAIRS_OUT=$PWD/pipeline/web_pairs_raw/web_pairs_full.json python3 pipeline/web_pairs.py eval   # the full set; hours
```

Caches must be cleared when the code they cache changes (each eval output has its own resolver
cache, so concurrent runs don't overwrite each other).

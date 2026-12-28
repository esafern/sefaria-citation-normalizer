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

## Current results (2026-12-28)

The sets were rebuilt on 2026-12-28 with two fixes to their texts and labels, the same rows
(docs/notes/REMINE-2026-12-27.md): until 2026-12-27 the miners cut a closing bracket whose
partner stayed in the text (`Magen Avraham (4:20)` -> `Magen Avraham (4:20`), and a link that
opens a commentary beside its text (`?p2=`, `with=`) was labeled with the text, not the
commentary the citation names (`Rashi on Bereshis 42:24` labeled Genesis 42:24). A text with its
bracket back that Sefaria's `/api/name` takes as written moves from mangled to clean.

Sample (`data/web_pairs.json`, 1,588 pairs), code af901bd8d9; the same counts at 4c55d9376e
(`data/web_pairs_scored.json`, 2026-12-29):

| | n | correct | coarser | finer | label noise | WRONG | unresolved |
|---|---|---|---|---|---|---|---|
| mangled | 606 | 269 | 164 | 1 | 2 | 6 | 164 |
| clean | 982 | 687 | 258 | 0 | 19 | 14 | 4 |

Before the rebuild, at the same code: mangled 616: 267 / 161 / 1 / 17 / 6 / 164; clean 972:
674 / 250 / 0 / 29 / 15 / 4. 39 texts got their bracket back, 10 of them moved from mangled to
clean (5 correct, 5 coarser); 39 labels changed (label noise -> correct or coarser 25, one clean
WRONG -> correct). 4 answers changed with their texts, all coarser before and after: Sefaria
reads `Shabbat (23a)` as the whole daf, Shabbat 23 (`Shabbat (23a` gave 23a). No WRONG is new.
At 4c55d9376e (2026-12-29) those 4 are narrowed to the side named (below); still coarser, as
their labels name a segment.

**2026-12-29, the side a daf in parentheses names (code 4c55d9376e):** a clean `<work>
(<daf><side>)` that Sefaria reads, as written, as the whole daf (`Shabbat (23a)` -> Shabbat 23)
or a range (`Sanhedrin (59b)` -> Sanhedrin 59b-60a) is narrowed to the side named, only when
that answer contains it and Sefaria gives that side of the same work; never to the range's other
end. Against af901bd8d9: the sample's 4 answers above changed, all coarser before and after;
on the whole development set 45 answers changed, all clean rows: 6 coarser -> correct (the
label is the side: `Zevachim (5a)`, `Yoma (20b)`), 39 coarser before and after (the label is a
segment of the side now given). Clean correct 8,209 -> 8,215, coarser 3,511 -> 3,505; no other
count moved, mangled unchanged; no WRONG is new. Benchmark: all 139 answers equal; the absent
trap: 0 linked of 462.

The 6 mangled WRONG: 2 bare Shulchan Arukh sections and 1 Mishnah-by-default (the
"conventions"; `strict` mode leaves them unlinked), and 3 where the writer's link disagrees with
their own text (a typo'd verse, Christian verse numbering, "with Rashi"). The 14 clean WRONG are
reviewed too (`docs/known_wrong.json`, "clean": 5 conventions, 8 label noise, 1 writer-side), and
`release_check.py` fails on any WRONG not listed there, mangled or clean.

(2026-11-25 on the code of then: mangled 257 / 156 / 1 / 18 / 7 / 177, clean 675 / 250 / 0 /
31 / 15 / 1.)

Benchmark (139): 99 correct, 1 coarser, 1 finer, **0 WRONG**, 38 unresolved (2026-12-29; since
2026-12-27 Sefaria no longer answers `Sefer Chofetz Chaim - English Translation , page 18`,
which linked to the work; found by the canary, a change on Sefaria's side).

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

**2026-12-28, the development set rebuilt (code af901bd8d9, whole set, the same 19,227 rows):**

| | n | correct | coarser | finer | label noise | WRONG | unresolved |
|---|---|---|---|---|---|---|---|
| mangled, before | 7,250 | 2,870 | 1,755 | 11 | 251 | 64 | 2,299 |
| mangled, rebuilt | 7,097 | 2,892 | 1,788 | 11 | 54 | **54** | 2,298 |
| clean, before | 11,977 | 8,077 | 3,424 | 18 | 241 | 142 | 75 |
| clean, rebuilt | 12,130 | 8,209 | 3,511 | 21 | 170 | 143 | 76 |

The same rows, the same code: only texts and labels changed. 635 texts got their bracket back;
153 of them moved from mangled to clean (scored before as 92 correct, 51 coarser, 4 label noise,
3 WRONG, 2 finer, 1 unresolved). 400 labels changed, nearly all label noise turned correct or
coarser. Mangled WRONG 64 -> 54 (0.88% -> 0.76% of rows): 3 moved to clean with their texts, 7
were a commentary's label (now 4 coarser, 2 finer, 1 correct); clean WRONG 142 -> 143 (3 in, 2
out by labels). 45 answers changed with their texts, none to WRONG: 39 coarser before and after,
6 correct -> coarser (Sefaria's own reading of `X (23a)` as the whole daf). No WRONG is new. The
resolver changes of 2026-12-27 were measured on this rebuilt set: against the code before them
(b944fa2646), 72 answers changed, none to wrong (mangled WRONG 63 -> 54): 57 to another outcome,
and 15 coarser before and after, a daf in parentheses now read as its own side (`Moed katan
(23a)`: Moed Katan 23 -> 23a). Before the rebuild the
development set read `Menachos 10 (5` for the writer's `Menachos 10 (5)`.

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

**Held-out scores, 2026-12-09** (code bb036c6c1f, the structure checks; same rows as 2026-12-02):

| | n | correct | coarser | WRONG | unresolved |
|---|---|---|---|---|---|
| web, mangled | 382 | 197 (52%) | 72 (19%) | 1 (0.3%) | 105 (27%) |
| web, clean | 296 | 225 | 61 | 1 | 4 |
| Jastrow | 1,000 | 627 | 154 | 0 | 219 |
| Sefaria linker | 1,000 | 777 | 24 | 1 | 198 |

On 2026-12-28 the held-out web set was rebuilt the same way (the same 678 rows; texts and labels
only, not scored and its failures not read): 123 texts got their bracket back, none of them
resolves as written, so the mangled and clean counts stay 382 and 296; 20 labels changed (the
commentary the link opens). The tables above are of the cut texts and the old labels.

The 15 Jastrow and 8 linker links lost are the no-text check (counted by `rule_value.py`, below;
the rows weren't read). On the development sample of the same sources, every such loss (25 of
1,547 links) was a label that points where Sefaria has no text: Jastrow cites the Tosefta by
Zuckermandel's halachot (`Tosef. Sot. XIV, 9`; Sefaria's Tosefta Sotah 14 has fewer), and the
linker's own output has verses that don't exist (`Gen. 30:80`, `Ex. 27, 38`, `Kohelet 8:29`).

## Which rules carry the weight, and do they generalize? (2026-12-09)

`pipeline/rule_value.py` replays the resolver offline from the memo of Sefaria's answers and
attributes each link to what found it first (the citation as written, a candidate rule in
`citenorm/rules.py`, a Sefaria suggestion, the title list) and each final refusal to the answer it
refused, scored against the label. First finder is not marginal value: without a rule, a later
candidate might find the same link. WRONG includes writer-side label noise.

**Overfitting, in short:** the wrong-link rate holds on held-out data (mangled 0.3% held-out vs 0.9%
development; Jastrow 0 and linker 1 per 1,000), and held-out coverage is no worse (70% correct or
coarser vs 64%). Where development fit shows is in the narrow rules made from development misses: at their
development share, the 269 held-out mangled links would include ~8 from the spelling swaps, ~3-4
each from the I/II-book markers, casing, and leading Hilchot, and ~1 from Sefer HaChinukh; each has
0. Most of them have 0-1% WRONG on development, so the cost is upkeep, not mislinks. The held-out
web set is small and in a different register (Stack Exchange comments, Wikiquote, Wiktionary), so
its links come mostly from generic rules: two levels kept (31%), corpus prefixes and junk (20%), a
Sefaria suggestion (15%), trimming to the first reference (13%).

**Most links, development mangled (n=4,636 good links; WRONG rate):** a Sefaria suggestion 1,263
(2.0%); the prefix/tail strip ("ArtScroll", "Masechet", trailing junk; listed by the comment above
it, "a trailing Hebrew year") 1,171 (0%); the title list 395 (2.0%); an unclosed parenthesis 269
(1.1%; mostly our mining's doing, not the writers': until 2026-12-27 `web_pairs.clean_anchor`
cut a closing bracket whose opening one stayed, `Magen Avraham (4:20)` -> `Magen Avraham (4:20`;
642 development rows end that way; of 100 whose pages were read, every one is closed there, #123); Ashkenazi final -s for tav 243 (0.4%) and -os/-us endings 222 (0%); spelling swaps 133;
Hebrew book names 120; Rambam sections 109. On Jastrow (held-out), Roman numerals: 538 of 781.

**Riskiest rules (development WRONG rate):** trim to the first reference 81 good / 7 WRONG (8%);
Shulchan Aruch section abbreviations 24/3 (11%); Wikipedia-style locators 40/3 (7%; held-out
2/1); keep two levels 53/3 (5%); quoted Hebrew abbreviations 42/2; two bare numbers 1/1.

**Refusals, WRONG prevented / good links lost (development mangled+clean; held-out):**

| refusal | development | held-out |
|---|---|---|
| Sefaria has no text | 56 / 11 | 4 / 22 (labels to empty places, above) |
| a Talmud side (a/b) the citation doesn't give | 13 / 0 | 0 / 0 |
| a chapter read as a daf | 7 / 0 | 0 / 0 |
| the numbers are the verse a midrash comments on ("to II, 15") | 0 / 0 | 11 / 3 |
| "Hilchot X" also another work's | 7 / 4 | 0 / 0 |
| like-numbered parts (Chayei Adam) | 5 / 5 | 0 / 2 |
| a Shulchan Arukh section the citation doesn't name | **1 / 24** | 0 / 3 |

The Shulchan Arukh section refusal (`Kaf HaHayim 92:8`) costs the most for the least: the
section Sefaria fills in matched the label 27 times and missed once. It is a principle
(don't choose what the text doesn't say), so dropping it is the owner's decision.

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

**Hebrew Wikipedia's citation templates** (2026-12-13, code bb036c6c1f; `hewiki_templates.py eval`;
2,097 pairs labeled by the template's parameters; held out for the Hebrew rules, aggregates only):

| template | n | correct | coarser | WRONG | unresolved |
|---|---|---|---|---|---|
| Mishnah | 359 | 317 | 42 | 0 | 0 |
| Yerushalmi | 286 | 251 | 35 | 0 | 0 |
| Bible, read by Sefaria as written | 144 | 142 | 0 | 1 | 1 |
| Bible, long form (`ספר שמות, פרק כ"ג, פסוק ט"ו`) | 336 | 0 | 0 | 0 | 336 |
| Bavli (`תלמוד בבלי, מסכת ברכות, דף ה', עמוד א'`) | 507 | 13 | 0 | 0 | 494 |
| Shulchan Arukh | 465 | 0 | 0 | 0 | 465 |

Two causes, each reproduced on examples built from the template's form (not on the set's rows):
- **A bug:** Sefaria reads `שולחן ערוך, אורח חיים, סימן רע"א, סעיף א'` right, and the refusal "picks a
  section of the Shulchan Arukh the citation doesn't name" rejects it: `_names_a_section` knows
  the section names in Latin letters only. In Sefaria's Hebrew development sample it costs 6 of
  2,000 citations (0.3%); on the templates, all 465.
  **Fixed 2026-12-13** (code b6c9bdf087; the four sections in Hebrew, written out or abbreviated,
  with a prefix letter): Shulchan Arukh templates 0 -> 465 of 465 correct; Sefaria's Hebrew linker
  spans, development 294 -> 300 linked, held-out 295 -> 298, WRONG unchanged (0 and 3); Krupnik,
  Radak, the English development set and the benchmark unchanged. A Hebrew citation naming only
  the section (`או"ח סימן רע"א`) is the `bare_section` convention: `strict` leaves it unlinked.
- **Not read:** the Hebrew reader doesn't parse the long forms (`מסכת X, דף Y, עמוד Z`,
  `ספר X, פרק Y, פסוק Z`). Outside the templates they are rare: 1 in 2,000 in Sefaria's
  Hebrew development sample.

## Sefaria's linker (find-refs), measured directly (2026-12-03, rerun 2026-12-22)

`pipeline/linker_eval.py` sends the development citations to find-refs (25 per request, one per
line), scores its answers like citenorm's, and resends alone the answers that used context (in a
batch, the context can come from a neighboring line). Each run has its own folder and answer cache
(`--run NAME`); `diff OLD NEW` compares two runs per citation.

Development, all 19,227 citations (17,435 distinct), final answers:

| Run | Mangled correct | coarser | WRONG | unresolved | crashed | Clean WRONG |
|---|---|---|---|---|---|---|
| 2026-12-03/07 | 2,839 | 1,638 | 161 | 2,276 | 81 | 263 |
| 2026-12-22 | 2,869 | 1,655 | 162 | 2,308 | 0 | 263 |

Between the runs (distinct citations): the 81 crashes (HTTP 500 on a line ending inside an unclosed
"("; the ")" was cut by our mining, above, not by the writers) are gone - 43 now right, 37 unresolved, 1 WRONG (`Shulchan Aruch OC (100:1`, read as the
Shulchan Arukh; the writer linked Mishnah Berurah 100:1) - and 5 unresolved became right. No other
citation changed its outcome or its reference, though Sefaria's title list grew by 4,187 titles
between 2026-11-24 and 2026-12-22. One option considered: 98.1% right (16,391/16,710); two: 27.9% (41/147).

A confidence for each find-refs answer (`pipeline/linker_calibrate.py`): a logistic model on
features of the answer's debug record (options considered, context, part classes, matched title,
range, commentary), never the label. Fit on the 2026-12-22 development answers (15,090 linked):
in 5-fold cross-validation each band's mean confidence is within about a point of its right %
(0.99+: 99.6% of 4,946; 0.95-0.98: 96.5% of 5,004; below 0.5: 28% of 139). Checked on the
held-out web pairs (find-refs run 2026-12-22, batch mode; 523 linked answers, 98.5% right):
0.99+: 136 of 136 right; 0.98-0.99: 257 of 258; 0.95-0.98: 121 of 125; below 0.5: 0 of 3.
Keeping answers at 0.98 or above keeps 75% of them with 1 wrong of 394 (all answers: 8 of 523).
Brier 0.0098 against 0.0151 for a constant. One held-out answer used context; it is wrong.

### citenorm as a careful client of the linker (2026-12-24)

`pipeline/linker_client.py` asks which find-refs answers citenorm's own checks would accept: one
reading and one reference; no context; `_guess_reason` (nothing filled in the citation never said);
the title-words guard (`_guard_reason`) on citenorm's own spellings of the citation; and
`_structure_reason` (text there, read from the API memo only; a few works not in it are kept
unchecked). Then "citenorm, else the linker": citenorm's answer, and where citenorm leaves the
citation unlinked, an accepted linker answer, optionally only above a confidence. Offline, on the
2026-12-22 find-refs answers; citenorm at code 0a07d7a112. Distinct citations; "good" = correct,
coarser or finer; WRONG as a share of linked answers.

| Mangled | development n=6,986: good | WRONG | held out n=382: good | WRONG |
|---|---|---|---|---|
| linker as it answers | 4,304 | 159 (3.38%) | 220 | 3 (1.28%) |
| linker, all checks | 3,225 | 28 (0.82%) | 182 | 0 |
| linker, all checks but words | 4,266 | 125 (2.70%) | 220 | 1 |
| citenorm alone | 4,398 | 63 (1.34%) | 269 | 1 |
| citenorm, else linker (all checks) | 4,428 | 64 | 277 | 1 |
| citenorm, else linker (all but words) | 4,952 | 121 (2.25%) | 301 | 1 |
| ... and confidence >= 0.99 | 4,513 | 68 | 275 | 1 |
| ... and confidence >= 0.98 | 4,682 | 91 | 289 | 1 |

- With all of citenorm's checks the linker adds little behind citenorm: +30 good links and 1
  WRONG on development, +8 and none held out. The words guard does almost all the refusing; it
  was made for Sefaria's title suggestions, and on linker answers it mostly refuses Sefaria's own
  alternate titles and conventions ("BM 61b" as Bava Metzia, "Menachos 4:1" as the Mishnah),
  which citenorm accepts too when `/api/name` matches a spelling directly.
- Without the words guard the fallback adds 554 good links on development and 58 WRONG (about
  9% of what it adds, against citenorm's 1.3%); held out, +32 good and no WRONG. The held-out
  sample is too small to tell a 9% rate from a 1% one (its WRONG counts are 0-3).
- A confidence cutoff keeps most of the WRONG out: at 0.99, +115 good and +5 WRONG on
  development (in-sample: the model was fit there), +6 good and none held out; at 0.98, +284 and
  +28, held out +20 and none.
- Clean citations gain nothing (citenorm leaves 4 of 295 held-out, 74 of 10,449 development
  unlinked); without the words guard the fallback adds 3 WRONG there held out, and the
  confidence cutoff removes them.
- What it would mean: a fallback gives up "unlinked, never mislinked" at some measured rate.
  Whether to offer it (opt-in, as a setting), and at which cutoff, is the owner's decision.
- Decided (owner, 2026-12-24): opt-in, at 0.99, without the words guard. Built as
  `citenorm/linker.py` (`resolve(..., linker_fallback=True)`, `citenorm --linker-fallback`). Its
  features and confidence are the measurement's, one copy (the pipeline imports them): equal on
  all 17,382 linked answers of the two runs, and a refit on the development run reproduces
  `citenorm/linker_model.json` byte for byte. Two differences from the measurement: the structure
  check asks Sefaria where the measurement read only the memo (a work it lacked was kept, "not
  checked"), so it can only refuse more; and the linker is asked live, so its answers can change
  with Sefaria's releases (the model was fit on the 2026-12-22 answers; the canary doesn't watch
  the linker). The held-out sample behind "+6, none wrong" is small: its wrong count could not
  tell a 1% rate from a 9% one.

### Alternate titles for Sefaria, from what citenorm links and the linker doesn't (2026-12-24)

`pipeline/alt_titles.py` (offline) takes the development citations in a form Sefaria doesn't read
as written where citenorm has the writer's work (correct or coarser) and the linker (2026-12-22
run: 25 citations per request; only answers that used context were resent alone) left it
unlinked or linked it WRONG: 701. Sent alone (norm-operator, 2026-12-27, #123), 8 of the 214
below link correctly. Each one's written name is
the text before its first number, without trailing locator words, "the Talmud" prefixes
(`Gemoro`, `Masechta`, `Babylonian Talmud`, the academic `b`) and punctuation. Names are
compared with Sefaria's title list as the canary saved it on 2026-12-22 (71,659 titles; case,
apostrophes, commas, periods and parentheses ignored).

- 47 are a gloss Sefaria's convention reads as the Shulchan Arukh (`Rema OC 51:7`): not titles.
- 214 have a name Sefaria already holds; the linker missed them for something else. The
  groups below are the first regular expression that matches the text, not a tested cause:
  with the suspected cause taken out and each citation resent alone (norm-operator, 2026-12-27,
  #123), 133 of 203 link, and some labels are wrong (`Tanchuma Beshalach 1.4`, labeled a dot,
  fails with a colon too and links with a comma after `Tanchuma`; `Mishna Berurah 444/8` is
  labeled a locator word for `Mishna`). The unclosed parentheses are our mining's (above), but
  the misses are real: with the ")" restored, 19 of the 20 still don't link, and 11 of the 20
  link once the brackets are taken out (`Magen Avraham (4:20)` fails, `Magen Avraham 4:20`
  links; norm-operator, 2026-12-27, #125). As
  labeled: a locator
  word or sign it doesn't parse (`Kitzur Shulchan Aruch, chapter 45, paragraph 23`, `siman 28,
  § 6`, `s.k.`) 53; a prefix (`Talmud Bavli, Ketubot 61b`, `Sefaria: Pesachim 108a`) 33; an
  unclosed parenthesis 20; text after the locator (`– sefaria.org`, a translation's name) 19;
  numbers joined by `;`, `/`, `,` or a dot, or three levels 15; other 74 (bare `Aruch
  HaShulchan`, a work's parts, and some plain ones). Checked live on 2026-12-24: `avoda zara 43a`
  gets no span at all while `Avodah Zarah 43a` links; `Sefer HaIkkarim 1:1`, `Pirkei d'Rabbi
  Eliezer 30:6` and `Tanchuma Noach 18:3` are found and fail to link.
- 440 have a name Sefaria lacks: 303 names. A name is proposed as an alternate title of the work
  of citenorm's answer when citenorm's answers give it one work, the work's book or part number
  (`I Chronicles`, `Guide for the Perplexed, Part 3`) is in the name, it holds 2+ development
  citations, and the writers' links (Sefaria's normalized reference) name that work for 95%+ of
  every development citation with the name. Proposed: 63 names, covering 155 of the 701
  (`Sifre to Deuteronomy` 24, `Yalkut Shimoni on the Torah` 7, `Midrash Tehilim`,
  `Pirkei de'Rabbi Eliezer`, `Minchas Chinuch`, `S"A O"C`, `Pesikta Rabbasi`, ...); 11 of them
  are "X on Y" layouts (51 citations). Refused: 4 names whose citenorm answers name several
  works (`Moreh Nevuchim`, `Shmuel`), 7 without the work's number (`Chronicles`, `Samuel`), 11
  where writers disagree (`Shulchan Aruch` alone, `Biur`, `B"M`). One citation alone: 218
  names.
- Held out (counts only; nothing chosen by them): 4 of 678 citations carry a proposed name, and
  each writer linked the proposed work; of the 151 held-out citations in mangled form that the
  linker missed, a proposed name covers 1.

So the proposed titles are precise but reach little beyond the citations they came from: the
spellings are an open tail (LESSONS 7), and a list of titles fixes them one at a time. The
locator forms, the prefixes, and lowercase or apostrophe spellings of titles Sefaria holds are
patterns, not titles: reports on the linker's parsing would reach further than a title list.
Not measured: whether the linker links a citation once its title is added (the locator must parse
too). The list (pipeline/alt_titles/2026-12-22.csv, gitignored) is development data only.

## Running it

```bash
python3 test_rules_offline.py                        # offline
python3 benchmark.py --strict                        # networked, ~minutes with a warm cache
python3 canary.py                                    # networked: benchmark + trap asked afresh, diff vs last run (RELEASING.md)
python3 pipeline/web_pairs.py eval                   # networked; per-output cache in pipeline/web_pairs_raw/
python3 pipeline/web_pairs.py eval --out pipeline/web_pairs_raw/web_pairs_full.json   # the full set; hours
```

Caches must be cleared when the code they cache changes (each eval output has its own resolver
cache, so concurrent runs don't overwrite each other).

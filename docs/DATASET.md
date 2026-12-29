# The citation-to-Sefaria dataset

About 19,000 real citations of Jewish texts, as people wrote them, each paired with the
Sefaria reference they linked it to. Built for evaluating citation normalizers and linkers.

**Published:** https://huggingface.co/datasets/esafern/torah-citations-to-sefaria
- v4, 2026-12-29, revision `e4fe334b`, built at commit 736c2a8 (git tag `dataset-v4`).
- v3, 2026-12-25, revision `b62e5a76`, built at commit 9e31f6b (git tag `dataset-v3`).
- v2, 2026-12-02, revision `67d6031e`, built at commit a513266 (git tag `dataset-v2`).
- v1, 2026-11-25, revision `12906d3e` (git tag `dataset-v1`).
Rebuilt by `pipeline/export_dataset.py`. The section between the markers below is the dataset card.

**v2 (published 2026-12-02):** 19,925 pairs (7,625 needing normalization), a `categories`
column, a Hebrew part (`hebrew` config, 504 pairs), and new sources: Stack Exchange comments,
English Wikiquote and Wiktionary, Mi Yodeya posts since 2026-11-24. Built in `dist/hf-dataset/`
and uploaded with the owner's Hugging Face login. To build it
(networked steps gently, one at a time):

```bash
python3 pipeline/web_pairs.py miyodeya_api 2026-11-24      # new posts, own file
python3 pipeline/web_pairs.py wikipedia_refresh en he       # today's links, own files
python3 pipeline/web_pairs.py comments judaism hermeneutics history christianity   # (venv with py7zr)
python3 pipeline/web_pairs.py wikimedia en.wikiquote.org en.wiktionary.org
python3 pipeline/web_pairs.py verify 1000000 --out pipeline/web_pairs_raw/web_pairs_v2.json
python3 pipeline/web_pairs.py verify_he
python3 pipeline/sefaria_pairs.py index                     # categories, from Sefaria's database dump
python3 pipeline/export_dataset.py --src pipeline/web_pairs_raw/web_pairs_v2.json
```

**v3 (published 2026-12-25, revision b62e5a76293c853431fd7363326f76f8b2fcff11; the four files
checked against the build by their git blob hashes):** v2's two
parts unchanged (`test.jsonl` and `test_he.jsonl` byte for byte equal to v2's build) plus a
`hebrew_templates` config, 2,097 pairs from Hebrew Wikipedia's citation templates (Talmud 793:
Bavli 507, Yerushalmi 286; Tanakh 480; Shulchan Arukh 465; Mishnah 359; 613 resolve as written),
checked live on 2026-12-13. Built from the same sources as v2 (no new mining):

```bash
python3 pipeline/hewiki_templates.py mine                   # networked, once
python3 pipeline/hewiki_templates.py verify                 # networked: each label checked on Sefaria
python3 pipeline/export_dataset.py --src pipeline/web_pairs_raw/web_pairs_v2.json
```

Published with the owner's Hugging Face login, from the builder worktree, where `dist/hf-dataset/`
is: `hf auth login`, then `hf upload esafern/torah-citations-to-sefaria dist/hf-dataset .
--repo-type dataset`; norm-operator tags `dataset-v3` on the build commit (docs/RELEASING.md).

**v4 (published 2026-12-29, revision e4fe334bf8f4a93e21991ce99c4672fe1f97baee; the four files
checked against the build by their git blob hashes; the reviewer's choice 1 of
docs/notes/DATASET-V4.md, #165):** v3's rows
and fields, the two faults of v3 fixed in its texts and labels; no new mining, no page drift.
The sets are v3's English and Hebrew rows after `pipeline/remine.py`'s bracket fix and relabel
(docs/notes/REMINE-2026-12-27.md; in `pipeline/web_pairs_raw/remine_2026-12-27/sets/`,
gitignored). Checked row by row against v3's build: English (19,925) 758 texts, 416 labels and
their 416 `categories`, 153 `resolves_as_written` false -> true (all 153 among the changed
texts); Hebrew (504) 12 texts, 30 labels and their 30 `categories`; `hebrew_templates` (2,097)
byte for byte equal; no other field, row or order differs.

```bash
S=pipeline/web_pairs_raw/remine_2026-12-27/sets
python3 pipeline/export_dataset.py --src $S/v2_relabeled.json --src-he $S/he_relabeled.json --out dist/hf-dataset-v4
```

Published with the reviewer's Hugging Face login, from the builder worktree: `hf auth login`,
then `hf upload esafern/torah-citations-to-sefaria dist/hf-dataset-v4 . --repo-type dataset`;
norm-operator tagged `dataset-v4` on the build commit, 736c2a8.

<!-- HF-CARD-START -->
---
license: cc-by-sa-4.0
language:
- en
- he
pretty_name: Torah citations linked to Sefaria
size_categories:
- 10K<n<100K
task_categories:
- text-classification
tags:
- entity-linking
- citations
- jewish-texts
- sefaria
- talmud
- torah
configs:
- config_name: default
  data_files:
  - split: test
    path: data/test.jsonl
- config_name: hebrew
  data_files:
  - split: test
    path: data/test_he.jsonl
- config_name: hebrew_templates
  data_files:
  - split: test
    path: data/test_he_templates.jsonl
---

# Torah citations linked to Sefaria

About 19,000 citations of Jewish texts (Tanakh, Talmud, Mishnah, Midrash, halachic codes,
commentaries) exactly as people wrote them in English, each paired with the
[Sefaria](https://www.sefaria.org) reference they hyperlinked it to.

Many are written in the shorthand and transliterations of English Torah writing
("Berachos 5a", "S\"A O\"C 271:1", "Hilchos Eidus 4:1", "Pirke De-Rabbi Eliezer, chapter 24"),
which makes this a test set for citation normalization and entity linking.

## How it was made

When a writer hyperlinks a citation to sefaria.org, the link text is the citation as a person
wrote it, and the link target is a reference the writer chose. So each pair is labeled by its
writer, not by an annotator or a model.

1. Every link to sefaria.org was collected from:
   - Mi Yodeya (Judaism Stack Exchange): the archive.org data dump of April 2024, and
     posts since then through the public Stack Exchange API;
   - English Wikipedia (articles that link to Sefaria, through the MediaWiki API);
   - the Hermeneutics, History and Christianity Stack Exchange sites (data dumps);
   - (v2) comments on Mi Yodeya and those sites (Markdown links in the dumps), and English
     Wikiquote and Wiktionary.
2. A pair was kept only if the link text names a work and contains a number, and every number
   in the link text appears in the link target. This drops prose links ("writes", "here") and
   links whose text and target disagree (e.g. text "Shabbat 105b", target Joshua 24:31).
3. Each link target was checked live against Sefaria's `/api/name` and normalized to
   Sefaria's canonical form (`sefaria_ref`). Dead links were dropped.

## Fields

| Field | Meaning |
|---|---|
| `citation` | The link text: the citation as written. |
| `sefaria_ref` | The canonical Sefaria reference of the link target. |
| `sefaria_url` | The link as the writer made it. |
| `categories` | Sefaria's category path for the cited book, e.g. `["Talmud", "Bavli", "Seder Moed"]` (from Sefaria's index). For breaking results down by kind of text. |
| `resolves_as_written` | `true` if Sefaria's `/api/name` already resolves `citation` as written (12,453 of the 19,925 English rows in v4, 62.5%); `false` if it needs normalizing (7,472, 37.5%, the interesting part). |
| `source` | Where it came from (see above). |
| `source_url` | The post or article, for attribution. |

## Versions

- **v4 (2026-12-29):** the same rows and fields as v3; two faults of v3 fixed (below). English:
  758 citations get their closing bracket back, 153 of them now resolve as written; 416 labels
  (and their categories) now name the commentary the citation names. Hebrew: 12 citations, 30
  labels. `hebrew_templates` unchanged.
- **v3 (2026-12-25):** v2 plus the `hebrew_templates` config (2,097 pairs).
- **v2 (2026-12-02):** 19,925 English pairs, a `categories` column, the `hebrew` config (504
  pairs), Stack Exchange comments, English Wikiquote and Wiktionary.
- **v1 (2026-11-25):** the first release.

Two faults of v3 (v2's rows), fixed in v4:

- **Cut brackets.** The link text was cleaned of stray brackets at its edges, and a closing
  bracket whose partner stayed in the text was cut too: the writer's `Magen Avraham (4:20)`
  appears as `Magen Avraham (4:20`. 758 English and 12 Hebrew citations in v3.
- **The commentary's label lost.** A link that opens a text with a commentary beside it (Sefaria's
  `p2=` or `with=`) was labeled with the text, though the citation names the commentary: `Rashi
  on Bereshis 42:24`, linked to Genesis 42:24 with Rashi beside it, was labeled Genesis 42:24. v4
  labels it with Rashi's reference, each new label checked on Sefaria. 416 English and 30 Hebrew
  labels in v3.

## Known noise and caveats

- **The label is the writer's choice.** Sometimes it's more or less specific than the text
  (text "Yevamot 3b", link Yevamot 3b:17), or it points at the commentary the writer was
  reading rather than the cited verse (text "Kiddushin 81a", link Ritva on Kiddushin 81a). A
  fair scorer treats "less specific but containing" and "same place, different commentary layer"
  separately from wrong answers.
- **A commentary named but not in the label** remains in some rows after v4's fix: a commentary
  named in a way the fix doesn't read ("D\"H ...", "his commentary to ...", "Targum Yonasan"),
  named outside the link text, or cited after the place ("Bamidbar 13:23 and Rashi there"), and
  panels Sefaria has no reference for keep the text's label.
- **Some links don't match their text** despite the filter (a typo'd verse, the wrong book).
  In a manual review of disagreements, roughly half were writer-side noise.
- **Some citations are genuinely ambiguous** without their surrounding sentence ("YD 289" could
  be the Shulchan Arukh or the Tur; "Shmuel 23:8" could be I or II Samuel).
- **Verse numbering:** a few writers use Christian chapter/verse numbering (Genesis 32:32 vs
  Sefaria's 32:33).
- **Hebrew (`hebrew` config):** citations written in Hebrew script, from Hebrew Wikipedia,
  Wiktionary and Wikisource, and the Hebrew links on Mi Yodeya and English Wikipedia (`רד"ק על תהלים פרק מ"ז פסוק א'`). Most Hebrew Wikipedia links name no work in their text
  (`פרק ה' משנה י"א`), so few pass the filter: a seed, not a benchmark. Numbers in Hebrew letters
  are read as numerals only when they look like one (`קכ"ג`, `ט"ו`), not abbreviations (`רמב"ם`).
- **Hebrew templates (`hebrew_templates` config):** the text Hebrew Wikipedia shows for its
  citation templates for the Bible, Mishnah, Bavli, Yerushalmi and Shulchan Arukh
  (`{{בבלי|ברכות|ה|א}}` shows `תלמוד בבלי, מסכת ברכות, דף ה', עמוד א'`), paired with the
  reference the template's parameters name. These labels come from the template, not from a link a
  writer chose, and the text is the template's standard form, not free writing. `sefaria_url` is
  the label's URL. Left out: templates that show only part of the reference ("without the book"),
  that name a commentator (the template's reference is the text it comments on), or that give a
  range.

## License and attribution

CC BY-SA 4.0, inherited from the sources (Stack Exchange and Wikipedia content is CC BY-SA).
Each row's `source_url` is its attribution. The Sefaria references are facts about Sefaria's
public library; this dataset is not made or endorsed by Sefaria.

## Citation

Built with [citenorm](https://github.com/esafern/sefaria-citation-normalizer), a normalizer
that proposes candidate spellings and lets Sefaria verify them. Its evaluation scripts
(`benchmark.py`, `pipeline/web_pairs.py eval`) score against this set.
<!-- HF-CARD-END -->

# Dataset v4: what it holds (decided, built and published 2026-12-29)

**Decided** (the reviewer, 2026-12-29, in norm-operator's pane; #165): choice 1, the fixes
alone on v3's rows, no added fields (no `label_from`, no old label); `hebrew_templates`
unchanged. Built 2026-12-29 in `dist/hf-dataset-v4/` (docs/DATASET.md, "v4"); the counts as
below, checked row by row against v3's build. Published 2026-12-29 (the reviewer's upload):
Hugging Face revision e4fe334bf8f4a93e21991ce99c4672fe1f97baee, its four files equal to the
build by git blob hash; tag `dataset-v4` on 736c2a8 (norm-operator).

Written 2026-12-28 (#160), before the decision; the sections below are as written then. Counts are from the re-mine of
2026-12-27 (docs/notes/REMINE-2026-12-27.md); its files are in
`pipeline/web_pairs_raw/remine_2026-12-27/sets/` (gitignored).

## What it would change against v3

v3's two web parts are v2's rows (`test.jsonl`, 19,925 English pairs; `test_he.jsonl`, 504
Hebrew), plus the `hebrew_templates` config (2,097). v4 would keep the same rows and fix two
faults in their texts and labels, the fixes the development set, the web sample and the held-out
web set received on 2026-12-28:

- **Brackets** (#123): the miners cut a closing bracket whose partner stayed in the text
  (`Magen Avraham (4:20)` became `Magen Avraham (4:20`). English: 758 texts get it back, 153 of
  them then resolve as written (`resolves_as_written` false -> true). Hebrew: 12 texts, none
  changes `resolves_as_written`. v3 states no such fault; users of `citation` see the cut text.
- **Labels from the commentary the link opens** (audit 2026-12-27): a link to a text with a
  commentary beside it (`?p2=`, `with=`) was labeled with the text, though the citation names the
  commentary (`Rashi on Bereshis 42:24` labeled Genesis 42:24). English: 416 labels change (p2
  179, with 237); Hebrew: 30. v3's card names this noise among its caveats ("it points at the
  commentary the writer was reading"); v4 would remove most of the cases where the citation names
  the commentary, and the card's caveat would say what remains (a commentary named outside the
  link text, names the fix doesn't guess, such as "D"H ...").
- `hebrew_templates`: unchanged (its texts come from templates, not link anchors).

The card's counts (needing normalization, about 62% / 38%) and the version list would change; the
fields would not. Two fields could be added, if wanted: the old label of a relabeled row and how
it was found (`label_from`: p2 or with), so a user can compare with v3.

## The choice it needs

1. The fixes alone, v3's rows (`v2_relabeled.json`, `he_relabeled.json`; same row count), as the
   sets of 2026-12-28 were rebuilt: one cause per change, comparable row by row with v3.
2. Or the full re-mine: today's pages, 19,959 English and 514 Hebrew rows (pages edited or gone
   since 2026-12-01 change some rows; Wikipedia pages and Mi Yodeya posts gained links).

Either way the build is `pipeline/export_dataset.py --src <set>` into a fresh `dist/` folder (v3's
build stays), checked against the set before any upload; publishing is the owner's login, and the
tag `dataset-v4` norm-operator's (docs/RELEASING.md).

**Recheck, 2026-12-29 (#171): each claim below, traced in Sefaria's source at the commit it
cites (c18cf5a) or run, and whether it holds.** #1016 is closed; nothing is to be posted. The
wrong items were sent to norm-operator for the reviewer. By LESSONS 24: the symptom rechecked
live (2026-12-29, below), the cause traced, the fix not run (untested).

One failing input, step by step (c18cf5a; title list of 2026-11-24 for which strings are
titles): `/api/name/Bava metzia 58b` -> `get_name_completions` -> `Ref("Bava metzia 58b")` ->
`__clean_tref`: `"Bava metzia 58b"` (first letter already upper; no `_` or `:`) ->
`__init_tref`: no dash, `parts` = `["Bava metzia 58b"]`, `base` the same -> title dict: no key
`"Bava metzia 58b"`; term dict: no match (assumed from the live answer: a term match would
reinit to a ref) -> the scan tries `"Bava metzia 58b"`, `"Bava metzia"`, `"Bava"`, none a
title -> `InputError("Could not find title in reference: Bava metzia 58b")` -> caught in
`get_name_completions`, `ref` None -> `is_ref: false`, completions from the autocompleter.
Live 2026-12-29: `is_ref` false, completions `Bava Metzia`, `Mishna Bava Metzia`. Matches.

- `__clean_tref` capitalizes only the first character (L2553-2557): traced, right.
- `__init_tref` looks title prefixes up in `library.get_title_node_dict()`, an exact-match dict
  (L2593-2598): traced, right. `get_title_node_dict` returns `_title_node_maps[lang]`, a plain
  dict; the term dict before it is exact too. `/api/name` calls `Ref(name)` in
  `get_name_completions` (reader/views.py), so its `is_ref: false` is this path: traced, right.
- "One-word titles work in any case": **wrong as stated.** Only the first character is
  uppercased, so `berakhot 2a` resolves but `BERAKHOT 2a` and `bERAKHOT 2a` don't (traced; live
  2026-12-29: `is_ref` false for both). Right for lowercase input only, which is what the
  original report showed.
- "It's in `Ref()`'s title lookup, so every endpoint that builds a `Ref` is affected, including
  the linker": **wrong for the linker; not traced when posted.** The linker matches titles in
  its own trie (sefaria/model/linker/match_template.py, keys are term titles as stored) and
  calls `Ref()` only as a fallback (`resolve_raw_ref_using_ref_instantiation` in
  ref_resolver.py). The find-refs row was a run of 2026-11-24; its cause was assumed. Live
  2026-12-29, find-refs resolves `Bava metzia 58b` and `BERAKHOT 2a` (to Bava Metzia 58b,
  Berakhot 2a), while `/api/name/Bava metzia 58b` is still `is_ref` false.
- The other endpoints (`/api/v3/texts`, `/api/links`, `/api/related`): run 2026-11-24; the v3
  404 text, "Could not find title in reference", is `__init_tref`'s InputError (traced). Not
  rerun.
- The autocompleter lowercases its input (`autospell.normalizer`, L96): traced, right.
- 1,097 case-variant groups; "no group maps to two different refs"; 1,093 of 1,093 synthetic
  miscasings fail: run live 2026-11-23/24 (evidence/casefold_groups_check.py, _results.json:
  1,067 groups consistent, 30 with a member that didn't resolve, 0 divergent). Right as counted;
  "I resolved every title" means every title was sent, not that every one resolved. Not rerun.
- 104 of ~8,800 Halachipedia citations resolve when only the title's casing is fixed: run
  (evidence/case_fallback_harness.py: an offline stand-in for the lookup recased each citation,
  and the recased text was sent to `/api/name` live; 104 resolved, 64 still not). Not rerun.
- 18 alt titles starting with a lowercase letter can never match: traced, right
  (`__clean_tref` uppercases the input's first character before the exact lookup).
- **The proposed fix: untested, and the comment didn't say so.** Only the lookup step was
  simulated offline (the harness above, which assumes all casings of a title are one node and
  doesn't model the ambiguity rule); the change to `text.py` was never run in Sefaria's code.
  Its claims ("refs that parse today never reach the new code", "Hebrew is untouched") are
  read from the design, not tested. Through `Ref()` it would reach the linker only by that
  fallback.
- The closing question offers a PR. Sefaria's README ("A Note on Contributions", read
  2026-12-29) says it rarely prioritizes public code contributions and points people to a
  Powered by Sefaria project instead.

<!-- Comment on https://github.com/Sefaria/Sefaria-Project/issues/1016
     POSTED 2026-11-24 (esafern). Permalinks pinned to master @ c18cf5a (2026-11-23).
     CLOSED by Sefaria 2026-11-30: the linker, not Ref(), is to be the front door for normalizing
     citations (Ref() takes canonical references). Checked 2026-12-27: still closed; live,
     /api/name/Bava metzia 58b still answers is_ref false. -->

This is still happening, and it isn't specific to `/api/links` or to the search index. It's in `Ref()`'s title lookup, so every endpoint that builds a `Ref` is affected, **including the linker**.

**Repro** (production, today):

| query | `Bava Metzia 58b` | `Bava metzia 58b` |
|---|---|---|
| `/api/name` | `is_ref: true` | `is_ref: false`, though `completions[0]` is `Bava Metzia` |
| `/api/v3/texts` | 200 | 404 "Could not find title in reference" |
| `/api/links`, `/api/related` | 434 links | error |
| `/api/find-refs` | resolved | span detected, `refs: null` |

**Cause:**
- [`Ref.__clean_tref`](https://github.com/Sefaria/Sefaria-Project/blob/c18cf5a21703b60048d1698fbc095216fc582422/sefaria/model/text.py#L2553-L2557) capitalizes only the first character (deliberately, per the "Song Of Songs" comment).
- [`Ref.__init_tref`](https://github.com/Sefaria/Sefaria-Project/blob/c18cf5a21703b60048d1698fbc095216fc582422/sefaria/model/text.py#L2593-L2598) then looks up title prefixes in `library.get_title_node_dict()`, which is an exact-match dict.
- So `Rosh hashanah`, `Moed katan` and `Bava metzia` miss, while one-word titles work in any case, which is exactly the pattern in the original report.
- The autocompleter lowercases its input ([`autospell.normalizer`](https://github.com/Sefaria/Sefaria-Project/blob/c18cf5a21703b60048d1698fbc095216fc582422/sefaria/model/autospell.py#L96)), which is why `/api/name` suggests the right title in the same response that says `is_ref: false`.

**Why alt titles don't solve it:** `/api/index/titles` already has 1,097 groups of titles that differ only in case (`Rosh HaShanah`/`Rosh Hashanah`, `Even HaEzer`/`Even Haezer`, even a lowercase `shulchan aruch orach chaim`). Each word with an inner capital doubles the possible casings, and common forms are still missing. In ~8,800 citations from Halachipedia that don't currently resolve, fixing only the capitalization of the title makes **104** resolve, most of them `Kaf Hachaim` (85), plus `Sefer Hachinuch`, `Mishna brurah`, `magen avraham`, `tosefta shabbat` and others.

**Proposed fix:**
- When `__init_tref` raises `InputError`, look the title prefix up once more in a case-folded copy of the title→node map.
- Leave out any case-folded key that maps to more than one node, so the fallback never has to choose between two texts.
- If it matches, re-parse with the stored casing. If the re-parse also fails, raise the original error.

What this changes:
- Refs that parse today never reach the new code.
- It never guesses a spelling: it only resolves to a node the correctly-cased input would already reach.
- Hebrew is untouched.
- I resolved **every** title in all 1,097 case-variant groups live (2,207 titles): **no group maps to two different refs**. A miscasing that isn't in the title list (`Rosh hashanah`-style) fails today for **1,093 of 1,093** groups.
- Side finding: 18 of those alt titles start with a lowercase letter (`vaYikra`, `shulchan aruch orach chaim`, `or zarua, Volume II`, ...) and **can never match**, because `__clean_tref` capitalizes the first letter before the lookup. Data-side case fixes can fail even on their own terms; the fallback would make these work too.

Would you accept a PR along these lines? It's roughly 60 lines in `text.py` plus tests in `ref_test.py`. I'm happy to adjust where the retry lives (e.g. inside `__init_tref` next to the term-dict reinit) if you'd prefer that.

**Recheck, 2026-12-29 (#171): each claim below, traced in Sefaria's source at the commit it
cites (c18cf5a) or run, and whether it holds.** #4150 is closed; nothing is to be posted. By
LESSONS 24: the symptom rechecked live (2026-12-29), the cause traced, the fixes not run
(untested).

One failing input, step by step (c18cf5a; title list of 2026-11-24 for which strings are
titles): `/api/name/Pirke de-Rabbi Eliezer 24` -> `get_name_completions` -> `Ref(...)` ->
`__clean_tref`: unchanged -> `__init_tref`: `parts` = `["Pirke de", "Rabbi Eliezer 24"]`
(two parts, so no "too many -'s"), `base` = `"Pirke de"` -> title dict: no key `"Pirke de"`;
term dict: no match (assumed from the live answer) -> the scan tries `"Pirke de"`, `"Pirke"`,
neither a title -> `InputError("Could not find title in reference: ...")` -> `except
InputError` in `get_name_completions`, `ref` None -> `is_ref: false`, completions from the
autocompleter. Live 2026-12-29: `is_ref` false, completions `Eliezer`,
`Pirke de-Rabbi Eliezer`. Matches.

- The cause: `Ref.__init_tref` splits the whole tref on `[-\u2010-\u2015]` before any title
  lookup (L2573-2578): traced, right. `Ref.__init__` does only `__clean_tref` before it, which
  leaves hyphens alone. `Pirke de-Rabbi Eliezer 24` becomes `base` = `Pirke de`; neither the
  title dict, the term dict nor the word-boundary scan (`Pirke`) finds a title, so
  "Could not find title". A title with two hyphens raises "too many -'s" on the same line:
  traced, right. `/api/name` calls `Ref(name)` (reader/views.py, `get_name_completions`).
- The repro table: run 2026-11-24, rechecked 2026-11-25. Live 2026-12-29:
  `Pirke de-Rabbi Eliezer 24` and `Pirke de-Rabbi Eliezer` still `is_ref` false, with
  `Pirke de-Rabbi Eliezer` among the completions. Right.
- 110 hyphenated titles, 0 resolve: run live 2026-11-25 (evidence/hyphen_titles_results.json:
  tested 110, unreachable 110). Right as of then; not rerun.
- 48 mined citations begin with `Pirke De-Rabbi Eliezer`: a count of our data then; not
  recounted.
- Side findings (19 titles with HTML markup; the `Drafting - Summer - Product Announcements`
  title): run against the title list of 2026-11-25 (the evidence file's html_in_title: 19);
  not rerun.
- **Possible fixes 1-3: untested**, and not labeled so. Fix 1 (match the title before splitting
  the range) is reasoned from the code only; how it treats ranges whose end repeats the title,
  or the "too many -'s" check, was never run. Fix 3 (drop the 110 titles) changes data only;
  its effect is as stated by construction.
- Nothing found wrong. The draft offers no PR; its fixes are suggestions to Sefaria.

<!-- FILED as https://github.com/Sefaria/Sefaria-Project/issues/4150 on 2026-11-24 (esafern).
     Permalinks pinned to master @ c18cf5a (2026-11-23). Repro re-checked live 2026-11-25.
     Evidence: docs/upstream/evidence/hyphen_titles_results.json. Post everything below this comment.
     CLOSED by Sefaria 2026-11-30, "not a bug": the linker, not Ref(), is to be the front door for
     normalizing citations. Checked 2026-12-27: still closed; live, /api/name/Pirke de-Rabbi
     Eliezer 24 still answers is_ref false. -->

**Title:** Titles containing a hyphen can never be resolved: `Ref()` splits on `-` before looking up the title (110 of 110 hyphenated titles unreachable)

**Repro** (production, today):

| query | result |
|---|---|
| `/api/name/Pirke de-Rabbi Eliezer 24` | `is_ref: false` |
| `/api/name/Pirkei DeRabbi Eliezer 24` | `is_ref: true` |
| `/api/name/Rosh ha-Shanah 16a` | `is_ref: false` |
| `/api/name/I Divrei Ha-Yamim 1:1` | `is_ref: false` |
| `/api/v3/texts/Pirke de-Rabbi Eliezer 24` | 404 |
| `/api/name/Pirke de-Rabbi Eliezer` | `is_ref: false`, **while `completions` offers `Pirke de-Rabbi Eliezer` itself** |

`Pirke de-Rabbi Eliezer`, `Rosh ha-Shanah` and `I Divrei Ha-Yamim` are all titles in `/api/index/titles`. The autocompleter suggests them, and picking the suggestion fails.

**Cause:** [`Ref.__init_tref`](https://github.com/Sefaria/Sefaria-Project/blob/c18cf5a21703b60048d1698fbc095216fc582422/sefaria/model/text.py#L2573-L2578) splits the whole tref on `[-\u2010-\u2015]` (the range separator) before any title lookup:

```python
parts = [s.strip() for s in re.split("[-\u2010-\u2015]", self.tref)]
if len(parts) > 2:
    raise InputError(f"Couldn't understand ref '{self.tref}' (too many -'s).")
...
base = parts[0]
```

So `Pirke de-Rabbi Eliezer 24` is looked up as `Pirke de` + a "range end" of `Rabbi Eliezer 24`. A title with two hyphens (`Sheʾelot u-teshuvot Min ha-shamayim`) fails earlier with "too many -'s".

**Scope:** I tested every title in `/api/index/titles` that contains a hyphen or dash, live: **110 titles, 0 resolve**. They're alt titles for:
- Pirkei DeRabbi Eliezer (6, e.g. `Pirke de-Rabbi Eliezer`, `Pirqei de-Rabbi Eli’ezer`)
- Rosh Hashanah (`Rosh ha-Shanah`, `Rosh hash-Shanah`, `Rosh Ha-shana`)
- I/II Chronicles and its commentaries (Rashi, Ralbag, Metzudot: 24)
- Arukh HaShulchan, Shulchan Arukh, Beit Shmuel, Kaf HaChayim, Sefer HaChinukh, Ketzot HaChoshen and Vayikra Rabbah sections (`ha-Shulḥan`, `ha-Ezer`, `Va-Yikra`, ...)
- Sefer HaBachur (15), the Kuzari, Ma'arekhet HaElohut, Megillat HaChashmonaim, Maggid Devarav LeYaakov, Shut Min HaShamayim

Every one of these works also has a hyphen-free title, so no text is unreachable. But the hyphenated forms are often the standard academic transliteration, and they are what people write. In ~35,000 citation links I mined from Mi Yodeya and English Wikipedia, **48 begin with `Pirke De-Rabbi Eliezer`** (e.g. `Pirke De-Rabbi Eliezer, chapter 46`). Every one of them fails today, even though the title is in Sefaria's own list.

**Possible fixes:**
1. **Match the title before splitting the range** (preferred). Find the longest title prefix of the whole tref with the existing word-boundary scan, then split only the remainder on dashes. `Genesis 1-2` is unaffected (title `Genesis`, range `1-2`). `Pirke de-Rabbi Eliezer 24` matches the full title, leaving address `24`. The "too many -'s" check would then count dashes in the address only.
2. **Normalize at index time:** add a dash-free key for each hyphenated title to the title→node map and strip dashes inside the title prefix before lookup. More moving parts than (1).
3. **Data only:** remove the 110 hyphenated alt titles. They're dead today, and the autocompleter is offering users titles that fail. This is the cheapest fix, but it gives up the common academic spellings rather than supporting them.

**Two side findings in the same title list** (happy to split these out if useful):
- 19 titles contain HTML markup, e.g. `<i>Kaf ha-Hayyim</i>`, `<i>Shulḥan Arukh, Even ha-Ezer</i>`. They look like metadata that was pasted in with formatting.
- `Drafting - Summer - Product Announcements` appears in the public `/api/index/titles` list. It may be an internal draft that wasn't meant to be public.

Script and full results: [hyphen_titles_results.json](https://github.com/esafern/sefaria-citation-normalizer/blob/next-work/contribution/evidence/hyphen_titles_results.json).

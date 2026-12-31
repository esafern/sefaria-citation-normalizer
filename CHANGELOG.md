# Changelog

## Unreleased

- Resolver: five citations the loose name matches sent to another book are now unlinked:
  `Yereim (26)` and `Yereyim 45` (Sefer Yereim) were answered as Jeremiah, `Yehashaya 23:10`
  (its writer's Isaiah) as Joshua, and `Maharam Shik 44` and `51` (a responsa) as Maharam on
  Sukkah. A loosely matched Bible name must also end as the Hebrew name does, and a loosely
  matched tractate word must begin and end with a vowel where the tractate's does. Of 63,002
  stored citation strings, 36,909 could be judged from stored answers and 26,093 could not; with
  the audit's stored answers too, six answers changed: the five above, and `Sefer Yeraim 274`
  (Sefer Yereim 274 before, a right answer, now unlinked). Ashkenazi -yo endings (Yirmiyo,
  Yeshayo) and Hoshaya no longer match their books. Still answered wrongly after this change:
  `Milah 1:1` -> Mishnah Meilah 1:1 and `Noda 3:2` -> Mishnah Niddah 3:2 (audit 2026-12-30).
- Opt-in linker fallback, off by default: `resolve(..., linker_fallback=True)` (or a cutoff such
  as 0.99), `citenorm --linker-fallback [--linker-cutoff P]`. For a citation citenorm leaves
  unlinked, it asks Sefaria's linker (find-refs) about the citation alone and takes the answer
  only with one reading, no context, nothing guessed, the structure checks passed, and a
  calibrated confidence at the cutoff (default 0.99; the model in `citenorm/linker_model.json`).
  It gives up "never mislinked" at a measured rate: on development +115 good links and +5 wrong
  (in-sample), held out +6 and none (a small sample); docs/EVALUATION.md. `resolve_info()` says
  which answered (`via`) and the confidence. Not with `conventions="strict"`.
- `canary.py`: a live check of whether Sefaria's answers changed under citenorm. It asks the
  benchmark and the absent-works trap afresh (its own title list and answer cache per run, in
  `pipeline/canary/`), fails on a WRONG or a trap link, and lists every answer that differs from
  the previous run. Answer caches and the cached title list otherwise freeze Sefaria's behavior.
- Resolver: `candidates()` backtracked exponentially on repeated words in its Rambam-sections
  pattern ("Rambam " 16 times and an "x": over 20 s), before any request to Sefaria. Fixed;
  candidates unchanged on 27,410 held citations (audit 2026-12-24; live in the demo since
  2026-12-24).
- Resolver: every request to Sefaria is paced in one place, `polite` seconds after the previous
  one ended; three routes (suggested titles, ref completions, the Hilchot check) sent some
  requests back to back. Answers unchanged (benchmark, web sample).
- Command line: the default answer cache is `~/.cache/citenorm/resolve.<code fingerprint>.json`,
  so an upgrade starts a fresh one (the old `resolve.json` kept older code's answers);
  `--cache-info` names older caches to delete. API: in an outage a batch's other new lookups are
  `unavailable` after the first failure, and none starts after 20 s (`deferred`).
- `release_check.py`: a clean citation turned WRONG fails the check too; `docs/known_wrong.json`
  lists those reviewed. `canary.py`: a title-list change alone is printed, not exit 4.
- Demo and API: a HEAD request gets GET's headers and no body.
- Resolver (2026-12-27): a closed "(M)" after a final number is read as N:M, as an unclosed one
  was (`Menachos 10 (5)` -> Mishnah Menachot 10:5, was a Talmud daf); a daf in parentheses is
  unwrapped; a Sefaria title that repeats one word of the citation is refused (`Ibn Ezra to 5(1)`
  was Ibn Ezra on Ezra); the Hilchot rewrite keeps a named commentator (`Kesef Mishneh on Hilchos
  Teshuva 2:5` was the Rambam's own text). A "/" in a name is encoded; pacing holds across
  threads. On the development set with its brackets and labels fixed, 72 answers
  changed (57 to another outcome), none to wrong (mangled WRONG 63 -> 54).
- Resolver (2026-12-29): a daf in parentheses that Sefaria reads as the whole daf or a range
  (`Shabbat (23a)` -> Shabbat 23, `Sanhedrin (59b)` -> Sanhedrin 59b-60a) is narrowed to the
  side it names, only when Sefaria's answer contains that side. On the development set 45
  answers narrowed (6 now correct, 39 closer), none to wrong.
- Linker fallback: refuses a commentator named outside the linker's span, and an answer with a
  second linked citation. Command line: refuses control characters and over-long lines, prints
  safely on any terminal. API and demo: an IPv6 client is counted by its /64; a cached answer that
  is not a Sefaria link is not served.
- Resolver: the title-list pass, which compares a citation's spellings with Sefaria's titles
  before any request, had no bound of its own, so a crafted citation could take minutes of CPU.
  Now at most 450,000 word matches per citation (`COMPARE_BUDGET`); past it the citation is left
  unlinked and `--explain` names the budget. The most any held citation needs is 279,000, so no
  answer changes. `test_rules_offline.py` checks it (audit 2026-12-27; kept private until the
  demo archive 8cdf70e0 was live, 2026-12-28).
- Evaluation data (2026-12-28): the web sample (`data/web_pairs.json`), the development set and
  the held-out web set rebuilt, the same rows: closing brackets the miners had cut put back, and
  labels taken from the commentary a link opens when the citation names it. Sample: 10 rows now
  resolve as written; mangled WRONG stays 6. Numbers in docs/EVALUATION.md.
- Demo page: lines it doesn't look up are counted, not dropped silently: past the first 20 ("5
  more lines were not checked: the page checks the first 20 lines at a time"), or after the
  server's "please wait" ("... the server asked to wait. Try them again in a minute.").

## 0.4.0 (2026-12-21)

From the audit of 2026-12-20. Answers unchanged: on all 19,227 web citations every answer equals
0.3.0's (7,250 not in Sefaria's own form: correct 2,871, wrong 65, unlinked 2,295).

- Resolver: at most 150 requests to Sefaria for one citation (`REQUEST_BUDGET`); past it the
  citation is left unlinked, and `--explain` says why. The 48-spelling cap bounded spellings, not
  requests. On the web sample the most any citation used is 56 (median 3), so no answer changes.
- `demo/check_demo.py`: an HTTP error from the demo (a 429) is a FAIL line, not a traceback;
  `--version X` fails unless the demo reports version X.
- `test_rules_offline.py` runs without the network (it downloaded Sefaria's title list when it
  wasn't cached, so CI asked Sefaria for it).
- `test_absent_trap.py`: a work Sefaria may now have fails the run (exit 3) until a person reviews
  the match; the summary counts skipped works. `release_check.py` shows a failing check's reason
  from stderr.
- Pipeline: the per-name HTTP 500 of Sefaria's issue #4186 is "absent" in the presence check, not
  an outage; outages are no longer recorded as answers in `wikidata_deathdates.py` and
  `hp_labels.py`; the miners' caches are written atomically; two old most-wanted scripts and
  `verify_cluster.py` deleted.

## 0.3.0 (2026-12-17)

On the 7,250 web citations not in Sefaria's own form: correct 2,776 -> 2,871, unlinked 2,370 ->
2,295, wrong 94 -> 65.

- Resolver: answers are checked against the text's structure on Sefaria (`/api/shape` and the
  index, once per work; Sefaria's text API confirms "no text"). Left unlinked now: a place with no
  text (`Ber 2.25` -> Mishnah Berakhot 2:25), a chapter read as a daf (`Yoma Chapter 2`), one of
  two like-numbered parts (`Chaye Adam 67:8`), the first part when a later one is named
  (`Likutei Moharan II:5`). On the 7,250 web citations not in Sefaria's form: wrong 94 -> 65.
- Resolver: a Shulchan Arukh section named in Hebrew (`אורח חיים`, `או"ח`, `בחו"מ`) counts as named;
  Sefaria's correct reading of `שולחן ערוך, אורח חיים, סימן רע"א` was refused before. A Hebrew
  citation naming only the section is the `bare_section` convention (`strict` declines it).
- Resolver: a citation's spellings are bounded (at most 48 tried, from at most 64 rewritten forms).
  Rewrites that stack ("see X to Y (B"M 2 3") gave hundreds to thousands of spellings, each a
  request to Sefaria, and minutes of work; now well under a second. No citation in the project's
  data reaches either bound (at most 40 spellings), so no answer there changes.
- Demo: the answer cache is named after the resolver's code (`demo.<fingerprint>.sqlite3`), like
  the API's; a deploy with changed rules no longer shows answers cached by older code.
- Demo and API: an error that is not Sefaria's (a bug, a full disk) leaves its traceback in the
  server's error log; the demo says "something went wrong" instead of blaming Sefaria.
- API: a POST body that is JSON but not an object is `400 bad_json` (was `500`); a negative
  `Content-Length` is `413`.
- Resolver: the casing fix no longer splits a locator (`Chovot HaLevavot 4:2`, not `4: 2`): one
  request fewer for about half of all citations; Sefaria read both alike, so no answer changes
  (benchmark and web sample identical). Sefaria's title list is parsed once per process, not up
  to four times. Dead code removed.
- Resolver: a Sefaria outage that begins within a minute of a good "is Sefaria up?" check is an
  outage, not "not a reference" (only "down" is remembered now). A cache file holding valid JSON
  that is not an object is set aside as `.corrupt`, like broken JSON, instead of crashing.
- `--cache-clear` with an invalid pattern: a one-line error (exit 2), nothing removed.
- Demo and API: with no salt set, a random one is made once and kept in the data folder (it was
  derived from the folder's path). The demo archive's entries name no owner.
- Demo: `/cite` is sent to `/cite/` (the redirect never ran, so the page's images could fail).

## 0.2.0 (2026-12-01)

On the 7,250 web citations not in Sefaria's own form: correct 2,688 -> 2,776, unlinked 2,516 ->
2,370, wrong 94 (unchanged), none left without an answer (was 18). On a held-out set never developed
on, wrong links stay near 1% (docs/EVALUATION.md).

- Resolver: more spellings matched through fixed lists only - Tanakh book names (Yirmiya =
  Yirmiyahu), Mishneh Torah sections ("Hilchos Nazirus"), tractate names (Yuma, Kiddusin, Mesia),
  section names (yora daiya, Orah Hayyim, O'h, SH"A, Shu"A, EH"E); "X OC n" may add "on Shulchan
  Arukh"; multi-part works cited as plain numbers ("Moreh Nevuchim 3:53:2" -> Guide, Part 3).
- Resolver: new refusals - an alias that stands for one part of a work (Tosefta Kelim Kamma), a
  midrash cited "to <verse>" (Jastrow's form), "X OC n" when Sefaria also has X's responsa,
  look-alikes by a leading or final vowel (Orach/Rokeach, Tosfot/Tosefta); a quoted acronym is one
  word (S"A is no longer Song of Songs).
- A Sefaria HTTP 500 on one input while Sefaria otherwise answers means "not a reference"
  (Sefaria-Project #4186), not an outage.
- `--offline`: answers from the cache only, never asking Sefaria; an uncached citation prints `?`
  (exit status 1) and is not saved as a miss (`resolve(..., online=False)` raises `NotCached`).
- `--cache-info`, `--cache-clear [PATTERN]`.

- REST API v1 (`citenorm/api.py`, `citenorm-api`): `/v1/resolve` (GET, batch POST), `/v1/explain`,
  `/v1/health`, `/v1/openapi.json`; limits, API keys, CORS, per-code-version cache. See `docs/API.md`.
- `python3 -m citenorm` runs the CLI without installing.

- `--explain` (CLI) and `citenorm.resolve.explain()`: the spellings tried, every Sefaria
  suggestion accepted or rejected with the reason, and the convention a reading relies on.
- An unreachable Sefaria raises `ResolverUnavailable` and is never cached (it used to be cached
  as "unlinked"); the CLI prints `?` and exits 1.
- Files are UTF-8 on any locale and written atomically; a broken title list is refetched.
- Answer caches are named by a fingerprint of the resolver code (the checks' and the API's; the
  command line's default cache is not, and the demo's only since the next release).

## 0.1.0 (2026-11-25)

First public release as a package. MIT license (code); CC BY-SA 4.0 (web-mined data).
Default `conventions="common"`, matching Sefaria's own readings.

- `citenorm` package and command-line tool (Python 3.10+, standard library only).
- Propose-then-verify resolution against Sefaria's `/api/name`, with checks that reject any
  answer that drops, adds or reorders words, adds a number or part, relies on a Talmud side or
  Shulchan Arukh section Sefaria filled in, or confuses look-alike transliterations.
- A pass over Sefaria's full title list when its autocomplete ranking misses the right title.
- `conventions="common"|"strict"` for the three ambiguous patterns (bare Shulchan Arukh
  sections, tractate + chapter:mishnah, 2-3 letter aliases).
- Polite API use: identifying User-Agent, pacing, caching; data cached in `~/.cache/citenorm/`.
- Evaluation: correctness-based scoring; a 1,588-pair sample of writer-labeled web citations;
  100 offline regression tests in CI.
- Datasets: web-mined citation pairs (CC BY-SA 4.0); "most wanted" list of works Sefaria lacks.

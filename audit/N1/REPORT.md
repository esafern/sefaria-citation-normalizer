# Audit N1 of the audit round of 2026-12-20: norm (citenorm)

Read-only audit of `esafern/sefaria-citation-normalizer` at **origin/main 5334c97**
(`5334c97a961ab2a81b78970de1130e2faae4f5d3`, "STATE-norm-builder: #59's cause"), from a `git archive`
snapshot in /tmp. The brief named 7e3917f "or later": no commit 7e3917f exists in this repository's
history (full clone, `git cat-file -t 7e3917f` fails), so the head of origin/main was audited.
The 12-15 audit's code, f62d511, was snapshotted beside it, and every probe below was run on both:
each fix is called FIXED only where a probe fails on f62d511 and passes on 5334c97.

No code was changed. Nothing was posted anywhere. Probe scripts are in `audit/N1/` next to this file.

## Map

- `citenorm/` (package, ~2,900 lines): `rules.candidates()` makes spellings; `resolve.py` asks
  Sefaria's `/api/name` which is a reference, then refuses answers that add or drop meaning;
  `api.py` is the REST API (built, not deployed); `cli.py`, `hebrew.py`.
- `demo/` (live at girsa.net/cite/): `app.py` now imports the API's cache, limiter and
  `display_ref`; `check_demo.py` checks a running demo; `build.py` makes the archive.
- Top level: `benchmark.py` (139 citations), `release_check.py` (the gate for `known-good`),
  `test_absent_trap.py` (works Sefaria lacks must stay unlinked), six offline suites.
- `pipeline/` (39 scripts): one-person mining and scoring scripts; they write the committed
  `data/` files and caches under `pipeline/`.
- Who writes `data/`: `web_pairs.py` (`web_pairs.json` by `verify`, plain write; the scored sample
  and its stamp by `eval`, atomic), `build_final.py` (`sefaria_most_wanted.json`,
  `SEFARIA-MOST-WANTED.md`), **also** `classify_mostwanted.py` and `refine_mostwanted.py` (the same
  `sefaria_most_wanted.json`, older format; see new finding S1), `build_absent_trap.py`
  (`absent_works_trap.json`, UTF-8, plain), `eng_gap.py` (`english_gap.json`),
  `wikidata_deathdates.py` (`wikidata_deathdate_findings.json`), `link_readiness.py`
  (`link-readiness-demo.md`). Only the scored sample and its stamp are written atomically; the rest
  are plain `open(..., "w")` writes of tracked files (git can restore them, so this is minor).

## Offline suites (run here, on the snapshot)

| Suite | Result |
|---|---|
| test_rules_offline.py | **crashes**: needs Sefaria's title list from the network (new finding S3). With a stand-in title list (10,000 filler titles, `make_stub_titles.py`): **236/236** |
| test_cache_offline.py | 22/22 |
| test_api_offline.py | PASS |
| demo/test_demo_offline.py | PASS |
| test_hp_review_offline.py | PASS |
| test_shared_dialect.py | skipped (no twin configured) |

## The 12-15 audit's 17 findings and 7 smaller items

Probes: `p01_request_count.py` (finding 1), `p02_servers.py` (2, 3, 5, 7, 10, 17, HEAD, salt),
`p03_pipeline_and_gate.py` (4, 8, 11, 12, 13, --cache-clear, _sefaria_up, cache file),
`p04_static.sh` (6, 9, 14, 15, 16), `p05_build_headers.sh` (tar headers).
Old = f62d511, new = 5334c97. p02: old 0/12 pass, new 11/12. p03: old 0/9, new 9/9.

| # | Finding | Status | Evidence |
|---|---|---|---|
| 1 | Candidate blow-up | FIXED | p01, stand-in Sefaria that never matches: the 30-character `see Koheles to Shemos (B"M 2 3` gave 496 candidates and 992 requests on old, 48 and 96 on new; the 31- and 54-character ones did not finish in 60 s on old, 48 candidates and 96 requests in under 0.1 s on new. The cap (48) and the memo are in `rules.candidates()`; test_rules_offline's BOUNDS case covers it. See Nice N3 for the per-citation request count. |
| 2 | Demo cache survives upgrades | FIXED | p02: old `demo.sqlite3`, new `demo.6ebdeb4b61.sqlite3` |
| 3 | Crashes hidden | FIXED | p02, resolver made to raise TypeError: old demo said "Sefaria didn't answer", 0 bytes logged; new says "something went wrong", traceback on stderr. API: old 0 bytes to wsgi.errors, new 510 |
| 4 | Outage recorded as "not on Sefaria" | FIXED where named | p03, network stubbed down: old `web_pairs._name` returned None, new raises `SefariaUnavailable`; old `presence.check` cached the error, new does not. `auto_resolve.py` (now also the `hp` set), `build_final.py`, `miyodeya_triage.py`, `eng_gap.py` read: they stop and cache nothing. The class remains in three scripts the 12-15 audit did not name (new findings S1, S2, N6). |
| 5 | API body checks | FIXED | p02: `[]`, `"x"`, `null` were 500, now 400; `Content-Length: -1` was 200 with a 400 KB body read, now 413 |
| 6 | Email address in a tracked file | FIXED (file) | p04: no email-like string in any .py/.md/.json outside `data/` and `docs/notes/`. The address stays in git history, on the owner's word (STATE). |
| 7 | `/cite` redirect never ran | FIXED (offline) | p02: `PATH_INFO=""`, `SCRIPT_NAME=/cite` was 200, now 301 to `/cite/`. The live host's handling was not checked (no network). |
| 8 | Early stop loses answers | FIXED | p03: benchmark with an outage at citation 101 saved 0 answers on old, 100 on new. `holdout.py eval` read: saves every 50 and in `finally`. |
| 9 | Stamp before scores; non-atomic caches | PARTLY | Stamp: FIXED (`web_pairs.evaluate` writes scores line 615, stamp line 616, both atomic). Caches: the single-file caches now use `jsonio.dump_atomic`, but the per-item caches of five miners (`halachipedia_mine`, `mine_wide`, `mine_sheets_freq`, `mine_wikisource`, `trawl_big`: 10 writes) are still plain `json.dump(x, open(key, "w"))` and read back with a bare `json.load`; a stop mid-write leaves a file that fails on every later run (read only; in `mine_wide` the error is logged and the page skipped each time). `web_pairs.py verify` still writes `data/web_pairs.json` plainly and without `encoding=`. |
| 10 | Demo and API copies | FIXED | p02: `app._take is api._take`, same `display_ref`; demo imports `_Cache`, `_tables`, `salt` from `citenorm.api` |
| 11 | Release gate | FIXED | p03: empty scored sample with a matching stamp, suites stubbed to pass: old printed PASS, new NOT READY. Status check covers 16 paths; `merge-base --is-ancestor known-good HEAD` added; `web_sample_check()` has offline cases in test_cache_offline. |
| 12 | `4: 2` candidate | FIXED (offline) | p03: old gave `Chovot HaLevavot 4: 2`, new `Chovot HaLevavot 4:2`. How Sefaria reads either was not checked (no network). |
| 13 | Title list parsed 4 times | FIXED | p03: old 4 parses for 4 calls, new 1 |
| 14 | Dead code | FIXED | p04: no `if True:`, `or True`, `PROVENANCE`, `pass` branch; `_translit` returns one value; `if online:` gone; `rules.py` comment corrected. `cli.py`'s `__main__` block kept for a reason that holds: `python3 -m citenorm.cli --version` works (ran it). |
| 15 | Near-copies among miners | PARTLY | `hp_resolve.py` merged into `auto_resolve.py hp`; `mine_v2.py` deleted. Kept, with reasons in the commits: `web_pairs.gematria` (it rejects final letters and Arabic digits, `hebrew.number` takes them: the reason holds) and the find-refs submit-and-poll helper, still in 8 scripts (p04). Deleting `mine_v2.py` orphaned `verify_cluster.py` (Nice N2). |
| 16 | Stale docs | FIXED | README no longer gives a count; RELEASING lists the five suites and says which caches are per code version; DEPLOY lists the archive's whole `citenorm/`. New stale lines elsewhere: Nice N5. |
| 17 | Answer tables only grow | FIXED | p02: a row of an older code version is deleted when the API opens its database (old kept it). Demo: one file per version; DEPLOY section 3 says to delete older `demo.*.sqlite3` after a deploy (a manual step). |
| s1 | Builder's account name in tar headers | FIXED | p05: new archive's headers are `('', '', 0, 0)`, and build.py refuses any header that names an owner |
| s2 | HEAD gets a body | NOT | p02: a HEAD to the demo's `/api/health` returns 32 bytes on old and new. STATE says it was left. |
| s3 | `--cache-clear` bad pattern traceback | FIXED | p03: old raised PatternError, new exits 2 with a message |
| s4 | `_sefaria_up` remembers "up" | FIXED | p03: up then down: old answered True twice, new True then False |
| s5 | Missing quota compared with a number | FIXED (read) | `quota is None or quota < 30` in `mine_miyodeya_api` |
| s6 | Salt derived from the data path | FIXED | p02: demo salt is not sha256(DATA); a random one is kept in `DATA/salt` (0600, made with `os.link`) |
| s7 | Cache file holding a JSON list | FIXED | p03: old AttributeError on first use, new starts clean and keeps the file as `.corrupt` |

**Counts: 17 findings: 15 FIXED, 2 PARTLY (9, 15), 0 NOT. 7 smaller items: 6 FIXED, 1 NOT (HEAD body).**
STATE-norm-builder's "Audit 2026-12-15" matches what the probes show, except that one of its
sentences still says the smaller items are not done (N5).

## New findings

### Must fix

None.

### Should fix

**S1. Two old most-wanted scripts overwrite the published list, and record an outage as an answer**
(`pipeline/classify_mostwanted.py:24-60`, `pipeline/refine_mostwanted.py:21-58`)
- **What this is:** Earlier stages of the most-wanted list, from before `build_final.py`. Both still
  write `data/sefaria_most_wanted.json`, the published file that `build_final.py` writes and that
  `build_absent_trap.py` and `wikidata_deathdates.py` read.
- **Problem:** They write the old format (`hebrew_source_works_absent`), not today's
  (`absent_ranked`). `classify_mostwanted.presence()` turns any failure into `"err"`, caches it in
  `work_presence_cache.json`, and counts it as present; `refine_mostwanted.resolves()` turns a failure
  into `False` and caches it. p06, on a copy, Sefaria unreachable: `refine_mostwanted.py` stops with
  KeyError on the current file; `classify_mostwanted.py` replaced the published list (71 absent works)
  with one that lists **0 absent works**, and cached 157 `"err"` answers so a later run with the
  network repeats the result. `build_absent_trap.py` would then fail on the missing `absent_ranked`.
  (confirmed by a run)
- **Fix:** Delete both scripts; `build_final.py` does their job (HANDOFF names `classify_mostwanted.py`
  as a step: change that line). If either is still wanted, give it its own output file and use
  `presence.check`'s outage handling. -136 lines.
- **If we skip it:** One run of a script whose name looks right empties or rewrites the published
  most-wanted list and the trap's source, and the cached errors keep it wrong on the next run.

**S2. `presence.check` reads Sefaria's per-input server error as an outage, on every run**
(`pipeline/presence.py:43-70`)
- **What this is:** The check, used by `test_absent_trap.py` (part of the release gate),
  `build_final.py` and `miyodeya_triage.py`, of whether Sefaria has a work.
- **Problem:** Since finding 4's fix, `present: None` is never cached and every caller stops with
  "rerun later". But any failure becomes `None`, including the HTTP 500 that Sefaria gives for some
  inputs while it is up (its issue #4186, which `citenorm.resolve._name_json` and
  `web_pairs._name` both read as "not a reference"). p08: Sefaria up by citenorm's own check, the work's
  name answering 500: three runs, `present=None` each time, nothing cached. A trap work whose name
  hits #4186 makes `test_absent_trap.py` exit 2 and the release gate fail on every run, and makes
  `build_final.py` exit before writing. (confirmed by a run with a stand-in; whether any current trap
  work hits #4186 was not checked: no network. The first release-check run of 2026-12-17 failed on
  one unanswered trap check, which this would explain, but that is not shown.)
- **Live (addendum):** no current trap work hits it; moved to Nice.
- **Fix:** Do what `web_pairs._name` does: on `HTTPError` 500 with `citenorm.resolve._sefaria_up()`
  true, answer `{"present": False, "match": None}`; keep `None` for real outages. One offline case.
- **If we skip it:** One title that crashes Sefaria's name lookup blocks the gate for `known-good`
  until someone works out why.

**S3. The "offline" rules suite needs the network**
(`test_rules_offline.py:367`, via `citenorm/resolve.py:1035` `_has_responsa` -> `_load_titles`)
- **What this is:** The suite CI runs first, described as "no network"; the CI workflow says
  "Offline only: no requests to Sefaria from CI".
- **Problem:** Its GUESSED cases reach `_has_responsa()`, which loads Sefaria's title list and
  downloads it (`/api/index/titles`, about 3 MB) when `~/.cache/citenorm/titles.json` is missing. Here,
  with no route to Sefaria, the suite stops with a traceback before reporting any case; with a
  stand-in title list it passes 236/236. On GitHub's runners the cache is empty, so each push downloads
  the list once per Python version (three). (confirmed by a run here; the CI side read only)
- **Fix:** Give the suite its own small title fixture: write a stand-in `titles.json` into a temporary
  `CITENORM_CACHE` before importing `citenorm.resolve` (the GUESSED cases need only the responsa names
  they test), as `test_cache_offline.py` already does with its `FAKE` list.
- **If we skip it:** The suite fails wherever Sefaria is slow or unreachable, and CI makes requests
  to Sefaria that the project says it doesn't.

### Nice to have

**N1. Two pipeline helpers send no User-Agent** (`pipeline/presence.py:48`, `pipeline/web_pairs.py:358`)
- **What this is:** The Sefaria requests of the absent trap's presence check and of `web_pairs verify`.
- **Problem:** Both pass a bare URL to `urlopen`, so Sefaria sees `Python-urllib/3.x`, not the
  project's `citenorm/0.3.0 (+https://github.com/...)`. p09 shows the header each sends.
  `web_pairs.py` defines a `UA` it does not use there. 13 other `urlopen` calls in `pipeline/` (mostly
  find-refs polling) do the same (read only).
- **Fix:** Build a `urllib.request.Request` with `citenorm.resolve.USER_AGENT` in both helpers.
- **If we skip it:** Sefaria cannot tell the project's checks from anonymous scraping if it ever
  needs to contact or throttle them.

**N2. `verify_cluster.py` cannot run any more** (`pipeline/verify_cluster.py:8`)
- **What this is:** A verification step for the v2 mining run.
- **Problem:** Its only input, `pipeline/v2_candidates.json`, was written by `mine_v2.py`
  (deleted under finding 15) and was never committed. Nothing references the script. It also sends
  6 parallel requests with a 0.05 s pause, far above the 0.25 s pacing used elsewhere. (read only)
- **Fix:** Delete it. -87 lines.
- **If we skip it:** A reader may run it, or copy its pacing.

**N3. No overall cap on requests per citation** (`citenorm/resolve.py:1392-1416`)
- **What this is:** After the 48 candidates, three fallback passes ask Sefaria again per candidate.
- **Problem:** The cap bounds candidates, not requests. p01b, stand-in title list holding a few
  spellings of the probe's works: `Koheles 2 3` gave 9 candidates and 36 requests (4 per candidate);
  the 48-candidate probes stayed at 96. A citation whose candidates all reach the vocabulary pass
  could ask several hundred times (Category 2: estimated from the loops, not shown).
- **Fix:** A request budget for one citation in `_resolve_common` (for example 150), counted in
  `_get_json`, that ends the search as "unlinked" with an explain step.
- **If we skip it:** Under the demo's own limits, a few crafted citations can still hold a worker for
  a minute or more.

**N4. A skipped trap work still passes the gate quietly** (`test_absent_trap.py:31-37`, `release_check.py:27`)
- **What this is:** A work that `presence.check` now finds is skipped, with all its citations.
- **Problem:** The match is loose (STATE: `Rokeach` now matches `Rokeach on Song of Songs`, likely a
  different work), and the skip exits 0. `release_check.py` prints only the suite's last line, so the
  gate's output does not show that a work's citations were not checked. (read only)
- **Fix:** Put the count of skipped works in the summary line, and fail on a skip not listed as
  reviewed in `data/absent_works_trap.json`.
- **If we skip it:** The trap shrinks without anyone deciding it should.

**N5. Notes and docs out of step** (`docs/notes/STATE-norm-builder.md:96-97`, `demo/app.py:11-14`, `README.md:168`)
- STATE's "Audit 2026-12-15" says "The audit's 7 smaller items (end of the report) are not done" and,
  ten lines on, that all but the HEAD body were done in d06f3da. The second is what the probes show.
- `demo/app.py`'s docstring says the cache and limits live in "one SQLite file"; there is now one per
  resolver version, plus `salt`.
- README calls `test_rules_offline.py` "offline, fast" (S3).
- **Fix:** Delete STATE's first sentence and correct the two lines.

**N6. Outages read as answers in two more places** (`pipeline/wikidata_deathdates.py:262`, `pipeline/hp_labels.py:357`)
- `wikidata_deathdates.py` files a Wikidata lookup error under `no_wikidata_match` in the published
  `data/wikidata_deathdate_findings.json`. `hp_labels.py import` reports each label as "isn't a
  Sefaria reference" when Sefaria is down (it imports nothing, so no data is harmed). (read only)
- **Fix:** Stop the run on `{"error": ...}` in the first; in the second say "Sefaria didn't answer".

**N7. `check_demo.py` edges** (`demo/check_demo.py:34-38`, `:66-69`)
- A 429 from the demo raises an HTTPError traceback instead of a FAIL line; the health answer's
  `version` is printed but not compared with the release being checked. (read only)
- **Fix:** Catch `HTTPError` in `get()`; take an optional expected version argument.

### Checked and sound

- `test_cache_offline.py`'s locale cases really run with UTF-8 mode off (`-X utf8=0`): p07 broke a copy
  the way the 2026-11-25 host bug did, and the suite failed on it ("the cache file is UTF-8 and written
  atomically"). Plain `LC_ALL=C` alone would have turned UTF-8 mode on; the suite does not rely on it.
- The demo takes the visitor's address from `REMOTE_ADDR` only; `salt()` is race-safe across forked
  workers (`os.link`).
- `auto_resolve.py`'s outage path writes nothing and caches nothing for unanswered citations.

## Verdict

The 12-15 fixes hold: every fix the builder called done fails its probe on f62d511 and passes on
5334c97, and none was found broken. Before the next most-wanted rebuild, delete or fence the two old
most-wanted scripts (S1); before the gate is next relied on, make `presence.check` tell Sefaria's
per-input 500 from an outage (S2). S3 is a small fixture.

Lean: -223 lines possible (`classify_mostwanted.py`, `refine_mostwanted.py`, `verify_cluster.py`),
-0 dependencies.

## Not checked

- **No network:** this container's proxy refuses www.sefaria.org and girsa.net (HTTP 403 from the
  proxy, one try each; no other host was tried). So `release_check.py`, `benchmark.py --strict`,
  `test_absent_trap.py` and `demo/check_demo.py` against girsa.net/cite/ were read, not run, and
  live behavior is unverified: how Sefaria reads `4:2` vs `4: 2`, how the host treats `/cite`,
  which trap work (if any) hits Sefaria's #4186 500, real request timings.
- `test_shared_dialect.py` skipped (no twin configured).
- Pipeline scripts the 12-15 audit only searched (27 now): read in full `classify_mostwanted`,
  `refine_mostwanted`, `build_absent_trap`, `verify_cluster`, `eng_gap`; in part `hp_labels`,
  `wikidata_deathdates`, `rule_value`, `sefaria_pairs`, `linker_eval`, `mine_wide`,
  `build_mostwanted`, `merge_frequency`, `build_miyodeya_dataset`; the rest (`hp_live`, `hp_triage`,
  `hp_check`, `cc_pairs`, `link_readiness`, `linker_confidence`, `mine_miyodeya`,
  `mine_miyodeya_refs`, `find_refs_crash_checks`, `halachipedia_mine`, `mine_sheets_freq`,
  `mine_wikisource`, `trawl_big`) only by searching every script for error handling, file writes,
  inputs that no longer exist, and User-Agent. `docs/upstream/evidence/*.py` (137 lines) searched
  only: they send no User-Agent and write their caches plainly.
- The data files' contents were not checked, only how code writes and reads them.
- The role guard refused no command (the Mishmeret pins were checked out as briefed).

## Addendum, 2026-12-20 06:45-06:56 UTC: the network checks

Network access was opened for www.sefaria.org, girsa.net and app.girsa.net, and the four checks
were run from a detached worktree at 5334c97 with a fresh cache folder. Every Python process ran
under `audit/N1/harness/sitecustomize.py`, which spaces requests to Sefaria at least 1 s apart
across processes, stops at 500 in all (the brief's limit), and adds the project's User-Agent where a
caller sets none (finding N1). The cap reached 500 before the benchmark and the trap could finish,
so both are partial; requests by endpoint: 253 `/api/name` (of the first 320), the rest `/api/shape`,
`/api/v2` and the title list.

| Check | Result |
|---|---|
| `demo/check_demo.py https://girsa.net/cite/` | **PASS**: health 0.3.0, page 200, both badges, 7/7 citations as expected (all from the demo's cache, 0.2-0.3 s each) |
| `https://girsa.net/cite` (no slash) | 301 to `https://girsa.net/cite/`: finding 7 holds on the live host |
| `benchmark.py --strict` | **Partial, 66 of 139** (317 requests, 06:46-06:51): 45 correct, 1 finer, 20 unresolved, **0 WRONG**. Stopped by the cap at `Pirkei Avot 4:5:7`; the 66 answers were kept in the cache (finding 8 holds live). About 4.8 requests per citation, so a full run needs roughly 670. |
| `presence.check` on all 71 trap works (`p10_live_presence.py`, 71 requests) | 70 still absent, **0 answer present=None**, 1 skipped: `Rokeach` matches `Rokeach on Song of Songs` |
| `test_absent_trap.py` | **Partial**: 19 citations checked, **0 linked**; then the cap was reached and it exited 2 ("unreachable for 70 checks") |
| `release_check.py` (cap already reached, so no request to Sefaria went out) | Offline suites all ok, `test_rules_offline.py` **236/236** with Sefaria's real title list; benchmark and trap FAIL (no requests left); **web sample ok**: scored at HEAD's code (6ebdeb4b61), 6 WRONG, all in `docs/known_wrong.json`, 0 request errors, 0 rows unscored; no uncommitted changes; HEAD contains `known-good` (667ca48). Verdict NOT READY, from the two capped checks only. |

What this changes:
- **S2 becomes Nice.** No trap work hits Sefaria's per-input 500 today (0 of 71 returned
  present=None), so the gate is not blocked now. The handling is still wrong for the next such
  title; the fix stays as written.
- **N4 is confirmed live.** `Rokeach` is skipped with its 6 citations, and the trap still exits 0 for
  it. Whether `Rokeach on Song of Songs` is the same work needs a person.
- **S3**: the suite passes 236/236 once the real title list is present; the finding (it downloads that
  list) stands.
- **New Nice N8. `release_check.py` shows no reason when the benchmark fails** (`release_check.py:25-28`,
  `benchmark.py:102`). `run()` keeps the last line of stdout, but the benchmark's
  `sys.exit("Sefaria unreachable at ...")` writes to stderr, so the gate printed
  `FAIL benchmark.py --strict` and an empty reason (seen in this run). Fix: fall back to the last line of
  stderr when stdout's is empty, or print stderr's last line too.

**Counts after the addendum:** the 12-15 items are unchanged (17 findings: 15 FIXED, 2 PARTLY, 0 NOT;
7 smaller: 6 FIXED, 1 NOT). New findings: Must 0, **Should 2** (S1, S3), **Nice 9** (N1-N8 and the
former S2).

Still not checked: a full `benchmark.py --strict` (139) and a full `test_absent_trap.py` (468
citations of 71 works); together they need well over the 500-request limit. Both caches are per code
version, so a later run with a larger limit asks only what is left.

## Second addendum, 2026-12-20 06:57-07:15 UTC: the limit raised by 1,000

Same harness and worktree, from the kept caches, with 1,000 more requests to Sefaria (1,500 in all),
still at least 1 s apart.

| Check | Result |
|---|---|
| `benchmark.py --strict` | **Finished: 139/139, exit 0.** Resolved 102/139 (73%): correct 100, coarser 1, finer 1, **WRONG 0**; unresolved 37. 361 requests (06:57-07:03). |
| `release_check.py` | **NOT READY**, from the absent trap alone: offline suites ok (rules 236/236, cache 22/22, demo, hp_review, API); benchmark ok (from its cache, no requests); web sample ok (6 WRONG, all reviewed, 0 errors, 0 unscored); `test_absent_trap.py` FAIL because the limit was reached partway ("Sefaria unreachable for 55 checks"). |
| `test_absent_trap.py` (inside release_check) | **Partial: 140 of 468 citations answered, 0 linked**; 20 of 71 works fully checked. It used the remaining 639 requests (07:03-07:15). |

The trap costs about 5 requests per citation plus 71 presence checks a run, so the 328 citations
left need roughly 1,700 more requests (about half an hour at one a second). Its cache is per code
version, so a rerun with that many asks only for what is left. Nothing else changed: the counts stand
at 17 findings 15 FIXED / 2 PARTLY / 0 NOT, 7 smaller items 6 FIXED / 1 NOT, new findings Must 0,
Should 2, Nice 9.

**Verdict on the network checks:** every completed check passed (live demo 7/7; benchmark 0 WRONG
on all 139; web sample at HEAD's code with no new WRONG), and no trap citation checked so far links.
`release_check.py` cannot say PASS until the trap finishes.

## Third addendum, 2026-12-20 07:16-07:42 UTC: the absent trap finished

Same harness and worktree, from the kept caches, with up to 2,000 more requests to Sefaria (still at
least 1 s apart); 1,565 were used (3,065 in all across the three runs).

`release_check.py` at 5334c97 (code 6ebdeb4b61): **PASS, exit 0.**

```
ok   test_rules_offline.py            236/236 passed
ok   test_cache_offline.py            22/22 passed
ok   demo/test_demo_offline.py        demo offline checks: PASS
ok   test_hp_review_offline.py        PASS
ok   test_api_offline.py              PASS
ok   benchmark.py --strict            resolved 102/139 (73%): correct 100, coarser 1, finer 1, WRONG 0; unresolved 37
ok   test_absent_trap.py                now on Sefaria? 'Rokeach' matches 'Rokeach on Song of Songs': skipped; review, then rebuild (pipel
ok   web sample (mangled)            6 WRONG, 0 not in docs/known_wrong.json, 0 request errors, 0 rows unscored

PASS: 5334c97a (code 6ebdeb4b61)
```

- **Absent trap:** 462 of 468 citations checked, **0 linked**. The 6 not checked are `Rokeach`'s,
  skipped because `presence.check` matches it to `Rokeach on Song of Songs`. This is Nice N4 seen in
  the gate itself: the gate's line for the trap shows only that skip note, not the
  "0 linked" summary, and the check passes with a work left out.
- No uncommitted changes; HEAD contains `known-good` (667ca48), so the tag could move forward to
  5334c97 by the project's own rule. Moving it is the operator's step; this audit did not.

**Final verdict on the network checks:** all four pass: live demo 7/7, benchmark 0 WRONG on all 139,
absent trap 0 linked on 462 of 468 (6 skipped as above), and `release_check.py` PASS. Counts are
unchanged: the 12-15 audit's 17 findings 15 FIXED / 2 PARTLY / 0 NOT, its 7 smaller items 6 FIXED /
1 NOT; new findings Must 0, Should 2, Nice 9.

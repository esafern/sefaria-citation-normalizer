# State: norm-builder

_Updated 2026-11-27. Branch `norm-builder` at main's 165f8dc plus this note; nothing of
norm-builder's merged yet._

## Where things stand

- Released: v0.1.0 (MIT, default conventions `common`, `strict` available). Dataset published
  on Hugging Face, tagged `dataset-v1`.
- Since 0.1.0, unreleased on main: `--explain` / `explain()`, `ResolverUnavailable` (outages
  never cached), `python3 -m citenorm`, REST API v1 (`citenorm/api.py`, `docs/API.md`, built,
  not deployed), Mishmeret's role guard.
- Offline tests pass here: rules 108/108, cache 8/8, API PASS, demo PASS.
- Accuracy (README, 1,588-pair web sample, 616 mangled): 257 correct, 157 coarser, 7 wrong
  (none a resolver error), 177 unlinked. Benchmark: 97 correct, 3 coarser/finer, 0 wrong.
- The full-run scores (`pipeline/web_pairs_raw/web_pairs_full_scored.json`, 19,227 pairs) were
  made with 2026-11-24-evening code. `pipeline/web_pairs_raw/` and the caches are gitignored and
  live only in the main clone, not in this worktree.
- With the owner or other roles (not norm-builder's): demo deploy (girsa-demo-operator), Powered
  by Sefaria form, replies to the 2026-11-25 emails, where to deploy the API, posting the #1016
  comment / PR, Sefaria and Aruch HaShulchan outreach.

## Next work, in order

From HANDOFF "Next steps" and ROADMAP "Planned".

1. **Re-measure on current code. RUNNING** since 2026-11-27 (PID 39529, ~25 pairs/min, ~13 h),
   fingerprint b938f50b68, in this worktree: `pipeline/web_pairs_raw/web_pairs_full.json` (copied
   from the main clone), log `pipeline/web_pairs_raw/full_eval_b938f50b68.log`. Don't edit
   `citenorm/rules.py`, `resolve.py` or `shared_dialect.py` until it ends. An outage only skips
   pairs (never cached): rerun the same command to fill them in. The previous attempt
   (2026-11-25 evening) lost 16,116 of 19,227 pairs to an outage. Rerun `web_pairs.py eval` over the full 19,227 pairs (own
   cache, own output) so later changes have a current baseline. Tier 1.5 (HANDOFF 1a) landed
   2026-11-24; this is its "re-measure the residue". Needs the raw pairs from the main clone.
2. **Absent-works mislink trap** (HANDOFF 1b). **Built, not yet run:**
   `pipeline/build_absent_trap.py` -> `data/absent_works_trap.json` (468 Halachipedia citations
   of the 71 absent works, each citing only that work; offline, deterministic), and
   `test_absent_trap.py` (networked: re-checks each work is still absent, then any link fails).
   **Run it after item 1 ends** (one Sefaria job at a time); then add it to `release_check.py`.
   Yad Malachi and Amot Shel Halacha have only the bare name (Halachipedia cites Yad Malachi
   as `Yad Malachi (Klalei HaTur 12)`, which the locator-only filter leaves out).
3. **Multi-part works** (ROADMAP, resolver): `Moreh Nevuchim 3:53:2` -> Guide, Part 3.
4. **Halachipedia triage** (HANDOFF 1, loose end 13): re-resolve `pipeline/hp_unresolved.json`
   with today's resolver first; then head extraction (merge spelling twins with
   `pipeline/presence.py`), `pipeline/build_hp_triage.py`, and the review server and page in the
   yad-malachi style.
5. **Bare tractate names that need a spelling correction** (`Kesubos`, `Mesechtas Berochos`,
   `Mesechtas Menochos`): measure what current code does; any change is a mislink-risk decision
   for the owner, not a guess.
6. **Hebrew-script citations** (ROADMAP), using the collected Hebrew Wikipedia pairs.
7. **Demo: show the reason for unlinked citations** (ROADMAP). Prepare only; a visible change
   needs the reviewer's go through girsa-demo-operator.

Found on the way (resolver, after item 1 ends):

- `_words_match` ignores a leading vowel: it takes Orach = Rokeach and Ohel = Hall (both
  reduce to the same consonants and vowel classes). No mislink seen from it yet; the guard's
  other checks usually reject the title. Measure before changing (whole eval set).

Lower priority (owner, 2026-11-27):

8. **Offline mode** (ROADMAP, command line): `--offline` answers from the cache only, no network.
9. **Cache commands** (ROADMAP): `citenorm cache info` and `citenorm cache clear [pattern]`.

On hold (owner, 2026-11-27):

- **Batch CSV/TSV** (ROADMAP): resolve one column, write back `url`, `ref`, `status`.
- **Running text** (ROADMAP) and the API's `/v1/link-text` that depends on it.

## Not norm-builder's now

- Tier 2 (HANDOFF 1c): waits on the owner's decision whether "never mislinked" stays inviolable.
- Blog-repo port and its 43-citation coverage regression (HANDOFF 1d, ROADMAP): on hold, and
  `~/work/rav-shvat-blog` is foreign to this role.
- API deployment, demo deployment, tags, pushes: norm-operator / girsa-demo-operator / owner.
- Most-wanted list (HANDOFF 2): done; the Wikidata death-date check is worth rerunning
  periodically, no date set.
- Contributions to Sefaria (HANDOFF 3): held for the owner's call.

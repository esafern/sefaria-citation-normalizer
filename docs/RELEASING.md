# Releasing, deploying and tagging

## Protected tags

A GitHub ruleset ("Protected release and deploy tags") lets only the repository admin create,
move or delete these tags. Admins bypass it, and so does anything run with the admin's
credentials, so it stops collaborators and accidents, not the owner's own tools; this document
is what keeps those disciplined.

| Tag | Marks | Moves? | Who tags |
|---|---|---|---|
| `v<major>.<minor>.<patch>` (pattern `v[0-9]*`) | A package release: `citenorm/__init__.py`'s `__version__`, a `CHANGELOG.md` entry, a GitHub release. `v[0-9]*` rather than `v*`, so a tag like `vendor-x` isn't caught. | Never | The operator, after the full check passes |
| `dataset-v<n>` | The commit whose `pipeline/export_dataset.py` produced a published Hugging Face dataset. The tag message records the Hugging Face repository and its revision hash. | Never | The operator, after the upload |
| `api-v<n>` | A version of the REST API (planned). A consumer pins it; never move what a customer depends on. | Never | The operator, when an API version ships |
| `prod-YYYY-MM-DD[.n]` | The commit deployed as the REST API's production service, one per deploy (`.2` for a second deploy that day): the history and the way back. | Never | The operator, when a deploy is confirmed |
| `demo-YYYY-MM-DD[.n]` | The commit whose demo archive (`dist/citenorm-demo-<commit>.tar.gz`) is live at girsa.net/cite/. girsa-demo-operator deploys it but can't push here, so this repository's operator tags it when girsa-demo-operator confirms the deploy. (Girsa's own `demo-good` tag marks its side.) | Never | The operator |

A ruleset is changed by the owner, on GitHub's settings page.

## `known-good`

A branch, not a tag (since 2026-12): the last commit whose full check passed, the commit to roll
back to. Only `python3 release_check.py --move` moves it, run by the operator: forward only, here
and on origin, never forced. Never commit on it, check it out to work on, or delete it. The code
fingerprint of the check that moved it is in the command's output and in this clone's reflog
(`git reflog show refs/heads/known-good`). If the branch is missing in a clone, the check fails
rather than create it: `git fetch origin refs/heads/known-good:refs/heads/known-good`.

It was a tag of the same name before; while a clone still holds that tag, git reads the bare name
`known-good` as the tag, so write `refs/heads/known-good`. The ruleset above covers tags only;
the branch has its own, "known-good: no deletion, no force push", which nobody bypasses, admins
included: to get past it, the owner would have to change the ruleset.

## The full check

`python3 release_check.py` (exit 0 means `known-good` may move to HEAD):

1. Offline suites: `test_rules_offline.py` (rule and guard cases), `test_cache_offline.py`
   (non-UTF-8 locale, stub files, outages), `demo/test_demo_offline.py` (limits, headers),
   `test_hp_review_offline.py` (Halachipedia triage), `test_api_offline.py` (the REST API).
   CI runs these on every push.
2. `benchmark.py --strict`: 0 WRONG on the 139-citation benchmark.
3. The web sample (`data/web_pairs.json`) scored **at HEAD's code**
   (`python3 pipeline/web_pairs.py eval`; the output records the code fingerprint): a scored row
   with an outcome for every pair of the sample, no WRONG (mangled or clean) outside the reviewed
   list in `docs/known_wrong.json`, and no request errors.
4. Nothing it covers is uncommitted (`release_check.CHECKED_PATHS`: the resolver, the demo, the
   benchmark, the samples and their scores, the reviewed list, the suites), and HEAD contains
   `known-good`'s commit, so the branch only moves forward.

The checks' answer caches are named after a fingerprint of the resolver code
(`citenorm.code_fingerprint()`), so a code change always starts a fresh cache: no check ever
reads answers computed by older code. So are the demo's (`demo.<fingerprint>.sqlite3`) and the
API's (rows keyed by it), and the command line's default cache
(`~/.cache/citenorm/resolve.<fingerprint>.json`; `--cache-info` lists older ones to delete). A
cache named with `--cache` keeps answers across upgrades; `--cache-info` says to clear it after one.

The full run scores the whole verified set (`pipeline/web_pairs_raw/web_pairs_full.json`, 19,227
pairs): `python3 pipeline/web_pairs.py eval --out pipeline/web_pairs_raw/web_pairs_full.json`.
On a cold cache it takes about a day; Sefaria's answers are memoized across runs, so a rerun asks
only what is new. It is run before a release, not for every `known-good`. (The `full_run.sh` named
here before is not in the repository: its folder is not tracked.)

## The canary: has Sefaria changed?

The caches above freeze Sefaria's behavior: answers are kept per code version, and the title list
(`~/.cache/citenorm/titles.json`) for good. So the full check at an unchanged commit says nothing
about Sefaria's changes (new titles, a release, `/api/name` moving onto its linker), which can
change citenorm's answers with no citenorm release. `python3 canary.py` asks the benchmark and the
absent-works trap afresh, with a new title list and answer cache in its own folder
(`pipeline/canary/<UTC time>/`, gitignored; `CITENORM_API_MEMO` is set aside for the run), and lists every answer, trap presence match and
title count that differs from the previous completed run. Exit 0: nothing failed and no answer
changed (a change to the title list alone is listed, not counted: Sefaria adds titles most weeks);
1: a benchmark WRONG or a trap link; 2: Sefaria didn't answer some checks (`--resume DIR`);
3: a trap work Sefaria may now have; 4: answers changed (read the list). Run it weekly, on
Sefaria's release tags, and before a demo deploy; tens of minutes at the trap's pacing.
`--compare A B` compares two runs offline.

## A release

1. Full check passes; also run the full set, and review any new WRONG (add to
   `docs/known_wrong.json` only if it's a convention or writer-side noise; otherwise fix it).
2. Bump `__version__`, add the `CHANGELOG.md` entry, commit.
3. `git tag -a v<version> -m "..."` and push the tag (once the push key is on, the owner touches
   it). Check that GitHub has it: `git ls-remote --tags origin v<version>` prints one line. Then
   the owner makes the GitHub release. Put the version's `CHANGELOG.md` entry on the clipboard
   (`pbcopy`) and give the owner this link:
   `https://github.com/esafern/sefaria-citation-normalizer/releases/new?tag=v<version>&title=citenorm%20<version>`.
   They paste the entry, see that the form takes the tag as an existing one, and press Publish
   release. If the form offers to create the tag, they stop: the tag did not reach GitHub. Check:
   `gh release view v<version>`. Never `gh release create`: a login that can make a release can
   also move a branch. (Not yet tried: the first release made this way is the link's trial.)
4. `python3 release_check.py --move` to move `known-good` to the release.

## A demo deploy (girsa.net/cite/)

1. Full check passes on the commit.
2. `python3 demo/build.py` gives `dist/citenorm-demo-<commit>.tar.gz`; update its "Changes since the
   last deployed archive" note in `demo/DEPLOY.md` first.
3. Hand the archive to girsa-demo-operator (a REQUEST in its pane, via the reviewer); it checks it
   on a copy, then live, under its own rules.
4. When it confirms the deploy, tag the commit `demo-YYYY-MM-DD`.

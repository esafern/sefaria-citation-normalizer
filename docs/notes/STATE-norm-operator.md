# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged through a43c716 (#51, release 0.3.0), 5334c97 (#60, #61: check_demo.py's retry),
  ee6d5d0 (#65: Rokeach out of the absent trap; 70 works, 462 citations).
- Then d3dddc9 (#68; the word 2026-12-21): the fixes for Girsa's audit N1 of 2026-12-20
  (report on origin branch audit/round-2026-12-20-N1, 66db5c2, not merged). Resolver change: a
  request budget, 150 per citation (cf15ab9), code 43a09ee71e.
- Then 8245416 (#71, 2026-12-21): release 0.4.0; 2d19ff4 (#75): 81465dd, the demo archive's commit.
- Then 67e5edd (#81, 2026-12-22): known-good is a branch (`release_check.py --move`); 36a84df
  (#85), docs only.
- Then f63e613 (#90): canary.py, linker_eval.py --run and diff, linker_calibrate.py.
- Then 258e9e5 (#92; the reviewer's word 2026-12-23): docs only; suites PASS. Then 24e0b50, the
  pin move (below).
- Then, each on the word of 2026-12-24, suites PASS: b0ba61f (#94) and 5a7b95c (#97), docs;
  ffb77bb (#100), a slow pattern in candidates(), code 0ebc33734d; ecb0fb7 (#102), audit findings
  2-12, code 0a07d7a112; 5386636 (#105, #106), HEAD without a body (demo, API) and the linker
  measurement, code unchanged.
- Then ca6bb65 (#108; the word 2026-12-25): the opt-in linker fallback (0.99, off by default),
  code b944fa2646; suites PASS, a wheel built from it carries linker_model.json. Whether later commits went: `git ls-remote origin main`; else they
  ride with the next push.
- The weekly canary: `com.norm.canary` loaded 2026-12-22 (the brief); its first run, Sunday
  2026-12-27 09:00, has no earlier run in the main clone to compare with.

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), v0.3.0 (a43c716; GitHub release "citenorm 0.3.0"),
v0.4.0 (8245416, 2026-12-21; GitHub release "citenorm 0.4.0", notes the CHANGELOG entry),
demo-2026-12-19 (636f114), demo-2026-12-21 (81465dd), demo-2026-12-24 (67e0757), dataset-v1 (9b9bde6), dataset-v2 (a513266); all pushed. No
`beta-rc*`, `stage` or `prod` tag: each waits on the reviewer's word and what it marks (a tag
that must move can't be pushed since the pin move: make it a branch).

The branch known-good: 1ffcb7c here and on origin (2026-12-22, `release_check.py --move`: PASS,
code 43a09ee71e, benchmark 0 WRONG, trap 462 citations of 70 works 0 linked, web sample 6 WRONG
all reviewed); created at b6841a0. The old tag is gone, here, on origin and from guard.refs. GitHub
ruleset 30230859 on the branch: no deletion, no force push, no bypass (#83).

## Mishmeret pin

At b9f9389 (24e0b50, 2026-12-23, the reviewer's word), from 943c99a: the env and `$(...)` push
fixes, the pre-push hook, both hooks `#!/bin/sh -p`, two Board and start-script fixes; nickname
Norm; the shim that lets reads pass with no pin (the shipped file); `.claude/briefs/` ignored.
Done: `ref_hook.py --install` (it wrote pre-push too), `link_skills.py`, `role_guard.py --tools`.
On a scratch clone: the notice's four hidden pushes refused for norm-builder; the push hook
passes a forward known-good, refuses a backward one, a delete and a moved tag.
norm-builder closed and started again after the move (2026-12-23 23:20:51).

- Newly refused, every role: a file written by a heredoc through cat or tee (use the write tool);
  `git push --no-verify`; a refused command after `(cd X && ...);`; a command not judged in 12 s.
- A known gap: write `cd X && git ...`, never `cd X; git ...`. Tracked files: the edit tool.
- The notice: `~/work/mishmeret/.night/operator-keep/norm-env-fix-landed.txt`. Newer pins exist
  (2f4759b, 2026-12-23); none sent to us. `start_reads` (shared briefs) not taken.
- The reviewer's USB push key, when set up: each push waits for a touch, so tell them just before.
  The saved GitHub login becomes read-only then, so every `gh` write is the owner's, on GitHub's
  page (Mishmeret's 88dcd251, push-key-steps, step 7). A release: I push the tag, check it with
  `git ls-remote --tags`, put the CHANGELOG entry on the clipboard and give the owner the link
  `.../releases/new?tag=v<version>&title=citenorm%20<version>` (untried); never `gh release create`.
  RELEASING.md's step 3 says so since 5a7b95c.

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page started: the data-call fix (#123) not confirmed.

The roles' sessions: the config's sessions part (282da8a; tmux session `norm`, launchd prefix
`com.norm`), `agents.sh` and `agents-morning.sh` (d36058c), `.night/` ignored. The watch
`com.norm.agents-watch` runs every minute (`.night/next.log`) and rings both ways.

The finish hook (Stop) works for both roles (this one 2026-12-23 07:55:03). No restart within
10 min of a start. Since 24e0b50, board_hook.py (UserPromptSubmit, SessionStart) lets a prompt or
ring in the 120 s stop the close: not yet seen live. A pi started by hand has no guard and no
hook: use `bash agents.sh norm-builder` (the reviewer).

## Open, the reviewer's

The reviewer, 2026-12-16: `guard.foreign` kept until Mishmeret reads a local config;
`guard.handover` stays out.

- The demo: 67e0757 (0.4.0, cache demo.0ebc33734d) live at girsa.net/cite/ since 2026-12-24.
  Rollback: 81465ddd. The page's "not checked" message and the pacing wait for the reviewer's go.
- The REST API at api.girsa.net: asked 2026-12-16; no DNS record yet; no deploy steps yet
  (API.md "Deploying (open)"). Who deploys, the owner's. Tags `api-v1`, `prod-YYYY-MM-DD`.
- Dataset v3: the owner's Hugging Face upload (DATASET.md); then, on the word, `dataset-v3` on
  9e31f6b, its message naming the revision hash.
- Closing Girsa's #490 on its Board (settled by 60bfaf5; Girsa's operator told 2026-12-21).

## Resume

Waiting: the canary's first run. Origin's two `claude/*` branches hold nothing that main lacks: deleting them is the reviewer's.
Next start: `bash agents.sh`. Read the brief and the inbox; act on each open message.

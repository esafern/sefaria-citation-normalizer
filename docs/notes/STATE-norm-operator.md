# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged through a43c716 (#51, release 0.3.0), 5334c97 (#60, #61: check_demo.py's retry),
  ee6d5d0 (#65: Rokeach out of the absent trap; 70 works, 462 citations).
- Then d3dddc9 (#68; the word 2026-12-21): the fixes for Girsa's audit N1 of 2026-12-20
  (report on origin branch audit/round-2026-12-20-N1, 66db5c2, not merged), on the reviewer's
  "fix them all". Resolver change: a request budget, 150 per citation (cf15ab9), code
  43a09ee71e. Suites at d3dddc9: rules 236/236, cache 29/29, api PASS, demo PASS.
- Then 8245416 (#71; the reviewer's "0.4", 2026-12-21): release 0.4.0, version commit 089f362;
  norm-builder's full set at 43a09ee71e: every answer equal to 0.3.0's. Suites at 8245416:
  rules 236/236, cache 29/29, api PASS, demo PASS.
- Then 2d19ff4 (#75; the reviewer's "new demo 0.4"): 81465dd, the demo archive's commit
  (DEPLOY's 0.4.0 note; the reasons view names the budget's stop). release_check.py at
  2d19ff4: PASS (code 43a09ee71e).
- Then 67e5edd (#81; the reviewer's "yes, all five", 2026-12-22): known-good is a branch,
  `release_check.py --move` (d807f0e); 1ffcb7c, guard.refs and the brief. Suites at 67e5edd:
  rules 236/236, cache 30/30, api, demo and hp_review PASS.
- Then 36a84df (#85; the reviewer's word 2026-12-22): docs only; the four suites pass there.
- Pushed 2026-12-22, on the reviewer's word: main through this file's commit after 36a84df.
  Later ones ride with the next push (the brief).

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), v0.3.0 (a43c716; GitHub release "citenorm 0.3.0"),
v0.4.0 (8245416, 2026-12-21; GitHub release "citenorm 0.4.0", notes the CHANGELOG entry),
demo-2026-12-19 (636f114), demo-2026-12-21 (81465dd), dataset-v1 (9b9bde6), dataset-v2 (a513266); all pushed. No
`beta-rc*`, `stage` or `prod` tag: each waits on the reviewer's word and what it marks.

The branch known-good: 1ffcb7c here and on origin (2026-12-22, `release_check.py --move`: PASS,
code 43a09ee71e, benchmark 0 WRONG, trap 462 citations of 70 works 0 linked, web sample 6 WRONG
all reviewed); created at b6841a0. The old tag is gone, here, on origin and from guard.refs. GitHub
ruleset 30230859 on the branch: no deletion, no force push, no bypass (#83).

## Mishmeret pin

At 943c99a (57b3009, 2026-12-15), the Norm fix (M65). Shim: 943c99a's project_shim.py (adds
`--sh`). Tracked files are edited with the edit tool (an in-place sed is refused). Done for the
move: `role_guard.py --tools`, `ref_hook.py --install`, `link_skills.py`. `guard.handover` not
added, on the reviewer's word.

Mishmeret's operator (via the reviewer): stay on 943c99a and move once, when its guard-hole
fixes land (it sends that commit). Until then, for every role here: no refused command after
check.py's `--`, no script behind env, nohup, timeout or an assignment (#35); never an
assignment, a newline, then `tmux kill-server` (a known hole: it kills the live server, every
project's sessions; Mishmeret's #103 fixes it; #55). At the next move past 05ffece:
`"nickname": "Norm"` in the move's own commit, never before; newly refused then: a script
behind nohup, env, X=1 or check.py's `--` read as if bare, a Board number 1-20 ahead of the
Board's last (cite `#N`).

The guard fails closed since 9a727ca (Mishmeret's 1d97e9e; checked on scratch copies).

Newest pins: 19c38a7 (P: a pre-push hook refusing any push that moves a remote tag) and
9261002 (2026-12-22: both hook texts `#!/bin/sh -p`; ours, `#!/bin/sh`, lets an exported
function skip the hook's rules until the move and `ref_hook.py --install`). Its operator: wait
for its `env 'A%=1'` guard fix, then one move brings both; it sends that commit. known-good
is a branch since 2026-12-22 (Tags), so that no longer holds the move. At the move, check that
a forward push of known-good passes and a backward one is refused.

Sent to it, now in Mishmeret: no `initialPrompt` in the agent template (#1203; Norm's 5816a8a);
the state-file push loop (#1530, dbb4eb9).

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page started: the data-call fix (#123) not confirmed.

The roles' sessions: the config's sessions part (282da8a; tmux session `norm`, launchd prefix
`com.norm`), `agents.sh` and `agents-morning.sh` (d36058c), `.night/` ignored. The watch
`com.norm.agents-watch` runs every minute (`.night/next.log`) and rings both ways; the rest is
in the brief.

The finish hook (Stop), added by hand 2026-12-22: norm-builder's close ran at 17:47; its restart
(refused within 10 min of a start) and this role's are untried. For 120 s after the sentence a ring
doesn't stop it; fixed in 9cefc3f, past our pin (then board_hook.py entries by hand). A pi started
by hand has no guard and no hook: only `bash agents.sh norm-builder`, the reviewer's to run.

## Open, the reviewer's

The reviewer, 2026-12-16: `guard.foreign` kept until Mishmeret reads a local config;
`guard.handover` stays out.

- The demo: 0.4.0 (81465dd, archive citenorm-demo-81465ddd.tar.gz) live at girsa.net/cite/
  since 2026-12-21 (the reviewer's word); 20:37 UTC: health 0.4.0, check_demo.py --version
  0.4.0 live 7/7; tagged demo-2026-12-21. Rollback: the 636f114b archive, kept a week.
- The REST API at api.girsa.net: asked 2026-12-16; no DNS record yet; no deploy steps yet
  (API.md "Deploying (open)"). Who deploys, the owner's. Tags `api-v1`, `prod-YYYY-MM-DD`.
- Girsa's operator told (pasted 2026-12-21): audit N1 fixed at d3dddc9; its #490 settled by
  60bfaf5. Closing #490 on Girsa's Board, the reviewer's.

## Resume

Session 2026-12-22: #81, #85 merged and pushed; known-good, a branch, at 1ffcb7c. Waiting: one
real finish of each role (the finish hook); Mishmeret's pin commit. Next start:
`bash agents.sh`; since 5816a8a each role's agent file sends its brief's read as the first
message. Read the brief and the inbox; act on each open message.

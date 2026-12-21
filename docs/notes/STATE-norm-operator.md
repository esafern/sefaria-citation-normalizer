# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged norm-builder's branch through a43c716 (#51; the word 2026-12-17), release 0.3.0.
  `release_check.py` at a43c716: PASS (code 6ebdeb4b61).
- Then 5334c97 (#60, #61; the word 2026-12-19): check_demo.py retries once only when Sefaria
  didn't answer (app.py's NO_ANSWER, tied by a test); DEPLOY.md with the confirmed cause.
- Then ee6d5d0 (#65; the word 2026-12-20): 60bfaf5 leaves Rokeach out of the absent-works
  trap (70 works, 462 citations).
- Then d3dddc9 (#68; the word 2026-12-21): the fixes for Girsa's audit N1 of 2026-12-20
  (report on origin branch audit/round-2026-12-20-N1, 66db5c2, not merged), on the reviewer's
  "fix them all". Resolver change: a request budget, 150 per citation (cf15ab9), code
  43a09ee71e. Suites at d3dddc9: rules 236/236, cache 29/29, api PASS, demo PASS.
- Pushed 2026-12-21, on the reviewer's word, through d3dddc9 (git ls-remote). After it, mine
  only: this file's commits; they ride with the next push, never asked alone (the brief).

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), v0.3.0 (a43c716; GitHub release "citenorm 0.3.0"),
known-good (d3dddc9, 2026-12-21, on the reviewer's word, by `release_check.py --tag`: PASS,
code 43a09ee71e, benchmark 0 WRONG, trap 462 citations of 70 works 0 linked, web sample 6
WRONG all reviewed; GitHub logged a ruleset bypass),
demo-2026-12-19 (636f114), dataset-v1 (9b9bde6), dataset-v2 (a513266); all pushed. No
`beta-rc*`, `stage` or `prod` tag: each waits on the reviewer's word and what it marks.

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
Board's last (cite `#N`). 2026-12-18: its main 499cb0d, newest pin 15a2e06.

Sent to it via the reviewer: setup_project.py's agent template writes no `initialPrompt`
(Mishmeret's #1203; Norm's own fix 5816a8a: without it every agents.sh start sat idle until the
owner typed). The state-file push loop (its #1530): Mishmeret took the rule in dbb4eb9
(briefs/operator.md 13-14, linked into every project operator's start reads), so Norm gets
it at its next pin move; not taken, Norm's wording "pushed through X and this file's commit".

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page started: the data-call fix (#123) not confirmed. Inbox empty at the finish.

The roles' sessions: the config's sessions part (282da8a; tmux session `norm`, launchd prefix
`com.norm`), `agents.sh` and `agents-morning.sh` (d36058c), `.night/` ignored. The watch
`com.norm.agents-watch` runs every minute (`.night/next.log`) and rings both ways. Start: `bash
agents.sh`; stop: `tmux kill-session -t norm`. It starts every role in the main clone, by
Mishmeret's design; a worktree role names its worktree in every command. The watch rings only a
pane agents.sh tagged (@role), and knows norm-builder runs only by its presence file in the
main tree's `.night/pi-sessions/`, so a hand-started norm-builder risks a second one (its brief,
8a61ac5). The watch starts only on-call roles; Norm's have none. No finish commands in the
config: a role finishes by committing its state and its closing line.

The record is a private git repository of its own (the reviewer, 2026-12-14): `~/work/norm-board`,
no remote, never pushed; `commit_record.py` run hourly by launchd `com.norm.board-record`. It
holds the 96 `refusal` lines a guard replay appended 2026-12-14 (`"session": "replay"`), left
in place on the reviewer's word.

## Open, the reviewer's

The reviewer, 2026-12-16: `guard.foreign` kept until Mishmeret reads a local config;
`guard.handover` stays out.

- The demo: 0.3.0 (636f114) live at girsa.net/cite/ since 2026-12-19 15:58 UTC; rollback on
  the host (2ccd85ea) kept a week. The next archive carries 5334c97's check_demo.py.
- The REST API at api.girsa.net: asked 2026-12-16; no DNS record yet; no deploy steps yet
  (API.md "Deploying (open)"). Who deploys, the owner's. Tags `api-v1`, `prod-YYYY-MM-DD`.
- Release 0.4.0 (the reviewer, 2026-12-21: "0.4"). norm-builder's, on the reviewer's word
  in its pane (told the steps, #69): the full set at 43a09ee71e, its review, the version
  commit (`__version__` is outside the code fingerprint), a merge request. Then mine: merge,
  `release_check.py`, tag v0.4.0, push it, `gh release create`, `release_check.py --tag`.
- A note to paste to Girsa's operator, given 2026-12-21: audit N1 fixed at d3dddc9; its #490
  settled by 60bfaf5; 7e3917f was unpushed when it audited. Whether pasted, the reviewer's.

## Resume

Session 2026-12-20/21: #65 and #68 merged and pushed (d3dddc9); known-good at d3dddc9;
norm-builder told (#66, #69). Next start:
`bash agents.sh`; since 5816a8a each role's agent file sends its brief's read as the first
message. Read the brief and the inbox; act on each open message. Nothing needed from the
scratch folder: each message is on the Board.

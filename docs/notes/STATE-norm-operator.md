# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged norm-builder's branch through a43c716 (#51, replacing #49; the reviewer's word
  2026-12-17, `--ff-only` from 6a77221): release 0.3.0 (`__version__`, CHANGELOG, da55f19).
  Suites at a43c716: rules 236/236, cache 22/22, api PASS, demo PASS. `release_check.py` at
  a43c716: PASS (code 6ebdeb4b61; benchmark WRONG 0; web sample 6 WRONG, all known, 0 errors).
- Then through d3e06bb (#53; the word 2026-12-18, `--ff-only` from 9efad8b): the demo's
  DEPLOY.md note (636f114, the archive's commit). Suites at d3e06bb: rules 236/236, cache
  22/22, api PASS, demo PASS.
- Pushed 2026-12-18, on the reviewer's word, through d3e06bb (git ls-remote). This file's
  later commits go with the next push.

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), v0.3.0 (a43c716, 2026-12-17, pushed; GitHub release
"citenorm 0.3.0", notes from CHANGELOG), known-good (a43c716, by `release_check.py --tag`; GitHub logged a ruleset bypass), dataset-v1 (9b9bde6),
dataset-v2 (a513266). No `beta-rc*`, `stage` or `prod` tag: the reviewer, 2026-12-09, "nothing
yet"; each still waits on their word and what it marks.

## Mishmeret pin

At 943c99a (57b3009, 2026-12-15), the Norm fix (M65), from b330abc (ec78035). Shim: 943c99a's
project_shim.py (adds `--sh`). Newly
refused (role_guard.py): a role's push or role variable behind a shell wrapper, an abbreviated
or quoted `--role`, board.py send under another role's name, a verdict outside board.py's
words. Not measured on Norm's commands. At b330abc: an interpreter's in-place edit of a tracked
file is refused; tracked files are edited with the edit tool.

Done for the move: `role_guard.py --tools`, `ref_hook.py --install`, `link_skills.py`.

`guard.handover` (setup's default, the Downloads folder) not added, on the reviewer's word.

Mishmeret's operator, 2026-12-16 (via the reviewer): its origin main b817cd9 (checked); stay
on 943c99a and move once, when its two guard-hole fixes land (it sends that commit). Until then,
for every role here: no refused command after check.py's `--`, no script behind env, nohup,
timeout or an assignment. Relayed to norm-builder (#35).

Mishmeret's operator, 2026-12-17 (via the reviewer), for the next move past 05ffece:
`"nickname": "Norm"` in the config in the move's own commit, never before. Newly refused then:
a script behind nohup, env, X=1 or check.py's `--` is read as if bare; a Board number 1-20
ahead of the Board's last message (cite `#N`, never "Board #N"). setup's `initialPrompt`: its
builder's #1203, no turn set; nothing needed from Norm.

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page started: the data-call fix (#123) not confirmed.

Agent files had no `initialPrompt` until 5816a8a: agents.sh types no opening prompt, counting on
it, and setup_project.py's template writes none, so every agents.sh start sat idle until the
owner typed. The pin's pi_start.py line now ends with the first message (checked). Mishmeret's
template still lacks it (above).

The roles' sessions (2026-12-15): the config's sessions part landed at 282da8a (tmux session
`norm`, launchd prefix `com.norm`, both roles `tmux`; `guard.sensitive_paths`: Claude Code's
config file alone), checked by the reviewer's own config.py `--shell` before it landed. d36058c:
`agents.sh`, `agents-morning.sh` (setup `--sessions --write`), `.night/` ignored. The watch
`com.norm.agents-watch` installed (every minute; `.night/next.log`). Start: `bash agents.sh`;
stop: `tmux kill-session -t norm`. The ring works both ways (`.night/next.log`). It starts every role in the main clone,
by Mishmeret's design; a worktree role names its worktree in every command. The watch rings only a pane
agents.sh tagged (@role), and knows norm-builder runs only by its presence file in the main
tree's `.night/pi-sessions/`, so a hand-started norm-builder risks a second one. That rule and
agents.sh's start line are in norm-builder's brief (8a61ac5, #28). The watch starts only on-call roles, and Norm's have no `on_call`.

The record is a private git repository of its own (the reviewer, 2026-12-14): `git init` in
`~/work/norm-board`, no remote, never pushed; `commit_record.py` (from Mishmeret's, under
board.py's lock) run hourly by `~/Library/LaunchAgents/com.norm.board-record.plist` (label
`com.norm.board-record`, loaded with `launchctl bootstrap`).

It holds the 96 `refusal` lines a guard replay appended 2026-12-14 (`"session": "replay"`,
11:24-11:25), left in place on the reviewer's word. A replay sets MISHMERET_BOARD_DIR to a
scratch folder and stubs `board.refusal_event`.

## Open, the reviewer's

The reviewer, 2026-12-16: `guard.foreign` kept until Mishmeret reads a local config;
`guard.handover` stays out. 0.3.0: "release go"; the demo from the release, reason view
(DEPLOY.md 7) and home-page link (6) on. Plan sent to norm-builder (#46).

- 0.3.0 released (above). `release_check.py --tag` runs `git push -f origin known-good`
  inside it, where the guard can't see it; run here on the reviewer's word ("you can run
  release"). Open: 'Rokeach' now matches 'Rokeach on Song of Songs' (the absent trap skips it;
  likely a different work), for review.
- The demo: archive `citenorm-demo-636f114b.tar.gz` (norm-builder's dist/, #53); its REQUEST
  given to the reviewer to paste into girsa-demo-operator's pane, 2026-12-18. When the deploy
  is confirmed: `demo-YYYY-MM-DD` on 636f114, on the word.
- The REST API at api.girsa.net: asked 2026-12-16; no DNS record yet; no deploy steps yet
  (API.md "Deploying (open)"). Who deploys, the owner's. Tags `api-v1`, `prod-YYYY-MM-DD`.

## Resume

Read the brief and the inbox; act on each open message. The stop on new Python jobs: lifted by
the owner in this pane, 2026-12-14. Both roles restarted by `bash agents.sh` 2026-12-17 08:44,
after the Mac's restart. Nothing needed from the scratch folder: the
audit is docs/notes/AUDIT-2026-12-15.md, each message is on the Board.

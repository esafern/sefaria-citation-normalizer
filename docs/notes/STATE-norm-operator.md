# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged norm-builder's branch through bc90f22 (Board #44; the reviewer's word 2026-12-16,
  `--ff-only` from 20a2f17): the audit's smaller items (resolver fingerprint 6ebdeb4b61, equal
  to the web-sample stamp; a random demo/API salt kept in the data folder). Suites at bc90f22:
  rules 236/236, cache 22/22, api PASS, demo PASS. No demo archive from 8f5b641 (its cache test
  fails in the archive; 319d66d fixes it). Before it: 6503181 (#42), 8f5b641 (#38), b8f5d22
  (#36), 8a61ac5 (#28). Not a release; no tag.
- Pushed 2026-12-17, on the reviewer's word, through e4be08c (guard.refs) and this note (git
  ls-remote); again 2026-12-17, on their word, through 51330db (initialPrompt, 5816a8a; git
  ls-remote). This file's later commits go with the next push.

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), known-good (aa7f552), dataset-v1 (9b9bde6),
dataset-v2 (a513266). No `beta-rc*`, `stage` or `prod` tag: the reviewer, 2026-12-09, "nothing
yet"; each still waits on their word and what it marks.

## Mishmeret pin

At 943c99a (57b3009, 2026-12-15), the Norm fix (M65), from b330abc (ec78035). Shim: 943c99a's
project_shim.py (adds `--sh`). Newly
refused (role_guard.py): a role's push or role variable behind a shell wrapper, an abbreviated
or quoted `--role`, board.py send under another role's name, a verdict outside board.py's
words. Not measured on Norm's commands. At b330abc: an interpreter's in-place edit of a tracked
file is refused; tracked files are edited with the edit tool.

Done for the move: `role_guard.py --tools` through the new shim in a scratch worktree (every
granted tool placed), then on main; `ref_hook.py --install`; `link_skills.py` (both skills link
943c99a). norm-builder's start line at 943c99a: merged at e988884 (#23).

`guard.handover` (setup's default, the Downloads folder) not added, on the reviewer's word.

Mishmeret's operator, 2026-12-16 (via the reviewer): its origin main b817cd9 (checked); stay
on 943c99a and move once, when its two guard-hole fixes land (it sends that commit). Until then,
for every role here: no refused command after check.py's `--`, no script behind env, nohup,
timeout or an assignment. Relayed to norm-builder (#35).

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page started: the data-call fix (#123) not confirmed. Inbox empty 2026-12-17 08:44; #48
sent (norm-builder: read its brief; its brief's start line gains the first message).

Agent files had no `initialPrompt` until 5816a8a: agents.sh types no opening prompt, counting on
it, and setup_project.py's template writes none, so every agents.sh start sat idle until the
owner typed. The pin's pi_start.py line now ends with the first message (checked). Mishmeret's
template still lacks it (its main f8c2925): a note for its operator, via the reviewer.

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

The reviewer, 2026-12-16, on the audit (#34, done on main by bc90f22): finding 6's address
stays in history (e2367eb); `guard.foreign` kept until Mishmeret reads a local config (its
answer 17:03); `guard.refs` gained RELEASING.md's six tags (e4be08c, checked with the pinned
guard); `guard.handover` stays out ("fine"). 0.3.0: "release go"; the demo from the release,
reason view (DEPLOY.md 7) and home-page link (6) on. Plan sent to norm-builder (#46).

- 0.3.0: norm-builder's full check (network; the full set, a day), version, merge request;
  then this role merges, tags `v0.3.0`, `gh release create`, `release_check.py --tag` (it
  pushes known-good with `-f`: see whether the guard allows it first), each on the word.
- The demo: norm-builder builds the archive and drafts girsa-demo-operator's REQUEST; the
  reviewer pastes it; this role tags `demo-YYYY-MM-DD` when the deploy is confirmed.
- The REST API at api.girsa.net: asked 2026-12-16; no DNS record yet; no deploy steps yet
  (API.md "Deploying (open)"). Who deploys, the owner's. Tags `api-v1`, `prod-YYYY-MM-DD`.

## Resume

Read the brief and the inbox; act on each open message. The stop on new Python jobs: lifted by
the owner in this pane, 2026-12-14. Both roles restarted by `bash agents.sh` 2026-12-17 08:44,
after the Mac's restart. Nothing needed from the scratch folder: the
audit is docs/notes/AUDIT-2026-12-15.md, each message is on the Board.

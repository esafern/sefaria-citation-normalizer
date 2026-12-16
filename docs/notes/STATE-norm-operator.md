# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged norm-builder's branch through 8a61ac5 (Board #28, replacing #26; the reviewer's word
  2026-12-15, `--ff-only` from fbfba87): docs only - it is started by agents.sh in the main
  clone and names its worktree in every command; its brief holds pi_start.py's line as it prints
  from the main clone (checked, $HOME as ~); ~ paths, no home folder. Offline suites passed at
  8a61ac5: rules 232/232, cache 15/15, api PASS, demo PASS.
- Before it: through e988884 (#23), f7323a5 (#16), and 5d69fcf (#11), ade93bd's Hebrew Shulchan
  Arukh section fix (CHANGELOG Unreleased). Not a release; no tag.
- Pushed 2026-12-16, on the reviewer's word, through 4722a01 (this file's commits after
  8a61ac5; checked by git ls-remote). This file's later commits go with the next push.

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), known-good (aa7f552), dataset-v1 (9b9bde6),
dataset-v2 (a513266). No `beta-rc*`, `stage` or `prod` tag: the reviewer, 2026-12-09, "nothing
yet"; each still waits on their word and what it marks.

## Mishmeret pin

At 943c99a (57b3009, 2026-12-15), the Norm fix (M65), from b330abc (ec78035). On Mishmeret's
remote: its main 559a21a holds it (checked, git ls-remote). `.claude/mishmeret_shim.py` is 943c99a's project_shim.py (adds `--sh`). Newly
refused (role_guard.py): a role's push or role variable behind a shell wrapper, an abbreviated
or quoted `--role`, board.py send under another role's name, a verdict outside board.py's
words. Not measured on Norm's commands. At b330abc: an interpreter's in-place edit of a tracked
file is refused; tracked files are edited with the edit tool.

Done for the move: `role_guard.py --tools` through the new shim in a scratch worktree (every
granted tool placed), then on main; `ref_hook.py --install`; `link_skills.py` (both skills link
943c99a). norm-builder's start line at 943c99a: merged at e988884 (#23).

`guard.handover` (setup's default, the Downloads folder) not added: the reviewer's.

Mishmeret's operator, 2026-12-16 (via the reviewer): its origin main b817cd9 (checked); stay
on 943c99a and move once, when its two guard-hole fixes land (it sends that commit). Until then,
for every role here: no refused command after check.py's `--`, no script behind env, nohup,
timeout or an assignment. Relayed to norm-builder (#35).

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page started: the data-call fix (#123) not confirmed. Merge requests #1, #3, #7, #9, #11,
#16, #23 and #28 done, each answered (#28 by #29); #19, #21 and #26 done as replaced.
norm-builder's #31 (restart under agents.sh done, suites pass at b47e1ac) and #32 done.

The roles' sessions (2026-12-15): the config's sessions part landed at 282da8a (tmux session
`norm`, launchd prefix `com.norm`, both roles `tmux`; `guard.sensitive_paths`: Claude Code's
config file alone), checked by the reviewer's own config.py `--shell` before it landed. d36058c:
`agents.sh`, `agents-morning.sh` (setup `--sessions --write`), `.night/` ignored. The watch
`com.norm.agents-watch` installed (every minute; `.night/next.log`). Start: `bash agents.sh`;
stop: `tmux kill-session -t norm`. Running since 2026-12-15 22:49, both roles; the ring
checked both ways (`.night/next.log`): #30 to norm-builder 22:52:14, #32 here 22:53:15,
answered by #33. It starts every role in the main clone
(norm-builder's finding, checked); Mishmeret's operator, 2026-12-15: by design, for every
project; a worktree role names its worktree in every command. The watch rings only a pane
agents.sh tagged (@role), and knows norm-builder runs only by its presence file in the main
tree's `.night/pi-sessions/`, so a hand-started norm-builder risks a second one. That rule and
agents.sh's start line are in norm-builder's brief (8a61ac5, #28). The watch has run (exit
0, nothing due); it starts only on-call roles, and Norm's have no `on_call`.

The record is a private git repository of its own (the reviewer, 2026-12-14): `git init` in
`~/work/norm-board`, no remote, never pushed; `commit_record.py` (from Mishmeret's, under
board.py's lock) run hourly by `~/Library/LaunchAgents/com.norm.board-record.plist` (label
`com.norm.board-record`, loaded with `launchctl bootstrap`). Its first run: exit 0, an empty
`commit_record.log`, 8d32164 with 134 lines, each whole JSON.

It holds the 96 `refusal` lines a guard replay appended 2026-12-14 (`"session": "replay"`,
11:24-11:25), left in place on the reviewer's word. A replay sets MISHMERET_BOARD_DIR to a
scratch folder and stubs `board.refusal_event`.

## Open, the reviewer's

- `guard.handover` (above).
- An audit of f62d511 (2026-12-15): its code findings went to norm-builder (#34). Two are in
  this role's config: `guard.refs` holds `beta-rc*`, `stage`, `prod` (matched as written, so
  not `prod-*`) and none of RELEASING.md's tags; `guard.foreign` names a private project's
  folder in this public file, against this brief's rule. Each a change on the reviewer's word.
  Mishmeret's two (shim docstrings; whether `foreign` can be local) relayed via the reviewer.
- A 0.3.0 release (CHANGELOG Unreleased: the structure checks, the Hebrew section fix). As at
  0.2.0 (ea25d38): norm-builder runs the full check, bumps the version and sends a merge request;
  this role merges, tags `v0.3.0`, `gh release create`, `release_check.py --tag`, each on the
  word. The owner, as norm-builder relays it (746bd98): only after the ongoing work is finished.
- The demo's unlinked-reason view (`demo/DEPLOY.md` section 7): the reviewer's go;
  girsa-demo-operator deploys. DEPLOY.md gives the last archive, 2f6a5cd6, as taken down; no
  `demo-*` tag here. This role tags `demo-YYYY-MM-DD` when a deploy is confirmed.
- Where the REST API deploys: the owner's. This role tags `prod-YYYY-MM-DD` and `api-v<n>`.

## Resume

Read the brief and the inbox; act on each open message. The stop on new Python jobs: lifted by
the owner in this pane, 2026-12-14.

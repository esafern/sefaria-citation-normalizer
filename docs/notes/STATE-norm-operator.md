# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged norm-builder's branch through f7323a5 (Board #16, the reviewer's word 2026-12-15,
  `--ff-only` from 4f000ec): docs only - its start line moved to pin b330abc (agent file and
  brief, each holding setup_project.py's printed line), what the new guard refuses, its state
  notes. Offline suites passed at f7323a5: rules 232/232, cache 15/15, api PASS, demo PASS.
- Before it: through 5d69fcf (Board #11), ade93bd's Hebrew Shulchan Arukh section fix
  (CHANGELOG Unreleased). Not a release; no tag.
- Pushed 2026-12-15, on the reviewer's word, through f7323a5 and this file's commits after it.
  This file's later commits go with the next push.

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), known-good (aa7f552), dataset-v1 (9b9bde6),
dataset-v2 (a513266). No `beta-rc*`, `stage` or `prod` tag: the reviewer, 2026-12-09, "nothing
yet"; each still waits on their word and what it marks.

## Mishmeret pin

At 943c99a (57b3009, 2026-12-15), the Norm fix (M65), from b330abc (ec78035). Pinned locally;
not on Mishmeret's remote (its origin/main e36510a), a push on the reviewer's word in Mishmeret's
operator's pane. `.claude/mishmeret_shim.py` is 943c99a's project_shim.py (adds `--sh`). Newly
refused (role_guard.py): a role's push or role variable behind a shell wrapper, an abbreviated
or quoted `--role`, board.py send under another role's name, a verdict outside board.py's
words. Not measured on Norm's commands. At b330abc: an interpreter's in-place edit of a tracked
file is refused; tracked files are edited with the edit tool.

Done for the move: `role_guard.py --tools` through the new shim in a scratch worktree (every
granted tool placed), then on main; `ref_hook.py --install`; `link_skills.py` (both skills link
943c99a). Not done: norm-builder's start line (its pi line names b330abc's paths).

`guard.handover` (setup's default, the Downloads folder) not added: the reviewer's.

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page started: the data-call fix (#123) not confirmed. No watch yet. Merge
requests #1, #3, #7, #9, #11 and #16 done, each answered (#16 by #17). norm-builder marked #13,
#14 and #15 done.

The record is a private git repository of its own (the reviewer, 2026-12-14): `git init` in
`~/work/norm-board`, no remote, never pushed; `commit_record.py` (from Mishmeret's, under
board.py's lock) run hourly by `~/Library/LaunchAgents/com.norm.board-record.plist` (label
`com.norm.board-record`, loaded with `launchctl bootstrap`). Its first run: exit 0, an empty
`commit_record.log`, 8d32164 with 134 lines, each whole JSON.

It holds the 96 `refusal` lines a guard replay appended 2026-12-14 (`"session": "replay"`,
11:24-11:25), left in place on the reviewer's word. A replay sets MISHMERET_BOARD_DIR to a
scratch folder and stubs `board.refusal_event`.

## Open, the reviewer's

- The roles in one tmux session, `norm`, by `bash agents.sh`, the watch ringing Board messages
  (Mishmeret's operator's REQUEST and answer, 2026-12-14/15). The config's sessions part
  (`tmux_session` norm, `launchd_prefix` com.norm, both roles `tmux`, colours) and
  `guard.sensitive_paths` (Claude Code's config file alone; Mishmeret's operator: the girsa
  globs are Girsa's) are committed in a scratch worktree, 45f424e, not on main; config.py
  `--shell` exits 0 there. Waits on the reviewer's own config.py check of that file. Then: ff
  main to it; setup `--sessions --write` (agents.sh, agents-morning.sh, .gitignore) and commit;
  the agent files' start lines; `bash agents-morning.sh --install-watch`; the reviewer ends both
  sessions and runs `bash agents.sh`.
- `guard.handover` (above).
- norm-builder's restart under its new start line (merged at f7323a5), on the reviewer's word.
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

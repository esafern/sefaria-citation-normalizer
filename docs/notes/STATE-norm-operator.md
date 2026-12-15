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

At b330abc (ec78035, the reviewer's word 2026-12-14), from eafb678. It brings A12: the guard
refuses an interpreter's in-place edit of a tracked file (a `python3` heredoc or `-c`), `awk -i
inplace`, and reads find -delete, dd of=, xargs, bash -c; tracked files are edited with the
edit tool. Measured before the move on the record's 2,241 tool calls: 170 more refused than at
eafb678, none newly allowed, every one such an edit (norm-builder 129).

Done for the move: setup_project.py's dry run (nothing new to write; KEPT the config and both
agent files, each differing from a fresh write only by the project's own additions);
`role_guard.py --tools` (every granted tool placed); `ref_hook.py --install`; `link_skills.py`
(both skills now link b330abc); Board #15 to norm-builder (merge main, its new start line, the
edit rule).

Not added, the reviewer's: `guard.handover` (setup's default `["~/Downloads"]`, new since
eafb678) and `guard.sensitive_paths`. Mishmeret's notice (2026-12-12) asked each project to
list, at its move, another project's credentials file and the Claude Code config file in the
home folder; on this machine only the sefer-digitization-pipeline-pin copy lists any, as
`~/.config/girsa/*` and `~/.config/girsa/.*`, without the second. Either key goes in by a
detached worktree (the brief). Once a path is listed, any command naming it is refused, a commit
message too; this file names neither path as a literal for that reason.

The agent file's start line lacks the skills link step (Mishmeret's setup_project.py:122-124;
Mishmeret's operator, 2026-12-14: agreed, fix queued, its Board #511). Start from the brief's line.

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page started: b330abc may carry the data-call fix (#123), not confirmed. No watch. Merge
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

- The roles in one tmux session, `norm`, by `bash agents.sh`, with the watch ringing Board
  messages (Mishmeret's operator's REQUEST, on the reviewer's word, 2026-12-14): not started. At
  b330abc setup_project.py writes no `agents.sh`/`agents-morning.sh`, and this project's
  `.claude/mishmeret_shim.py` (setup's) has no `--sh`, which both call; Mishmeret's own and
  Girsa's shims have it. Mishmeret's main has the fix (M65, at 943c99a: `--sh`, and
  `setup_project.py --sessions` writing both scripts); 2026-12-15 asked which pin, whether pushed,
  what the move brings. Then the pin move, setup `--sessions`, `agents-morning.sh
  --install-watch`; the reviewer ends both sessions and runs agents.sh.
- `guard.handover` and `guard.sensitive_paths` (above). Mishmeret's own config lists the Claude
  Code config file and the two girsa globs; asked whether that is the list to copy.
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

# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged norm-builder's branch through 5d69fcf (Board #11, the reviewer's word 2026-12-13,
  `--ff-only` from 45c36ba): ade93bd, a resolver fix (the Shulchan Arukh section refusal now
  counts a section named in Hebrew; CHANGELOG Unreleased), and its state notes. Offline suites
  passed at 5d69fcf: rules 232/232, cache 15/15, api PASS, demo PASS. Not a release; no tag.
  Pushed at 91f49be, on the reviewer's word; this file's later commits go with the next push.
- Before it: through 1b107d3 (Board #9), pushed at 45c36ba; through b89648b (Board #7), at 4a47288.

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), known-good (aa7f552), dataset-v1 (9b9bde6),
dataset-v2 (a513266). No `beta-rc*`, `stage` or `prod` tag: the reviewer, 2026-12-09, "nothing
yet"; each still waits on their word and what it marks.

## Mishmeret pin

At eafb678 (55d94ed). The guard's hook matcher is `*`.

PIN NOTICE (relayed 2026-12-12) for 03df5cf (`~/work/mishmeret/.pins/03df5cf72b6a23d24b5c9f6a3e18ee2667c0c7e5`).
A move to 03df5cf or later brings: optional keys `guard.sensitive_paths` and `guard.scripts`
(Mishmeret's docs/REFERENCE.md, "The project's secrets and its gated scripts"), a key landing in
the pin move's own commit; Mishmeret's ask that each project list, at its move, the two paths
another of the owner's projects closes (a credentials file of its own, and `~/.claude.json`):
listed, every read of one is refused, and any command whose text names it (the way round,
`git commit -F`), so drop it from this file at the move; and pi's reads through the guard.

Checked, read only: eafb678..03df5cf is 205 commits; the new `role_guard.py --tools` places every
granted tool; its board.py fixes the send text (#126). Not confirmed: the page's data-call fix
(#123). Not in it: the interpreter-heredoc gap (A12). Not run: setup_project.py's dry run.
2026-12-14: 03df5cf is on Mishmeret's origin/main, which is at faadd0d, 87 commits later.

Measured 2026-12-14: the record's 2,241 tool calls (Claude Code in the main clone 699; pi in the
main clone 477, in norm-builder's worktree 1,065), each through both pins' guards with this config,
against today's trees: the same decision on every call (112 refused by both, 0 differ, the same
refusal texts); the 79 pi reads pass the new guard. Sessions without a role judged by their
folder. Not measured: with a sensitive path listed.

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page: the server's data call fails at eafb678 for a project with no sessions part; don't
start it until the pin carries the fix. No watch. Merge requests #1, #3, #7, #9 and #11 done,
each answered (#4, #5, #8, #10, #12); norm-builder marked #12 done (its 2c9d868, not on main).

2026-12-14: the measurement's first run called the guard's check, which logs each refusal to the
Board record: 96 `refusal` lines, `"session": "replay"`, 11:24-11:25, were appended before it was
stopped. Left in place until the reviewer says. A replay stubs `board.refusal_event`.

## Open, the reviewer's

- For Mishmeret's operator, on the clipboard 2026-12-14: which pushed commit to pin; the send
  text (fixed at 03df5cf?); the heredoc gap (A12) and when; the replay's Board lines.
- The 96 replay lines in the Board record: leave, or remove (a rewrite of an append-only file).
- The pin move: the owner waits for Mishmeret's push (Board #11); 03df5cf is pushed. Which
  commit, after Mishmeret's operator answers; then the brief's five steps, each on the word.
- Until the pin moves: board.py's send to norm-builder says "the watch rings it"; this project has
  no watch, so the reviewer says "inbox" to norm-builder. At eafb678 the guard refuses `sed -i`
  on a tracked file but lets a `python3` heredoc rewrite it; use the Edit tool.
- A 0.3.0 release (CHANGELOG Unreleased: the structure checks, the Hebrew section fix). As at
  0.2.0 (ea25d38): norm-builder runs the full check, bumps the version and sends a merge request;
  this role merges, tags `v0.3.0`, `gh release create`, `release_check.py --tag`, each on the
  word. The owner, as norm-builder relays it (746bd98): only after the ongoing work is finished.
- The demo's unlinked-reason view (`demo/DEPLOY.md` section 7): the reviewer's go;
  girsa-demo-operator deploys. DEPLOY.md gives the last archive, 2f6a5cd6, as taken down; no
  `demo-*` tag here. This role tags `demo-YYYY-MM-DD` when a deploy is confirmed.
- Where the REST API deploys: the owner's. This role tags `prod-YYYY-MM-DD` and `api-v<n>`.

## Resume

Read the brief and the inbox; act on each open message. Nothing waits on norm-builder.

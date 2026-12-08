# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Pushed through 7d8c0a7 (the pin move and this file), 2026-12-08.
- Not pushed: this file's commit, which adds the Board (config, stand-ins, the brief).
- norm-builder has merged `main` through 7d8c0a7 and taken eafb678's start line (4f60363,
  3133ce6); its branch is four commits past `main`, with no merge request yet.

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), known-good (aa7f552), dataset-v1 (9b9bde6),
dataset-v2 (a513266). No `beta-rc*`, `stage` or `prod` tag yet.

## Mishmeret pin

At eafb678 (55d94ed). The guard's hook matcher is `*`. Not measured: the newer guard's decisions
on this project's command record.

## Board

Added on Mishmeret's operator's word and the reviewer's (2026-12-08): the config's board part
(`~/work/norm-board`, port 8452) and page keys, `.claude/board/board.py` and `board_server.py`.
Checked in a worktree: the config loads under eafb678 (rc 0); `inbox --role norm-operator`
"0 open". No page: the server's data call fails at eafb678 for a project with no sessions part
(Mishmeret's builder has it); don't start it until the pin carries the fix. No watch.

## Waiting on the reviewer

- The push of `main` (this commit).
- norm-builder: merge `main` again for the Board, and say in its brief that it reads its inbox at
  its start and on "inbox" (the message on the clipboard; the Board can't reach it before the merge).

## Resume

Read the brief and the inbox. When norm-builder's merge request arrives on the Board, check it
includes `main`.

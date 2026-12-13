# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Pushed through 61ff3d1 (2026-12-09, on the reviewer's word), with norm-builder's branch
  through 877de2c (Board message #3, the reviewer's word, `--ff-only`): d81ada2, the resolver's
  structure checks from the mislink review, and its state notes. Offline suites passed at
  877de2c: rules 225/225, cache 15/15, api, demo, hp_review. Not a release; no tag.
- Then this file's commits, pushed with its commit of 2026-12-13 (the reviewer's "push if useful").

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), known-good (aa7f552), dataset-v1 (9b9bde6),
dataset-v2 (a513266). No `beta-rc*`, `stage` or `prod` tag: the reviewer, 2026-12-09, "nothing
yet"; each still waits on their word and what it marks.

## Mishmeret pin

At eafb678 (55d94ed). The guard's hook matcher is `*`. Not measured: the newer guard's decisions
on this project's command record.

PIN NOTICE from Mishmeret's operator (relayed 2026-12-12): Mishmeret's main at 03df5cf, pinned at
`~/work/mishmeret/.pins/03df5cf72b6a23d24b5c9f6a3e18ee2667c0c7e5`, not pushed. Nothing to act on;
the move is the reviewer's call. A move to 03df5cf or later brings:
- Two optional keys, `guard.sensitive_paths` (files no session of the project reads or writes)
  and `guard.scripts` (a script given to named roles alone); Mishmeret's docs/REFERENCE.md, "The
  project's secrets and its gated scripts". A key lands in the pin move's own commit, never before.
- Mishmeret asks each project on this machine to list, at its pin move, the two paths another of
  the owner's projects closes to its own roles (a credentials file of its own, and
  `~/.claude.json`); the notice names both. With none listed, nothing changes here.
- With `~/.claude.json` listed: every read of it is refused, and so are `claude mcp get` and
  `add`/`add-json` with a header (`claude mcp list` passes); a listed path in a command's text
  (`git commit -m`, a heredoc, a grep pattern) is refused too; the way round is a file
  (`git commit -F`).
- pi's reads go through the guard (from a running pi session's next start).

Checked 2026-12-13, read only: eafb678..03df5cf is 205 commits. The new pin's
`role_guard.py --tools` on this config: every granted tool placed. Its board.py fixes the send
text (#126: where no watch rings, it says to ask the reviewer to say "inbox"). Not confirmed: the
page's data-call fix (#123). Not in it: the interpreter-heredoc gap (Mishmeret's A12, later).
Not run: setup_project.py's dry run; the new guard on this project's command record. If
`~/.claude.json` is listed, prose naming it is refused too: drop it from this file at the move.
Advice given: move once Mishmeret pushes 03df5cf or later; nothing at eafb678 blocks this project.

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
No page: the server's data call fails at eafb678 for a project with no sessions part (Mishmeret's
builder has it); don't start it until the pin carries the fix. No watch. Merge requests #1 and
#3 done; each answered on the Board (#4, #5). #6 to norm-builder (2026-12-12): the reviewer's
direction that rule tweaks wait unless one is a clear, large win; the Chayei Adam check stays as
merged; the review sheet's `other_link` on its Halachipedia rows is noted for later.

## Open, the reviewer's

- Whether to measure the newer guard on this project's command record. (Why norm-builder's start
  line has the push-and-pin skill: Mishmeret's operator already knows, the reviewer, 2026-12-09.)
- board.py's `send` to a pi role says "the watch rings it into norm-builder's session"; this
  project has no watch (no sessions part). Reported to Mishmeret's operator through the reviewer.
  Until fixed: after each send, the reviewer says "inbox" to norm-builder.
- At eafb678 the guard refuses `sed -i` on a tracked file but let a `python3` heredoc rewrite the
  same file. Reported to Mishmeret's operator through the reviewer, 2026-12-09; no answer yet.
  Use the Edit tool regardless.
- Whether and when to move the pin to 03df5cf (see the pin notice; not pushed by Mishmeret yet).

## Resume

Read the brief and the inbox; act on each open message. Board #4-#6 wait for norm-builder to read
them (the reviewer says "inbox" to it).

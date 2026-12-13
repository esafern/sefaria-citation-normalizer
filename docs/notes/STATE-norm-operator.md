# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged norm-builder's branch through 5d69fcf (Board #11, the reviewer's word 2026-12-13,
  `--ff-only` from 45c36ba): ade93bd, a resolver fix (the Shulchan Arukh section refusal now
  counts a section named in Hebrew; CHANGELOG Unreleased), and its state notes. Offline suites
  passed at 5d69fcf: rules 232/232, cache 15/15, api PASS, demo PASS. Not a release; no tag.
  Pushed with this file's commit after it, on the reviewer's word.
- Before it: through 1b107d3 (Board #9: `pipeline/hewiki_templates.py`, a `hebrew_templates`
  config for dataset v3, not built or published), pushed at 45c36ba; through b89648b (Board #7:
  `pipeline/rule_value.py`), pushed at 4a47288.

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
builder has it); don't start it until the pin carries the fix. No watch. Merge requests #1, #3,
#7, #9 and #11 done; each answered on the Board (#4, #5, #8, #10, #12). #6 to norm-builder (2026-12-12):
the reviewer's direction that rule tweaks wait unless one is a clear, large win; norm-builder
read it (its 66e2b02).

## Open, the reviewer's

- Whether to measure the newer guard on this project's command record. (Why norm-builder's start
  line has the push-and-pin skill: Mishmeret's operator already knows, the reviewer, 2026-12-09.)
- board.py's `send` to a pi role says "the watch rings it into norm-builder's session"; this
  project has no watch (no sessions part). Reported to Mishmeret's operator through the reviewer.
  Until fixed: after each send, the reviewer says "inbox" to norm-builder.
- At eafb678 the guard refuses `sed -i` on a tracked file but let a `python3` heredoc rewrite the
  same file. Reported to Mishmeret's operator through the reviewer, 2026-12-09; no answer yet.
  Use the Edit tool regardless.
- The pin move to 03df5cf or later: the owner, as norm-builder relays it (Board #11), waits for
  Mishmeret to push it. Not pushed yet (see the pin notice).
- A 0.3.0 release: CHANGELOG "Unreleased" holds the structure checks (wrong 94 -> 65 on the 7,250
  web citations). As at 0.2.0 (ea25d38): norm-builder runs the full check, bumps `__version__`
  and the CHANGELOG, and sends a merge request; this role then merges, tags `v0.3.0`, runs
  `gh release create` and `release_check.py --tag`, each on the reviewer's word. Not started;
  the owner's direction, as norm-builder relays it (its 746bd98, Board #9): the next release
  only after the ongoing work is finished.
- The demo's unlinked-reason view (`demo/DEPLOY.md` section 7, `CITENORM_DEMO_REASONS=1`): the
  reviewer's go; girsa-demo-operator deploys. DEPLOY.md gives the last archive, 2f6a5cd6, as
  taken down; no `demo-*` tag here. This role tags `demo-YYYY-MM-DD` when a deploy is confirmed.
- Where the REST API deploys: the owner's. This role tags `prod-YYYY-MM-DD` per confirmed deploy
  and `api-v<n>` when a version ships.

## Resume

Read the brief and the inbox; act on each open message. Board #12 (merged and pushed through
5d69fcf) waits for norm-builder to read it (the reviewer says "inbox" to it).

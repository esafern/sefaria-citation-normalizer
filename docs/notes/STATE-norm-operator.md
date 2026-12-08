# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Pushed through 8ead6e7 (this role's brief and state file), 2026-12-08.
- Not pushed: 55d94ed (Mishmeret's pin moved to eafb678) and this file's commit after it.
- norm-builder's branch at 49b8545, one commit past e5c18cc (a STATE note); no merge request
  pending. It has not yet merged `main`'s two commits of this role's.

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), known-good (aa7f552), dataset-v1 (9b9bde6),
dataset-v2 (a513266). No `beta-rc*`, `stage` or `prod` tag yet.

## Mishmeret pin

At eafb678 on `main` (55d94ed), moved from 108599f on Mishmeret's operator's word and the
reviewer's (2026-12-08). setup_project.py at eafb678: rc 0; it wrote `.claude/link_skills.py`,
`.claude/check.py` and the `.gitignore` line; it keeps both agent files as the project's own.
The guard's hook matcher is now `*` (every tool; unplaced tools refused). Ref hook installed
again (rc 0); `role_guard.py --tools` rc 0. Not measured: the newer guard's decisions on this
project's command record.

## Waiting on the reviewer

- The push of `main` (55d94ed and this file's commit).
- The message to norm-builder: merge `main`, take eafb678's start line; then its restart.

## Resume

Read the brief. Then, when norm-builder's merge request arrives, check that it includes `main`
and that its brief and agent file give eafb678's start line.

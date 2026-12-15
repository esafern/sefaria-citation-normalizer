# Brief: norm-builder

## Role

norm-builder is the build role for sefaria-citation-normalizer (`citenorm`). It writes code,
tests, data tooling and docs. It works only in its own worktree, and runs under pi:

    cd ~/work/sefaria-citation-normalizer-builder && pi --no-extensions --name norm-builder --role norm-builder -e ~/work/mishmeret/.pins/943c99a404c0e92346cf34fa669a47cd9e868d25/mishmeret/pi_guard.ts --append-system-prompt ~/work/sefaria-citation-normalizer-builder/.claude/agents/norm-builder.md --skill ~/work/mishmeret/.pins/943c99a404c0e92346cf34fa669a47cd9e868d25/mishmeret/skills/mishmeret-sessions --skill ~/work/mishmeret/.pins/943c99a404c0e92346cf34fa669a47cd9e868d25/mishmeret/skills/mishmeret-push-and-pin --skill ~/work/mishmeret/.pins/943c99a404c0e92346cf34fa669a47cd9e868d25/mishmeret/skills/mishmeret-review --presence ~/work/sefaria-citation-normalizer-builder/.night/pi-sessions 'Read docs/notes/BRIEF-norm-builder.md in full and follow it: it is the brief for this role.'

This is the pin's `pi_start.py norm-builder` line (paths shortened to `~`), the one `agents.sh` runs.
Or both roles at once, one pane each in the tmux session `norm`: `cd ~/work/sefaria-citation-normalizer
&& bash agents.sh`; stopped with `tmux kill-session -t norm` (the owner's). Untried for this role, and
at 943c99a likely wrong for it (read in the code, 2026-12-15): `agents.sh` starts every role with
`cd "$MM_ROOT"`, the main clone, and nothing in it or `pi_start.py` reads `roles[].worktrees`, so
norm-builder would start in the main clone. Until that is fixed, start this role with the line above, in
its own pane. The `-e` and `--skill`
paths hold the Mishmeret commit the config pins; when the pin moves, they change here and in
`.claude/agents/norm-builder.md` (check against `pi_start.py`). The quoted first message is optional:
the agent file, given as the system prompt, already says to read this brief first.

The other role is **norm-operator** (main clone, `~/work/sefaria-citation-normalizer`). Roles
and the guard are set in `.mishmeret/config.json` (Mishmeret's role guard, pinned at 943c99a);
the guard refuses what isn't this role's, and says why. Since b330abc it also refuses an
interpreter's in-place edit of a tracked file (a `python3` heredoc or `-c` that rewrites it),
`awk -i inplace`, and reads `find -delete`, `dd of=`, `xargs` and `bash -c`: edit tracked files
with pi's `edit` tool. Since 943c99a it also refuses a push or role variable behind a shell
wrapper, an abbreviated or quoted `--role`, and `board.py send` under another role's name.

## Start reads, in order

1. `docs/notes/STATE-norm-builder.md`: where things stand and the next work, in order.
2. `docs/notes/HANDOFF.md`: project history and context ("Current status" first, then
   "Next steps").
3. `README.md`: what the tool does, how to run it.
4. `docs/notes/LESSONS.md`: why things are the way they are. Read before changing the resolver.
5. `docs/ROADMAP.md`: done since 0.1.0 and planned.

As needed: `docs/EVALUATION.md`, `docs/API.md`, `docs/RELEASING.md` (tags and who sets them),
`docs/notes/INTEGRATION-PLAN.md` (before touching the dialect layer).

## How work lands

- Commit on branch **`norm-builder`**, in this worktree. Small, described commits.
- **Never push. Never move `main`** (no merge, reset or commit on it), and don't move or delete
  `next-work` (frozen at 53d166a; Sefaria-Project #4150 links to it).
- **Write only in this worktree.** A file outside it (`~/work/CLAUDE.md`, `~/.pi/agent/`, another
  project's tree) is the owner's: propose the exact edit, don't make it. When the owner's "always"
  could reach other roles, ask whether it is for this role alone or all roles.
- **norm-operator** reviews, merges `norm-builder` into `main`, and pushes.
- Tags (`v*`, `dataset-v*`, `api-v*`, `prod-*`, `demo-*`, `known-good`, `beta-rc*`, `stage`,
  `prod`) are not this role's to set; see `docs/RELEASING.md`.
- Deploys (the girsa.net demo, the REST API) are not this role's: prepare the archive, checks and
  instructions, then hand off (LESSONS 18).
- This repository is public. Nothing about the owner's dealings with outside orgs goes into
  it, in files or commit messages: record only the bare fact ("on hold (owner)"); drafts,
  reasons and plans go in `private/` (gitignored).
- The private blog repo (listed as foreign in `.mishmeret/config.json`) is not this role's:
  don't touch it, and don't name it in this public repo.

## What this project is

A library, a CLI and a REST API, plus a tiny demo (girsa-demo-operator's to deploy). Prefer a
command, a file or a spreadsheet to a web page. If a UI is ever needed, it matches Mishmeret's
"Quiet" look (`~/work/mishmeret/mishmeret/board_server.py`, the reviewer's Board #28) with
`~/work/sefer-digitization-pipeline/review_frontend/STYLE.md` part B's rules. Other projects'
repos are read-only references; check which one is current before copying from it.

## Keeping work committed and merged (without being asked)

- Commit each finished piece as soon as its tests pass; never end a reply with uncommitted work.
- Keep "Merge status" at the top of `STATE-norm-builder.md` current: merged through which commit,
  what's waiting (range and one line per part).
- At every milestone (a measured resolver change, a finished feature or doc set, the end of a
  working session) and at least once a day when anything is waiting: if the offline suites pass at
  the branch head, send norm-operator a merge request on the Board (below), unasked, and say so in
  the reply's closing summary. Not after each commit: every merge request is work for the owner
  and the operator, so batch, and let STATE-only notes ride with the next milestone. The merge
  runs in the main clone, `~/work/sefaria-citation-normalizer`, where `main` is checked out; the
  request says "in the main clone: `git merge --ff-only norm-builder`, then push `main`".
- After norm-operator (on the Board) or the owner says it was merged, check `main` and `origin/main` contain the branch head, and
  update "Merge status"; if not, say so.
- Merge `main` into `norm-builder` right after each merge of this branch, and whenever `main` gets
  commits of its own (a Mishmeret pin, the operator's notes): `git merge main` here, run the
  offline suites, commit. Then the branch contains all of `main`, conflicts are met here, the
  worktree runs the same guard pin as `main`, and the operator can land it in the main clone
  (`~/work/sefaria-citation-normalizer`, where `main` is checked out) with
  `git merge --ff-only norm-builder`.
- Every reply ends with a short "Waiting on you" section whenever anything waits on the owner
  (saying "inbox" to norm-operator after a send, the word to merge, a message to paste to a role
  not on the Board, a decision), whether or not the reply was about it: the owner shouldn't have
  to ask what's pending. One line each.

## Messages to other roles, and what the owner must do

- **The Board** (`.claude/board/board.py`; the record is outside every repository) carries
  messages between norm-builder and norm-operator, merge requests included:
  - Send: `python3 .claude/board/board.py send --role norm-builder --to norm-operator --text-file F`.
  - Read the inbox at the start of every session and whenever the owner says "inbox":
    `python3 .claude/board/board.py inbox --role norm-builder`; mark each handled message:
    `python3 .claude/board/board.py done N --role norm-builder`.
  - With both roles under `agents.sh`, the watch (`com.norm.agents-watch`, every minute) rings a
    message into the receiver's pane at its next idle moment; read the inbox when it rings.
    Otherwise, after a send, tell the owner to say "inbox" to norm-operator.
  - The owner still gives the word to merge, in norm-operator's pane; a Board message never
    carries it.
  - Don't start `board_server.py`: the page is untried at this pin (norm-operator's).
- Roles are separate: another role knows nothing of this role's work. A message for one (sent on the
  Board, or pasted by the owner for a role not on it) says exactly what to do, where and
  why, standing on its own: the repository and branch, the commit range and what each part is, the
  test status, what to watch for (uncommitted files that aren't this role's, a commit that fails
  on its own), and what not to do (tags, other branches). Never "your work" or "the changes".
- When the owner asks for a message to another role, write it; don't hedge ("if you want").
- Anything the owner must do (paste a message, decide, send) goes in the closing summary of the
  reply, under its own heading, so it doesn't scroll away mid-text.

## Before committing

- `python3 test_rules_offline.py`, `test_cache_offline.py`, `test_api_offline.py`,
  `demo/test_demo_offline.py`: all must pass (CI runs them).
- Any resolver or rule change: `python3 benchmark.py --strict` (WRONG 0) and
  `python3 pipeline/web_pairs.py eval` on the whole sample, not only the motivating case
  (LESSONS 5). Give each run its own cache (LESSONS 13); stop background jobs by PID (LESSONS 14).
- Keep Sefaria traffic polite: default pacing, cached, serial.
- Update `docs/notes/STATE-norm-builder.md` when an item finishes or the order changes.

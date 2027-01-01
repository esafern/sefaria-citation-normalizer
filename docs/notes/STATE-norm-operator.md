# State: norm-operator

_Rewritten in place; 6,000 bytes at most. Brief: `docs/notes/BRIEF-norm-operator.md`._

## Main and pushes

- Merged through ee6d5d0 (#65: Rokeach out of the absent trap; 70 works, 462 citations).
- Then, by 2026-12-24, through 5386636 (#105, #106): #68, release 0.4.0 (8245416), #94, #97, #100,
  #102; suites PASS.
- Then ca6bb65 (#108; the word 2026-12-25): the opt-in linker fallback (0.99, off by default),
  code b944fa2646; suites PASS, a wheel built from it carries linker_model.json.
- Then 8731e5d (#126) and bea4941 (#136); 2026-12-27.
- Then a9c10f1 (#159; the word 2026-12-28): the resolver fixes, code af901bd8d9; suites PASS.
  Then 38698ba (#163), three data sets rebuilt, and d91c8f4 (#169), "Shabbat (23a)" read as the
  side it names, code 4c55d9376e, and the v4 build; the word 2026-12-29, suites PASS.
  Later commits: `git ls-remote origin main`.
- The weekly canary (`com.norm.canary`): first run 2026-12-27 09:00, exit 0 (0 WRONG, 0 trap
  links; nothing to compare with yet).

## Tags

v0.1.0 (dce6ee7), v0.2.0 (aa7f552), v0.3.0 (a43c716; GitHub release "citenorm 0.3.0"),
v0.4.0 (8245416, 2026-12-21; GitHub release "citenorm 0.4.0", notes the CHANGELOG entry),
demo-2026-12-19 (636f114), demo-2026-12-21 (81465dd), demo-2026-12-24 (67e0757), demo-2026-12-28 (8cdf70e), dataset-v1 (9b9bde6), dataset-v2 (a513266),
dataset-v3 (9e31f6b; Hugging Face revision b62e5a76), dataset-v4 (736c2a8, 2026-12-29; Hugging
Face revision e4fe334b, equal to the build); pushed. No
`beta-rc*`, `stage` or `prod` tag: each waits on the reviewer's word and what it marks (a tag
that must move can't be pushed since the pin move: make it a branch).

The branch known-good: a9c10f1 here and on origin (2026-12-29, `release_check.py --move`: PASS,
code af901bd8d9, benchmark 0 WRONG, trap 462 citations of 70 works 0 linked, web sample 21 WRONG
all reviewed), from 1ffcb7c. The script moves it to HEAD: for an older commit, run it in a
detached worktree there. GitHub ruleset 30230859 on the branch: no deletion, no force push, no bypass (#83).

## Mishmeret pin

At 3a127965 (ec5e369; 2026-12-28, the reviewer's word), from 1a3fa371. Done: `ref_hook.py
--install`, `link_skills.py`, `role_guard.py --tools`; norm-builder's start line; the shim is b4b663fa's.
`projects.Mishmeret.accept`: mishmeret-operator may send to our Board (the word 2026-12-29).

- New: `board.py send --self` at a long job's end rings its own role; `uv run X` is judged as X; a
  message word for word an earlier one is refused.
- The closed repository is named only in `.mishmeret/config.local.json` (ignored, this machine's;
  a new clone needs it made again). `board.py facts` counts it. A broken one stops all writes: `rm` it.
- Since c61cc90d, refused: starting a session under another role's name; stopping, attaching to
  or resuming another role's session, or one whose id the guard can't read (`claude stop $ID`).
- Since b9f9389: a file written by a heredoc through cat or tee (use the write tool);
  `git push --no-verify`; a refused command after `(cd X && ...);`; a command not judged in 12 s.
- A known gap: write `cd X && git ...`, never `cd X; git ...`. Tracked files: the edit tool.
- `start_reads` (shared briefs) not taken. setup_project.py: norm-operator goes in `--operator`
  only, not also `--role`.
- The reviewer's USB push key, when set up: each push waits for a touch, so tell them just before.
  The saved GitHub login becomes read-only then, so every `gh` write is the owner's, on GitHub's
  page (Mishmeret's 88dcd251, push-key-steps, step 7). A release: I push the tag, check it with
  `git ls-remote --tags`, put the CHANGELOG entry on the clipboard and give the owner the link
  `.../releases/new?tag=v<version>&title=citenorm%20<version>` (untried); never `gh release create`.
  RELEASING.md's step 3 says so since 5a7b95c.

## Board

Since a8a9da6: `~/work/norm-board`, port 8452; `.claude/board/board.py` and `board_server.py`.
The page runs (seen 2026-12-31, http://127.0.0.1:8452).

The roles' sessions: the config's sessions part (282da8a; tmux session `norm`, launchd prefix
`com.norm`), `agents.sh` and `agents-morning.sh` (d36058c), `.night/` ignored. The watch
`com.norm.agents-watch` runs every minute (`.night/next.log`) and rings both ways.

The finish hook (Stop) works for both roles (this one 2026-12-23 07:55:03). No restart within
10 min of a start. Since 24e0b50, board_hook.py (UserPromptSubmit, SessionStart) lets a prompt or
ring in the 120 s stop the close: not yet seen live. A pi started by hand has no guard and no
hook: use `bash agents.sh norm-builder` (the reviewer).

## Open, the reviewer's

`guard.handover` stays out (the reviewer, 2026-12-16).

- The demo: 8cdf70e (0.4.0, cache demo.af901bd8d9) seen live at girsa.net/cite/ 2026-12-28.
  Rollback: 67e07578.
- The REST API at api.girsa.net: asked 2026-12-16; no DNS record yet; no deploy steps yet
  (API.md "Deploying (open)"). Who deploys, the owner's. Tags `api-v1`, `prod-YYYY-MM-DD`.
- Claude Code's memory: off (`.claude/settings.json`; the reviewer, 2026-12-27).
- More, kept private: the main clone's `private/OPEN-owner.md`; read it at each start.
- Closing Girsa's #490 on its Board (settled by 60bfaf5; Girsa's operator told 2026-12-21).

## Resume

**NEXT, the 1.0 list (Board item #4, answered A 2027-01-01; rows in the audit's TRIAGE.md):** the
offline test file (7n-1..3), the README's API label and 1.0's public names, Malveh veLoveh (5-M1),
the install lines (8c-1), V6n-1. NOT SENT to norm-builder: it starts after Mishmeret's 1.0 work
(its Board #244) and the pin's move. All else is on CODE HOLD (the reviewer, 2026-12-30), except
a fault a user reports; notes may land. Before 1.0: the release check, a closing read since 4418bdd.
The wrong-book fix f13ed13 (items #1-#3) is merged. The live demo lacks it: a new archive waits
on their word. Milah -> Meilah and Noda -> Niddah remain (known limits, the audit's view).
Pushed through 3ed241c, 2026-12-31. Next start: `bash agents.sh`; brief, then inbox.

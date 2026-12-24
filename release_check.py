#!/usr/bin/env python3
"""The full check: decides whether the branch `known-good` may move to HEAD (docs/RELEASING.md).

  1. the offline suites: test_rules_offline.py, test_cache_offline.py, demo/test_demo_offline.py,
     test_hp_review_offline.py, test_api_offline.py
  2. benchmark.py --strict: 0 WRONG on the 139-citation benchmark (networked; cached per code version)
     test_absent_trap.py: no link for any of 468 citations of works Sefaria lacks (networked; cached)
  3. the web sample (data/web_pairs.json) scored at HEAD's code: no WRONG, mangled or clean, outside
     the reviewed list in docs/known_wrong.json, and no request errors.
     `python3 pipeline/web_pairs.py eval` produces it (hours on a cold cache, minutes on a warm one).

Run: python3 release_check.py           exit 0 = known-good may move to HEAD
     python3 release_check.py --move    ...and move it, here and on origin (the operator's)
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from citenorm import code_fingerprint  # noqa: E402


def run(*cmd):
    """(passed, the line to show): stdout's last line, or on a failure stderr's when it has one
    (benchmark.py exits with its reason on stderr, and the gate printed an empty reason: audit
    2026-12-20, N8)."""
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    tail = (r.stdout.strip().splitlines() or [""])[-1]
    err = (r.stderr.strip().splitlines() or [""])[-1]
    if r.returncode != 0 and err:
        tail = f"{tail} | {err}" if tail else err
    return r.returncode == 0, tail


# Files whose uncommitted changes would put known-good on a commit that does not hold what was checked:
# the resolver and demo, the scorer and its reviewed list, the samples and the suites themselves.
CHECKED_PATHS = ["citenorm", "demo", "benchmark.py", "release_check.py", "docs/known_wrong.json",
                 "data/citation_dataset.json", "data/web_pairs.json", "data/web_pairs_scored.json",
                 "data/web_pairs_scored.meta.json", "data/absent_works_trap.json", "pipeline/web_pairs.py",
                 "test_rules_offline.py", "test_cache_offline.py", "test_api_offline.py",
                 "test_hp_review_offline.py", "test_absent_trap.py"]


def web_sample_check(meta, rows, pairs, known, fp):
    """The scored web sample against HEAD's code: (ok, lines to print). It must be scored by this
    code, hold a scored row for every pair of the sample, add no WRONG outside the reviewed list,
    and have had no request errors (audit 2026-12-15, finding 11: an empty or partial file used to
    pass as "0 WRONG"). Clean rows count too (audit 2026-12-24, finding 3: a clean citation turned
    WRONG used to pass)."""
    if meta.get("code_fingerprint") != fp:
        return False, [f"FAIL web sample: scored with code {meta.get('code_fingerprint')}, HEAD is {fp}; "
                       f"run python3 pipeline/web_pairs.py eval"]
    if len(rows) != len(pairs) or [r.get("raw") for r in rows] != [p["raw"] for p in pairs]:
        return False, [f"FAIL web sample: {len(rows)} scored rows for {len(pairs)} pairs, or not the same "
                       f"pairs; run python3 pipeline/web_pairs.py eval"]
    unscored = sum(1 for r in rows if not r.get("outcome"))
    wrong = [(r["raw"], r.get("ours")) for r in rows if r.get("outcome") == "WRONG"]
    clean = sum(1 for r in rows if r.get("outcome") == "WRONG" and r.get("clean"))
    new = [w for w in wrong if w not in known]
    errs = sum(meta.get("errors", {}).values())
    ok = not new and not errs and not unscored
    lines = [f"{'ok  ' if ok else 'FAIL'} web sample                     {len(wrong)} WRONG "
             f"({len(wrong) - clean} mangled, {clean} clean), "
             f"{len(new)} not in docs/known_wrong.json, {errs} request errors, {unscored} rows unscored"]
    lines += [f"       new WRONG: {w[0]!r} -> {w[1]}" for w in new]
    return ok, lines


# A branch, by its full name: origin also held a tag `known-good` until 2026-12, and git reads the
# bare name as the tag.
KNOWN_GOOD = "refs/heads/known-good"


def known_good_check():
    """(known-good's commit, or None; why it may not move to HEAD, or None). It only moves forward:
    HEAD must contain it. A missing branch is a failure, not created here: without it there is
    nothing to hold "forward" against."""
    r = subprocess.run(["git", "rev-parse", "-q", "--verify", KNOWN_GOOD + "^{commit}"], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None, f"no branch {KNOWN_GOOD} here (docs/RELEASING.md, \"known-good\")"
    old = r.stdout.strip()
    if subprocess.run(["git", "merge-base", "--is-ancestor", old, "HEAD"], cwd=ROOT).returncode != 0:
        return old, "HEAD does not contain known-good: the branch would move backward or sideways"
    return old, None


def move_known_good(old, fp):
    """Move known-good from `old` to HEAD, here and on origin. Never forced: update-ref refuses if the
    branch is no longer at `old`, and origin refuses a move that isn't forward. If the push fails, the
    branch here has moved already; run again to push it."""
    subprocess.run(["git", "update-ref", "--create-reflog", "-m", f"full check passed: code {fp}",
                    KNOWN_GOOD, "HEAD", old], cwd=ROOT, check=True)
    subprocess.run(["git", "push", "origin", f"{KNOWN_GOOD}:{KNOWN_GOOD}"], cwd=ROOT, check=True)


def main():
    # refused before the long checks: `--tag` moved the old tag, and ignoring it would look like a move
    unknown = [a for a in sys.argv[1:] if a != "--move"]
    if unknown:
        sys.exit(f"unknown argument {' '.join(unknown)}; the only one is --move (it replaced --tag)")
    ok_all = True
    for cmd in (["python3", "test_rules_offline.py"], ["python3", "test_cache_offline.py"],
                ["python3", "demo/test_demo_offline.py"], ["python3", "test_hp_review_offline.py"], ["python3", "test_api_offline.py"],
                ["python3", "benchmark.py", "--strict"], ["python3", "test_absent_trap.py"]):
        ok, tail = run(*cmd)
        print(f"{'ok  ' if ok else 'FAIL'} {' '.join(cmd[1:]):32} {tail[:200]}")
        ok_all &= ok

    meta_path = os.path.join(ROOT, "data", "web_pairs_scored.meta.json")
    scored_path = os.path.join(ROOT, "data", "web_pairs_scored.json")
    fp = code_fingerprint()
    meta = json.load(open(meta_path, encoding="utf-8")) if os.path.exists(meta_path) else {}
    rows = json.load(open(scored_path, encoding="utf-8")) if os.path.exists(scored_path) else []
    pairs = json.load(open(os.path.join(ROOT, "data", "web_pairs.json"), encoding="utf-8"))["pairs"]
    reviewed = json.load(open(os.path.join(ROOT, "docs", "known_wrong.json"), encoding="utf-8"))
    known = {(w["raw"], w["ours"]) for part in ("mangled", "clean") for w in reviewed.get(part, [])}
    ok, lines = web_sample_check(meta, rows, pairs, known, fp)
    print("\n".join(lines))
    ok_all &= ok

    head = subprocess.run(["git", "rev-parse", "--short=8", "HEAD"], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", *CHECKED_PATHS], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    if dirty:
        print("FAIL uncommitted changes in what the check covers:\n" + dirty)
        ok_all = False
    old, why_not = known_good_check()
    if why_not:
        print("FAIL " + why_not)
        ok_all = False
    print(f"\n{'PASS' if ok_all else 'NOT READY'}: {head} (code {fp})")
    if ok_all and "--move" in sys.argv:
        move_known_good(old, fp)
        print(f"known-good {old[:8]} -> {head} (full check passed: code {fp})")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())

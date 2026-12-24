#!/usr/bin/env python3
"""The live canary: has Sefaria's /api/name changed what citenorm answers? (networked)

Every answer cache freezes Sefaria's behavior: benchmark.py and test_absent_trap.py keep answers
per code version, and ~/.cache/citenorm/titles.json keeps the title list for good. When Sefaria
changes (a release, new alternate titles, /api/name moving onto the linker), citenorm's answers
can change with no change to citenorm. This run asks everything afresh and compares the answers
with the previous run's.

Each run gets its own folder, pipeline/canary/<UTC date and time>/ (gitignored): a fresh title
list (titles.json), its own answer cache (answers_cache.json; a stopped run resumes from it with
--resume) and result.json. It checks
  - the benchmark (data/citation_dataset.json, 139 citations): every WRONG listed, must be 0;
  - the absent-works trap (data/absent_works_trap.json): each work re-checked as absent, then
    each citation, which must stay unlinked (as test_absent_trap.py);
and lists every answer, trap presence match and title-list count that differs from the previous
completed run's. When the two runs' code fingerprints differ, a change may be citenorm's own.

Run weekly, and on Sefaria's release tags, and before a demo deploy. Several thousand requests
at the trap's pacing (0.3 s): tens of minutes.

  python3 canary.py                  run, then compare with the previous run
  python3 canary.py --resume DIR     finish a stopped run in DIR, then compare
  python3 canary.py --compare A B    compare two runs' folders (offline)

Exit: 0 no failure and nothing changed; 1 a benchmark WRONG or a trap link; 2 Sefaria didn't
answer some checks (rerun with --resume); 3 a trap work Sefaria may now have, not reviewed;
4 no failure, but answers changed since the previous run (read the list). A change to Sefaria's
title list alone is printed, not exit 4.
"""
import datetime
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [ROOT, os.path.join(ROOT, "pipeline")]
from citenorm import code_fingerprint  # noqa: E402
from citenorm import resolve as R  # noqa: E402
from benchmark import classify  # noqa: E402
import presence  # noqa: E402

RUNS = os.path.join(ROOT, "pipeline", "canary")
POLITE = 0.3


def _commit():
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() or None


def run(folder, bench, trap):
    """Ask Sefaria everything afresh, with the folder's own title list and answer cache. Returns the
    result (also written to folder/result.json)."""
    os.makedirs(folder, exist_ok=True)
    commit, fingerprint = _commit(), code_fingerprint()     # at the start: HEAD may move during the run
    old_env = os.environ.get("CITENORM_CACHE")
    old_memo = os.environ.pop("CITENORM_API_MEMO", None)   # a memo would replay stored answers
    os.environ["CITENORM_CACHE"] = folder          # the title list: fresh, in this run's folder
    cache = R.Cache(os.path.join(folder, "answers_cache.json"))
    try:
        unavailable = []
        try:
            n_titles = len(R._load_titles())
        except R.ResolverUnavailable as e:
            n_titles = None
            unavailable.append(f"title list: {e}")
        bench_out = {}
        if n_titles is not None:
            for d in bench:
                try:
                    url = R.resolve(d["raw"], cache=cache, polite=POLITE)
                except R.ResolverUnavailable:
                    unavailable.append(d["raw"])
                    continue
                bench_out[d["raw"]] = {"url": url, "outcome": classify(url, d["sefaria_ref"])}
            cache.save()
        reviewed = trap.get("reviewed_matches", {})
        presence_out, trap_out, now_present = {}, {}, []
        for w in trap["works"] if n_titles is not None else []:
            p = presence.check(w["work"], delay=POLITE)
            if p["present"] is None:
                unavailable.append(w["work"])
                continue
            presence_out[w["work"]] = p["match"] if p["present"] else None
            if p["present"] and reviewed.get(w["work"], {}).get("match") != p["match"]:
                now_present.append([w["work"], p["match"]])
                continue
            for c in w["citations"]:
                try:
                    trap_out[c] = R.resolve(c, cache=cache, polite=POLITE)
                except R.ResolverUnavailable:
                    unavailable.append(c)
            cache.save()
    finally:
        cache.save()                               # on any exit: --resume asks only what is left
        if old_env is None:
            os.environ.pop("CITENORM_CACHE", None)
        else:
            os.environ["CITENORM_CACHE"] = old_env
        if old_memo is not None:
            os.environ["CITENORM_API_MEMO"] = old_memo
    result = {"finished": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
              "code_fingerprint": fingerprint, "commit": commit, "titles": n_titles,
              "benchmark": bench_out, "presence": presence_out, "trap": trap_out,
              "now_present": now_present, "unavailable": unavailable}
    R._write_json_atomic(os.path.join(folder, "result.json"), result)
    return result


def summary(res):
    """(exit code before comparing, lines)."""
    b = res["benchmark"]
    counts = {}
    for v in b.values():
        counts[v["outcome"]] = counts.get(v["outcome"], 0) + 1
    wrong = [(c, v["url"]) for c, v in b.items() if v["outcome"] == "WRONG"]
    linked = [(c, u) for c, u in res["trap"].items() if u]
    lines = [f"canary at code {res['code_fingerprint']} ({res['commit']}), finished {res['finished']}, "
             f"title list {res['titles']}",
             "benchmark: " + ", ".join(f"{k} {counts.get(k, 0)}" for k in
                                       ("correct", "coarser", "finer", "WRONG", "unresolved"))
             + f" ({len(b)} answered)"]
    lines += [f"  WRONG {c!r} -> {u}" for c, u in wrong]
    lines.append(f"trap: {len(res['trap'])} citations checked, {len(linked)} linked (must be 0), "
                 f"{len(res['now_present'])} works skipped, not reviewed (must be 0)")
    lines += [f"  LINKED {c!r} -> {u}" for c, u in linked]
    lines += [f"  now on Sefaria? {w!r} matches {m!r}: review it (test_absent_trap.py says how)"
              for w, m in res["now_present"]]
    if res["unavailable"]:
        lines.append(f"Sefaria didn't answer {len(res['unavailable'])} checks: rerun with --resume")
    code = 1 if wrong or linked else 2 if res["unavailable"] else 3 if res["now_present"] else 0
    return code, lines


def compare(old, new):
    """(changes, notes) between two runs' results: changes are answers, trap links and presence
    matches that differ (exit 4); notes are the code and the title list's count, printed but not a
    change by themselves (audit 2026-12-24, finding 4: Sefaria adds titles most weeks)."""
    lines, notes = [], []
    if old["code_fingerprint"] != new["code_fingerprint"]:
        notes.append(f"code changed too ({old['code_fingerprint']} -> {new['code_fingerprint']}): "
                     f"a difference above may be citenorm's, not Sefaria's")
    if old["titles"] != new["titles"]:
        notes.append(f"title list: {old['titles']} -> {new['titles']} titles")
    for part, show in (("benchmark", lambda v: f"{v['url']} ({v['outcome']})"),
                       ("trap", lambda v: str(v)), ("presence", lambda v: repr(v))):
        a, b = old[part], new[part]
        for k in sorted(set(a) & set(b)):
            if a[k] != b[k]:
                lines.append(f"{part} {k!r}: {show(a[k])} -> {show(b[k])}")
        gone = len(set(a) - set(b))
        if gone:
            lines.append(f"{part}: {gone} checked before, not this time")
    return lines, notes


def titles_diff(old_folder, new_folder):
    """Titles added to and dropped from Sefaria's list between two runs (the counts alone can hide
    both), with a few of each."""
    try:
        a, b = (set(json.load(open(os.path.join(f, "titles.json"), encoding="utf-8"))["books"])
                for f in (old_folder, new_folder))
    except (OSError, ValueError, KeyError):
        return []
    return [f"titles {name}: {len(s)}" + (f" (e.g. {', '.join(sorted(s)[:5])})" if s else "")
            for name, s in (("added", b - a), ("dropped", a - b)) if s]


def _load(folder):
    with open(os.path.join(folder, "result.json"), encoding="utf-8") as f:
        return json.load(f)


def previous(before):
    """The last completed run's folder older than `before`, or None."""
    if not os.path.isdir(RUNS):
        return None
    done = sorted(d for d in os.listdir(RUNS) if d < os.path.basename(before)
                  and os.path.exists(os.path.join(RUNS, d, "result.json"))
                  and not _load(os.path.join(RUNS, d))["unavailable"])
    return os.path.join(RUNS, done[-1]) if done else None


def report(folder, res):
    code, lines = summary(res)
    prev = previous(folder)
    if prev is None:
        lines.append("no previous completed run to compare with")
    else:
        diff, notes = compare(_load(prev), res)
        notes += titles_diff(prev, folder)
        lines.append(f"against {os.path.relpath(prev, ROOT)}: "
                     + (f"{len(diff)} answers changed" if diff else "no answer changed"))
        lines += ["  " + x for x in diff + notes]
        if diff and code == 0:
            code = 4
    print("\n".join(lines))
    return code


def main(argv):
    if argv[:1] == ["--compare"] and len(argv) == 3:
        diff, notes = compare(_load(argv[1]), _load(argv[2]))
        notes += titles_diff(argv[1], argv[2])
        print("\n".join(diff + notes) if diff or notes else "no differences")
        return 4 if diff else 0
    if argv[:1] == ["--resume"] and len(argv) == 2:
        folder = os.path.abspath(argv[1])
    elif not argv:
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H%MZ")
        folder = os.path.join(RUNS, stamp)
        if os.path.exists(folder):
            sys.exit(f"{folder} exists: resume it with --resume")
    else:
        sys.exit("usage: canary.py | canary.py --resume DIR | canary.py --compare A B")
    with open(os.path.join(ROOT, "data", "citation_dataset.json"), encoding="utf-8") as f:
        bench = json.load(f)
    with open(os.path.join(ROOT, "data", "absent_works_trap.json"), encoding="utf-8") as f:
        trap = json.load(f)
    print(f"canary run in {os.path.relpath(folder, ROOT)}", flush=True)
    return report(folder, run(folder, bench, trap))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

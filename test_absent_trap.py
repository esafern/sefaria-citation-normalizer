#!/usr/bin/env python3
"""The absent-works mislink trap (networked): citations of works Sefaria doesn't have
must stay unlinked.

data/absent_works_trap.json (built by pipeline/build_absent_trap.py) holds real
Halachipedia citations of 70 of the 71 works on the most-wanted list (Rokeach left out, see
pipeline/build_absent_trap.py). A link for any of them is
a mislink by construction, usually a dropped word (`Chazon Ish OC 6:10` -> the Shulchan
Arukh) or a look-alike title.

First each work is re-checked live (pipeline/presence.py): Sefaria adds texts. A match a person
reviewed as a different work (the file's "reviewed_matches") is checked as usual. Any other match
is skipped and fails the run until reviewed (audit 2026-12-20, N4: a skip used to pass quietly,
and the gate printed only the skip note). The summary, with the skips counted, is the last line.
Answers are cached per code version, like benchmark.py.

Run: python3 test_absent_trap.py     exit 0 = nothing linked, 1 = a link, 2 = Sefaria unreachable,
                                     3 = a work Sefaria may now have, not yet reviewed
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "pipeline"))
from citenorm import code_fingerprint  # noqa: E402
from citenorm.resolve import resolve, Cache, ResolverUnavailable  # noqa: E402
import presence  # noqa: E402


def main(trap_path=None, cache=None):
    """trap_path and cache: for the offline test (test_cache_offline.py); the run uses the repository's."""
    trap = json.load(open(trap_path or os.path.join(HERE, "data", "absent_works_trap.json"),
                          encoding="utf-8"))
    if cache is None:
        cache = Cache(os.path.join(HERE, "pipeline", f"absent_trap.{code_fingerprint()}_cache.json"))
    reviewed = trap.get("reviewed_matches", {})
    linked, now_present, unavailable, checked, n_reviewed = [], [], [], 0, 0
    for w in trap["works"]:
        p = presence.check(w["work"], delay=0.3)
        if p["present"] is None:
            unavailable.append(w["work"])
            continue
        if p["present"]:
            if reviewed.get(w["work"], {}).get("match") != p["match"]:
                now_present.append((w["work"], p["match"]))
                continue
            n_reviewed += 1          # a different work, by a person's review: check it
        for c in w["citations"]:
            try:
                url = resolve(c, cache=cache, polite=0.3)
            except ResolverUnavailable:
                unavailable.append(c)
                continue
            checked += 1
            if url:
                linked.append((w["work"], c, url))
        cache.save()
    cache.save()

    for work, c, url in linked:
        print(f"  LINKED {c!r} ({work}) -> {url}")
    for work, match in now_present:
        print(f"  now on Sefaria? {work!r} matches {match!r}: skipped, not reviewed. If it is the "
              f"work, leave it out (or rebuild the most-wanted list); if not, add it to "
              f"_REVIEWED_MATCHES; then rebuild (pipeline/build_absent_trap.py)")
    if unavailable:
        print(f"  Sefaria unreachable for {len(unavailable)} checks (nothing cached); rerun")
    n_works = len(trap["works"]) - len(now_present)
    extra = f" ({n_reviewed} with a reviewed match)" if n_reviewed else ""
    print(f"absent-works trap: {checked} citations of {n_works} works checked{extra}, "
          f"{len(linked)} linked (must be 0), {len(now_present)} works skipped, not reviewed "
          f"(must be 0)" + (f", {len(unavailable)} unanswered" if unavailable else ""))
    if linked:
        return 1
    if unavailable:
        return 2
    return 3 if now_present else 0


if __name__ == "__main__":
    sys.exit(main())

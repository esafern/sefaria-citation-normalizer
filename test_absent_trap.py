#!/usr/bin/env python3
"""The absent-works mislink trap (networked): citations of works Sefaria doesn't have
must stay unlinked.

data/absent_works_trap.json (built by pipeline/build_absent_trap.py) holds real
Halachipedia citations of 70 of the 71 works on the most-wanted list (Rokeach left out, see
pipeline/build_absent_trap.py). A link for any of them is
a mislink by construction, usually a dropped word (`Chazon Ish OC 6:10` -> the Shulchan
Arukh) or a look-alike title.

First each work is re-checked live (pipeline/presence.py): Sefaria adds texts, and a work
it now has is reported and skipped, not failed (rebuild the list and the most-wanted list).
Answers are cached per code version, like benchmark.py.

Run: python3 test_absent_trap.py     exit 0 = nothing linked, 1 = a link, 2 = Sefaria unreachable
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


def main():
    trap = json.load(open(os.path.join(HERE, "data", "absent_works_trap.json"), encoding="utf-8"))
    cache = Cache(os.path.join(HERE, "pipeline", f"absent_trap.{code_fingerprint()}_cache.json"))
    linked, now_present, unavailable, checked = [], [], [], 0
    for w in trap["works"]:
        p = presence.check(w["work"], delay=0.3)
        if p["present"] is None:
            unavailable.append(w["work"])
            continue
        if p["present"]:
            now_present.append((w["work"], p["match"]))
            continue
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

    n_works = len(trap["works"]) - len(now_present)
    print(f"absent-works trap: {checked} citations of {n_works} works checked, "
          f"{len(linked)} linked (must be 0)")
    for work, c, url in linked:
        print(f"  LINKED {c!r} ({work}) -> {url}")
    for work, match in now_present:
        print(f"  now on Sefaria? {work!r} matches {match!r}: skipped; review, then rebuild "
              f"(pipeline/build_absent_trap.py)")
    if unavailable:
        print(f"  Sefaria unreachable for {len(unavailable)} checks (nothing cached); rerun")
    if linked:
        return 1
    return 2 if unavailable else 0


if __name__ == "__main__":
    sys.exit(main())

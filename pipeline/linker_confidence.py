#!/usr/bin/env python3
"""Confidence for Sefaria's linker by kind of answer, from a linker_eval run.

Groups the linker's answers on labeled citations by its debug record (find-refs?debug=1) and
counts how often each group is right. "Right" = correct, coarser, finer or label noise (as
linker_eval scores them); "wrong" = WRONG. Unlinked answers are counted apart.

Features per answer:
  options   how many readings the linker considered (1, 2, 3+)
  context   whether it used context, and whether that context came from another line of the
            same request (a batch artifact, flagged, not a real feature of the citation)
  rewritten whether the parts it finally used differ from the parts it first read
  parts     the classes of the resolved parts (RawRefPart, RangedRawRefParts, TermContext ...)
  title     whether the matched title string is the book's canonical title (exact) or another

  python3 pipeline/linker_confidence.py [dev]     # reads pipeline/linker_eval/<set>.json
      -> pipeline/linker_eval/<set>_confidence.csv and a summary printed
  python3 pipeline/linker_confidence.py dev_alone # the same, with the answers resent one per
                                                  # request (linker_eval.py merge) in place of batch ones
"""
import collections
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GOOD = ("correct", "coarser", "finer", "label_noise")


def features(r):
    d = r.get("linker_debug") or []
    o = d[0] if d else {}
    n = len(d)
    ctx = [x for x in d if x.get("context_type")]
    if not ctx:
        context = "none"
    else:
        cref = (ctx[0].get("context_ref") or "").split(" ")[0].lower()
        context = "same line" if cref and cref in r["raw"].lower() else "other line"
    title = (o.get("resolved_part_strs") or [""])[0]
    book = (r.get("linker_ref") or [""])[0]
    exact = bool(title) and book.lower().startswith(title.lower())
    return {
        "options": "1" if n <= 1 else ("2" if n == 2 else "3+"),
        "context": context,
        "rewritten": "yes" if o.get("orig_part_strs") != o.get("final_part_strs") else "no",
        "parts": "+".join(sorted(set(o.get("resolved_part_classes") or []))) or "-",
        "title": "exact" if exact else "other",
    }


def main(which="dev"):
    rows = [r for r in json.load(open(os.path.join(HERE, "linker_eval", f"{which}.json"), encoding="utf-8"))
            if "linker_outcome" in r]
    groups = collections.defaultdict(collections.Counter)
    unlinked, crashed = collections.Counter(), collections.Counter()
    for r in rows:
        kind = "mangled" if not r.get("clean") else "clean"
        if r["linker_outcome"] == "crashed":
            crashed[kind] += 1
            continue
        if not r.get("linker_ref"):
            unlinked[kind] += 1
            continue
        f = features(r)
        key = (f["options"], f["context"], f["rewritten"], f["title"], f["parts"])
        groups[key]["right" if r["linker_outcome"] in GOOD else "wrong"] += 1
        groups[key][kind] += 1
    out = os.path.join(HERE, "linker_eval", f"{which}_confidence.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["options", "context", "rewritten", "title", "parts", "answers", "right", "wrong",
                    "right_pct", "of_which_mangled"])
        for key, c in sorted(groups.items(), key=lambda kv: -sum(kv[1][k] for k in ("right", "wrong"))):
            n = c["right"] + c["wrong"]
            w.writerow(list(key) + [n, c["right"], c["wrong"], f"{100 * c['right'] / n:.1f}", c["mangled"]])
    linked = sum(c["right"] + c["wrong"] for c in groups.values())
    print(f"{len(rows)} labeled citations: {linked} linked, unlinked {dict(unlinked)}, crashed {dict(crashed)}")
    for feat, idx in (("options", 0), ("context", 1), ("rewritten", 2), ("title", 3)):
        t = collections.defaultdict(collections.Counter)
        for key, c in groups.items():
            t[key[idx]]["right"] += c["right"]
            t[key[idx]]["wrong"] += c["wrong"]
        print(f"  by {feat}: " + "; ".join(
            f"{v}: {c['right']}/{c['right'] + c['wrong']} right ({100 * c['right'] / (c['right'] + c['wrong']):.1f}%)"
            for v, c in sorted(t.items())))
    print(f"-> {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dev")

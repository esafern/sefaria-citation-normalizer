#!/usr/bin/env python3
"""A calibrated confidence for Sefaria's linker (find-refs): how likely is a linked answer right?

The direction step 4 (the owner, 2026-12-22). find-refs gives no confidence; its debug record
(find-refs?debug=1) holds what one needs. This fits a small logistic model on labeled answers,
from features the linker has at answer time only (never the label, nor whether the citation is in
Sefaria's own form), and reports its calibration: in each band of predicted confidence, how many
answers were right. "Right" = correct, coarser, finer or label noise; "wrong" = WRONG (as
linker_eval.py scores them). Unlinked and crashed answers are left out: the question is how far
to trust a link.

  python3 pipeline/linker_calibrate.py FIT [CHECK]
      FIT, CHECK: linker_eval outputs (dev_alone.json, 2026-12-22/dev_alone.json, holdout.json; a
      bare name is read in pipeline/linker_eval/). With CHECK, the model fit on FIT is scored on
      CHECK (the held-out discipline: CHECK is never used to choose features). Without it, 5-fold
      cross-validation on FIT, by citation: a development estimate, not a held-out one.
      -> the plain table on stdout; the weights in pipeline/linker_eval/calibration_model.json

Standard library only. Features (all one-hot or small counts):
  options     readings considered (1, 2, 3+)
  context     none / same line / other line (linker_confidence.features)
  rewritten   the parts finally used differ from the parts first read
  title       the matched title is the book's canonical title (exact) or another
  class:X     each resolved part class present (RawRefPart, RangedRawRefParts, TermContext, ...)
  dropped     parts first read that are not among the resolved parts (0, 1, 2+)
  named       NAMED parts resolved (0, 1, 2+)
  numbers     NUMBERED parts resolved (0, 1, 2, 3+)
  commentary  the answer is a commentary (" on " in the reference)
  range       the answer is a range
  multiple    more than one reference in the answer
"""
import collections
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from linker_confidence import features as base_features, GOOD  # noqa: E402

OUT = os.path.join(HERE, "linker_eval")
BANDS = (0.0, 0.5, 0.8, 0.9, 0.95, 0.98, 0.99, 1.0001)


def _bucket(n, top):
    return str(n) if n < top else f"{top}+"


def features(r):
    f = base_features(r)
    d = (r.get("linker_debug") or [{}])[0] or {}
    ref = (r.get("linker_ref") or [""])[0]
    orig = [s.lower() for s in d.get("orig_part_strs") or []]
    resolved = {s.lower() for s in d.get("resolved_part_strs") or []}
    types = d.get("resolved_part_types") or []
    out = {"bias": 1.0,
           "options=" + f["options"]: 1.0, "context=" + f["context"]: 1.0,
           "rewritten=" + f["rewritten"]: 1.0, "title=" + f["title"]: 1.0,
           "dropped=" + _bucket(sum(1 for s in orig if s not in resolved), 2): 1.0,
           "named=" + _bucket(types.count("NAMED"), 2): 1.0,
           "numbers=" + _bucket(types.count("NUMBERED"), 3): 1.0}
    for c in set(d.get("resolved_part_classes") or []):
        out["class:" + c] = 1.0
    if " on " in ref:
        out["commentary"] = 1.0
    if "-" in ref:
        out["range"] = 1.0
    if len(r.get("linker_ref") or []) > 1:
        out["multiple"] = 1.0
    return out


def load(name):
    path = name if os.path.isabs(name) or os.path.exists(name) else os.path.join(OUT, name)
    rows = json.load(open(path, encoding="utf-8"))
    seen, out = set(), []
    for r in rows:
        raw = r["raw"].replace("\n", " ")
        # one row per citation: the same citation answered once, counted once
        if raw in seen or not r.get("linker_ref") or r.get("linker_outcome") in (None, "crashed", "unresolved"):
            continue
        seen.add(raw)
        out.append((raw, features(r), 1 if r["linker_outcome"] in GOOD else 0, bool(r.get("clean"))))
    return out


def fit(data, l2=1.0, iters=5000, rate=4.0):
    """Logistic regression (L2 on all but the bias) by full-batch gradient descent. The answers
    share few distinct feature sets, so it runs over those, weighted by their counts."""
    groups = collections.defaultdict(lambda: [0, 0])      # features -> [answers, right]
    for _, x, y, _ in data:
        g = groups[tuple(sorted(x.items()))]
        g[0] += 1
        g[1] += y
    keys = sorted({k for x in groups for k, _ in x})
    w = dict.fromkeys(keys, 0.0)
    n = len(data)
    for _ in range(iters):
        g = dict.fromkeys(keys, 0.0)
        for x, (m, right) in groups.items():
            p = predict(w, dict(x))
            for k, v in x:
                g[k] += (m * p - right) * v
        for k in keys:
            reg = 0.0 if k == "bias" else l2 * w[k]
            w[k] -= rate * (g[k] + reg) / n
    return w


def predict(w, x):
    z = sum(w.get(k, 0.0) * v for k, v in x.items())
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def table(scored):
    """scored: [(p, y, clean)]. The plain table's lines."""
    lines = [f"{'confidence':>12} {'answers':>8} {'right':>7} {'wrong':>6} {'mean p':>7} {'right %':>8}"]
    for lo, hi in zip(BANDS, BANDS[1:]):
        b = [(p, y) for p, y, _ in scored if lo <= p < hi]
        if not b:
            continue
        right = sum(y for _, y in b)
        lines.append(f"{lo:>5.2f}-{min(hi, 1):<6.2f} {len(b):>8} {right:>7} {len(b) - right:>6} "
                     f"{sum(p for p, _ in b) / len(b):>7.3f} {100 * right / len(b):>7.1f}%")
    n = len(scored)
    brier = sum((p - y) ** 2 for p, y, _ in scored) / n
    base = sum(y for _, y, _ in scored) / n
    lines.append(f"{n} answers, {100 * base:.1f}% right; Brier {brier:.4f} (always {base:.3f}: "
                 f"{sum((base - y) ** 2 for _, y, _ in scored) / n:.4f})")
    lines.append("keep answers at or above a threshold:")
    total_wrong = sum(1 - y for _, y, _ in scored)
    for t in (0.5, 0.8, 0.9, 0.95, 0.98):
        kept = [(p, y) for p, y, _ in scored if p >= t]
        wrong = sum(1 - y for _, y in kept)
        lines.append(f"  >= {t:.2f}: keeps {len(kept)} ({100 * len(kept) / n:.1f}%), wrong among them "
                     f"{wrong} ({100 * wrong / max(1, len(kept)):.2f}%), wrong left out "
                     f"{total_wrong - wrong} of {total_wrong}")
    return lines


def _fold(raw, k=5):
    return int(hashlib.md5(raw.encode()).hexdigest(), 16) % k


def main(argv):
    if not argv or len(argv) > 2:
        print(__doc__)
        return 2
    data = load(argv[0])
    if len(argv) == 2:
        w = fit(data)
        check = load(argv[1])
        scored = [(predict(w, x), y, c) for _, x, y, c in check]
        head = f"fit on {argv[0]} ({len(data)} linked answers), checked on {argv[1]} (held out)"
    else:
        scored = []
        for k in range(5):
            w = fit([d for d in data if _fold(d[0]) != k])
            scored += [(predict(w, x), y, c) for raw, x, y, c in data if _fold(raw) == k]
        w = fit(data)
        head = f"{argv[0]}: 5-fold cross-validation by citation ({len(data)} linked answers; development, not held out)"
    print(head)
    print("\n".join(table(scored)))
    for part, flag in (("in Sefaria's own form (clean)", True), ("not (mangled)", False)):
        sub = [s for s in scored if s[2] == flag]
        if sub:
            r = sum(y for _, y, _ in sub)
            print(f"  {part}: {len(sub)} answers, {100 * r / len(sub):.1f}% right, mean confidence "
                  f"{sum(p for p, _, _ in sub) / len(sub):.3f}")
    path = os.path.join(OUT, "calibration_model.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"fit_on": argv[0], "weights": dict(sorted(w.items(), key=lambda kv: -abs(kv[1])))}, f, indent=1)
    print("weights, largest first: " + ", ".join(f"{k} {v:+.2f}" for k, v in
                                                 sorted(w.items(), key=lambda kv: -abs(kv[1]))[:12]))
    print(f"-> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

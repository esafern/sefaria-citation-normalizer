#!/usr/bin/env python3
"""citenorm as a careful client of Sefaria's linker (direction step 2; the owner, 2026-12-24).

Takes find-refs answers already fetched (pipeline/linker_eval/<run>/dev_alone.json or holdout.json,
each row scored by linker_eval.py) and asks: which of them would citenorm's own checks accept? A
linker answer is accepted only when
  1. one reading: one reference, one option considered (two readings were right 27.9% of the time);
  2. no context: the linker didn't fill in a work from elsewhere (context_type set);
  3. guess: resolve._guess_reason finds nothing filled in the citation never said (a Talmud side,
     a Shulchan Arukh section, a part, a verse read as the work's own number);
  4. words: for some spelling citenorm proposes for the citation (rules.candidates, the citation
     itself first), resolve._guard_reason finds no distinctive word dropped from the title, none
     added: the check citenorm puts on Sefaria's title suggestions, on its own spellings (so
     "Hil Teshuvah 3" is compared as "Mishneh Torah, Repentance 3", "BM 85a" as "Bava Metzia 85a").
     Against the raw text alone it refused 1,565 good answers of 4,304 (mangled, development):
     translations and abbreviations;
  5. structure: resolve._structure_reason finds text there, a daf where a daf was cited, the part
     named. It needs Sefaria's /api/shape and raw index per work: read from the API memo only
     (CITENORM_API_MEMO, default pipeline/web_pairs_raw/api_memo.json), never the network; a work
     the memo doesn't hold is counted "not checked" and the answer is kept.
Each check is reported on its own (what it refused, and how those answers scored) and together.
Then "citenorm, else the linker": citenorm's answer, and the accepted linker answer where citenorm
left the citation unlinked; and that fallback kept only above a calibrated confidence (option 2:
linker_calibrate.py's model, pipeline/linker_eval/calibration_model.json, fit on
2026-12-22/dev_alone.json - so on that file the confidence is in-sample, and only the held-out
run says what it is worth).

Offline. Writes nothing but its report to stdout.

  python3 pipeline/linker_client.py 2026-12-22/dev_alone.json        # development
  python3 pipeline/linker_client.py 2026-12-22/holdout.json          # held out: once, counts only

The held-out rows hold no citenorm answer; first (networked, polite, cached per code version):
  python3 pipeline/linker_client.py citenorm 2026-12-22/holdout.json
resolves each citation with the current code and scores it as linker_eval scores the linker
(benchmark.classify, web_pairs._layer_noise), writing <file>.citenorm.<fingerprint>.json beside
it; the measurement then reads citenorm's outcomes from there.
"""
import collections
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("CITENORM_API_MEMO", os.path.join(HERE, "web_pairs_raw", "api_memo.json"))
from citenorm import resolve as R  # noqa: E402
sys.path.insert(0, HERE)
from linker_calibrate import features as cal_features, predict  # noqa: E402

CUTOFFS = (0.98, 0.99)

OUT = os.path.join(HERE, "linker_eval")
GOOD = ("correct", "coarser", "finer")
CHECKS = ("one reading", "no context", "guess", "words", "structure")


class _MemoMiss(Exception):
    pass


def _no_network(req, timeout):
    raise _MemoMiss(getattr(req, "full_url", req))


def _memo_only():
    """From here on the structure check reads the memo only; a miss raises (never the network)."""
    R._urlopen = _no_network
    R._POLITE.set(0)


def _citenorm_path(path):
    from citenorm import code_fingerprint
    return path[:-len(".json")] + f".citenorm.{code_fingerprint()}.json"


def score_citenorm(path):
    """Resolve each citation of `path` with the current code; {raw: outcome} beside it. Networked."""
    from citenorm import code_fingerprint
    from benchmark import classify
    from web_pairs import _layer_noise
    from sefaria_pairs import _SUPER
    # as holdout.py evaluate() asks: its own memo and its cache for this code (so the two agree)
    os.environ["CITENORM_API_MEMO"] = os.path.join(HERE, "holdout", "api_memo.json")
    R._API_MEMO = None
    rows = tally(json.load(open(path, encoding="utf-8")))
    cache = R.Cache(os.path.join(HERE, "holdout", f"resolve_cache.{code_fingerprint()}.json"))
    out = {}
    for i, r in enumerate(rows, 1):
        raw = r["raw"].replace("\n", " ")
        try:
            url = R.resolve(raw.translate(_SUPER), cache=cache, polite=0.3)
        except R.ResolverUnavailable as e:
            cache.save()
            R.save_api_memo()
            sys.exit(f"Sefaria didn't answer at {raw!r} ({e}); answers so far are cached: run again")
        k = "unresolved" if not url else classify(url, r["sefaria_ref"])
        if k == "WRONG" and _layer_noise(raw, url, r["sefaria_ref"]):
            k = "label_noise"
        out[raw] = {"ours": url, "outcome": k}
        if i % 50 == 0:
            cache.save()
            R.save_api_memo()
            print(f"  {i}/{len(rows)}", flush=True)
    cache.save()
    R.save_api_memo()
    dest = _citenorm_path(path)
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"{len(out)} citations -> {os.path.relpath(dest, HERE)}")
    return 0



def ref_url(ref):
    """'Shulchan Arukh, Orach Chayim 100:1' -> https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.100.1"""
    m = re.match(r"^(.*?)\s+(\d[0-9ab:\-.]*)$", ref.strip())
    title, nums = (m.group(1), m.group(2)) if m else (ref.strip(), "")
    path = urllib.parse.quote(title.replace(" ", "_"), safe=",_'()")
    return R.BASE + "/" + path + ("." + nums.replace(":", ".") if nums else "")


def head(citation):
    """The citation's words before its numbers, as citenorm compares titles ("Kaf Hachaim Palagi")."""
    return re.split(r"\s+\(?\d", citation.strip(), maxsplit=1)[0].strip(" ,(")


def checks(raw, refs, debug):
    """{check: reason or None} for one linker answer (refs non-empty). "structure" may be
    "not checked" (the memo lacks the work)."""
    out = dict.fromkeys(CHECKS)
    if len(refs) != 1 or len(debug or []) > 1:
        out["one reading"] = f"{len(refs)} references, {len(debug or [])} readings"
    if any(d.get("context_type") for d in (debug or [])):
        out["no context"] = "context: " + ", ".join(sorted({d["context_type"] for d in debug if d.get("context_type")}))
    url = ref_url(refs[0])
    out["guess"] = R._guess_reason(raw, url)
    title = re.match(r"^(.*?)(?:\s+\d[0-9ab:\-.]*)?$", refs[0].strip()).group(1)
    first = None
    for cand in [raw] + [c for c in R.rules.candidates(raw) if c != raw]:
        why = R._guard_reason(head(cand), title)
        if why is None:
            first = None
            break
        first = first or why
    out["words"] = first
    try:
        out["structure"] = R._structure_reason(raw, url, polite=0)
    except (R.ResolverUnavailable, _MemoMiss):
        out["structure"] = "not checked"
    return out


def tally(rows):
    """One row per citation (the same citation counted once), scored by linker_eval."""
    seen, out = set(), []
    for r in rows:
        raw = r["raw"].replace("\n", " ")
        if raw in seen:
            continue
        seen.add(raw)
        out.append(r)
    return out


def bucket(outcome):
    return "good" if outcome in GOOD else outcome or "unresolved"


def main(argv):
    if argv[:1] == ["citenorm"] and len(argv) == 2:
        p = argv[1] if os.path.exists(argv[1]) else os.path.join(OUT, argv[1])
        return score_citenorm(p)
    if len(argv) != 1:
        sys.exit(__doc__)
    _memo_only()
    path = argv[0] if os.path.exists(argv[0]) else os.path.join(OUT, argv[0])
    rows = tally(json.load(open(path, encoding="utf-8")))
    if any("outcome" not in r for r in rows):
        side = _citenorm_path(path)
        if not os.path.exists(side):
            sys.exit(f"no citenorm answers in {path}: run  python3 pipeline/linker_client.py citenorm {argv[0]}")
        ours = json.load(open(side, encoding="utf-8"))
        for r in rows:
            r.update(ours[r["raw"].replace("\n", " ")])
        print(f"citenorm's answers from {os.path.relpath(side, HERE)}")
    held_out = "holdout" in os.path.basename(path)
    model = json.load(open(os.path.join(OUT, "calibration_model.json"), encoding="utf-8"))
    weights = model["weights"]
    print(f"confidence model fit on {model['fit_on']}"
          + (" (this file: in-sample)" if model["fit_on"] in path else ""))
    print(f"{os.path.relpath(path, HERE)}: {len(rows)} citations"
          + (" (HELD OUT: counts only, never debug on it)" if held_out else ""))
    for part in ("mangled", "clean"):
        sub = [r for r in rows if bool(r.get("clean")) == (part == "clean")]
        raw_t = collections.Counter(bucket(r.get("linker_outcome")) for r in sub)
        acc_t, refused_by = collections.Counter(), {c: collections.Counter() for c in CHECKS}
        alone = {c: collections.Counter() for c in CHECKS}       # refused by this check and no other
        unchecked = 0
        both, nowords, both_nowords = collections.Counter(), collections.Counter(), collections.Counter()
        both_conf = {c: collections.Counter() for c in CUTOFFS}
        for r in sub:
            refs = r.get("linker_ref") or []
            o = bucket(r.get("linker_outcome"))
            if not refs or o in ("crashed", "unresolved"):
                acc_t[o if o in ("crashed",) else "unresolved"] += 1
                nowords["unresolved"] += 1
                accepted = accepted_nw = None
            else:
                why = checks(r["raw"].replace("\n", " "), refs, r.get("linker_debug"))
                unchecked += why["structure"] == "not checked"
                failed = [c for c in CHECKS if why[c] and why[c] != "not checked"]
                for c in failed:
                    refused_by[c][o] += 1
                if len(failed) == 1:
                    alone[failed[0]][o] += 1
                accepted = o if not failed else None
                accepted_nw = o if not [c for c in failed if c != "words"] else None
                acc_t[accepted or "refused"] += 1
                nowords[accepted_nw or "refused"] += 1
            # citenorm, else the accepted linker answer
            ours = bucket(r.get("outcome"))
            both[ours if ours != "unresolved" else (accepted or "unresolved")] += 1
            both_nowords[ours if ours != "unresolved" else (accepted_nw or "unresolved")] += 1
            p = predict(weights, cal_features(r)) if accepted_nw else 0.0
            for c in CUTOFFS:
                both_conf[c][ours if ours != "unresolved" else (accepted_nw if p >= c else "unresolved")] += 1
        n = len(sub)

        def line(name, t):
            good, wrong = t["good"], t["WRONG"]
            linked = good + wrong + t["label_noise"]
            return (f"  {name:28} good {good:5} ({100 * good / max(n, 1):4.1f}%)  WRONG {wrong:4} "
                    f"({100 * wrong / max(linked, 1):.2f}% of linked)  label noise {t['label_noise']:4}  "
                    f"unlinked {n - linked:5}")
        print(f"\n{part}, n={n}")
        print(line("linker as it answers", raw_t))
        print(line("linker, all checks", acc_t))
        print(line("linker, all checks but words", nowords))
        print(line("citenorm alone", collections.Counter(bucket(r.get('outcome')) for r in sub)))
        print(line("citenorm, else linker (all)", both))
        print(line("citenorm, else (but words)", both_nowords))
        for c in CUTOFFS:
            print(line(f"  ... and confidence >= {c}", both_conf[c]))
        print(f"  structure not checked (work not in the memo): {unchecked} answers, kept")
        print("  refused by each check (all its refusals | refused by it alone):")
        for c in CHECKS:
            a, b = refused_by[c], alone[c]
            print(f"    {c:12} {sum(a.values()):5}: good {a['good']:5}, WRONG {a['WRONG']:4}, noise {a['label_noise']:4}"
                  f"   | alone {sum(b.values()):5}: good {b['good']:5}, WRONG {b['WRONG']:4}, noise {b['label_noise']:4}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

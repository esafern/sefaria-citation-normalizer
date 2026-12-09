#!/usr/bin/env python3
"""Which rules earn their keep, and do they hold up on data never developed on?

Replays the resolver on a scored set, offline, from Sefaria's answers kept in an API memo (a
question not in the memo counts as "unavailable"), and attributes every answer:

  path      where the link came from: the citation as written; a rewrite by one of the
            candidate rules in citenorm/rules.py (named by the comment above the rule); a
            suggestion from Sefaria (/api/name); the title list; a numbered part
  refusal   each final refusal (_guess_reason, _structure_reason, the Hilchot check) with
            the answer it refused, scored against the label: WRONG prevented vs links lost

Attribution is not marginal value: if one rule were removed, a later candidate might still
find the same answer. A rule's count is the answers it found first.

  python3 pipeline/rule_value.py dev        # the 19,227 development web pairs
  python3 pipeline/rule_value.py holdout    # the held-out set (aggregates only; no failures shown)
  python3 pipeline/rule_value.py both       # both, side by side -> pipeline/rule_value/*.json

Run `holdout.py eval` on the current code first, so the held-out memo has its answers.
"""
import collections
import json
import os
import re
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]
OUT = os.path.join(HERE, "rule_value")

from citenorm import resolve as R  # noqa: E402
import citenorm.rules as RULES  # noqa: E402

# --------------------------------------------------------------------------
# rules.candidates, traced: record which line of candidates() first added each candidate
_PROV = {}


def _traced_rules():
    path = RULES.__file__
    src = open(path, encoding="utf-8").read()
    reps = [
        ("def candidates(citation):\n",
         "def candidates(citation):\n    global _DEPTH\n    _DEPTH += 1\n    _orig = citation\n    _prov = {}\n"),
        ("        if s and s not in seen:\n            seen.add(s)\n            out.append(s)\n",
         "        if s and s not in seen:\n            seen.add(s)\n            out.append(s)\n"
         "            _f = sys._getframe(1)\n"
         "            _prov[s] = (sys._getframe(2) if _f.f_code.co_name == '_also' else _f).f_lineno\n"),
        ("    return _specific_first(out)\n",
         "    _DEPTH -= 1\n    if _DEPTH == 0:\n        _PROV[_orig.strip()] = _prov\n    return _specific_first(out)\n"),
    ]
    for a, b in reps:
        assert src.count(a) == 1, a
        src = src.replace(a, b)
    mod = types.ModuleType("citenorm.rules_traced")
    mod.__package__ = "citenorm"
    mod.__file__ = path
    mod.__dict__.update({"_PROV": _PROV, "_DEPTH": 0, "sys": sys})
    exec(compile(src, path, "exec"), mod.__dict__)
    return mod, src


def _line_names(src):
    """line number in the traced source -> the name of the rule it belongs to (the comment above it)"""
    lines = src.split("\n")
    start = next(i for i, l in enumerate(lines) if l.startswith("def candidates("))
    names, cur = {}, "start"
    i = start
    while i < len(lines) and not (i > start and lines[i].startswith("def ")):
        l = lines[i]
        m = re.match(r"^ {4}# (?!---)(.+)$", l)          # a rule's own comment, not a section header
        if m and not (i > 0 and re.match(r"^ {4}# (?!---)", lines[i - 1])):
            cur = m.group(1).strip().rstrip(":")[:70]
        names[i + 1] = cur
        i += 1
    first_add = next(i + 1 for i in range(start, len(lines)) if lines[i].strip() == "add(citation)")
    names[first_add] = "AS WRITTEN"
    return names


# --------------------------------------------------------------------------
class NotInMemo(Exception):
    pass


def _offline(memo_path):
    memo = json.load(open(memo_path, encoding="utf-8"))

    def get_json(path, timeout=15):
        if path.startswith("/api/index/titles"):
            return json.load(open(R._titles_path(), encoding="utf-8"))
        if path in memo:
            return json.loads(json.dumps(memo[path]))
        raise NotInMemo(path)

    def has_text(url, polite=0.2):
        ref = __import__("urllib.parse").parse.unquote(url.split("sefaria.org/", 1)[-1]).split("?", 1)[0]
        key = ("/api/v3/texts/" + __import__("urllib.parse").parse.quote(ref, safe=",_'.:-")
               + "?return_format=text_only#has_text")
        if key in memo:
            return memo[key]
        raise R.ResolverUnavailable("not in memo: " + key)

    R._get_json = get_json
    R._has_text = has_text
    R._sefaria_up = lambda: True
    R._API_MEMO = None
    os.environ.pop("CITENORM_API_MEMO", None)


def _rejected_url(text):
    m = re.match(r"^(.+?): rejected, ", text)
    if not m or " suggested " in text[:60] or text.startswith("'"):
        return None
    return R.BASE + "/" + m.group(1).replace(" ", "_")


def attribute(rows, score, names):
    """rows: dicts with 'raw' (+ label fields score() reads). Returns per-row records."""
    out = []
    for r in rows:
        raw = r["raw"]
        e = R.explain(raw, polite=0)
        rec = {"clean": r.get("clean"), "source": r.get("source"), "outcome": None, "path": None,
               "refusal": None, "refused_outcome": None, "suggestion_refusals": []}
        if e["outcome"] == "unavailable":
            rec["outcome"] = "unavailable"
            out.append(rec)
            continue
        rec["outcome"] = score(r, e["url"]) if e["url"] else "unresolved"
        prov = _PROV.get(raw.strip(), {})
        last_match = None
        for st in e["steps"]:
            if st["step"] == "matched":
                last_match = st
            elif st["step"] == "rejected" and "suggestion" in st:
                rec["suggestion_refusals"].append(
                    re.sub(r"(?:'[^']*'|\"[^\"]*\")(?:, (?:'[^']*'|\"[^\"]*\"))*|\d+", "_",
                           st.get("reason", ""))[:60])
        if last_match:
            via = last_match.get("via")
            if via == "spelling":
                line = prov.get(last_match.get("candidate"))
                rec["path"] = "rule: " + names.get(line, f"line {line}") if names.get(line) != "AS WRITTEN" else "as written"
            else:
                rec["path"] = via
        if not e["url"]:
            rej = [st for st in e["steps"] if st["step"] == "rejected" and "suggestion" not in st]
            if rej and last_match and e["steps"].index(rej[-1]) > e["steps"].index(last_match):
                reason = rej[-1].get("reason", "")
                rec["refusal"] = re.sub(r"\s*\(.*?\)| at \S+.*$", "", reason).strip()[:80]
                u = _rejected_url(rej[-1]["text"])
                rec["refused_outcome"] = score(r, u) if u else None
        out.append(rec)
    return out


def _web_score(r, url):
    from benchmark import classify
    from web_pairs import _layer_noise
    k = classify(url, r["sefaria_ref"])
    if k == "WRONG" and _layer_noise(r["raw"], url, r["sefaria_ref"]):
        k = "label_noise"
    return k


def _sef_score_fn():
    from benchmark import classify
    from web_pairs import _layer_noise
    from sefaria_pairs import canonical_ref, _titles
    titles = _titles()

    def score(r, url):
        label = canonical_ref(r["sefaria_ref"], titles)
        k = classify(url, label)
        if k == "WRONG" and _layer_noise(r["raw"], url, label):
            k = "label_noise"
        return k
    return score


def run(which):
    R.rules, src = _traced_rules()
    names = _line_names(src)
    if which == "dev":
        _offline(os.path.join(HERE, "web_pairs_raw", "api_memo.json"))
        rows = json.load(open(os.path.join(HERE, "web_pairs_raw", "web_pairs_full.json"), encoding="utf-8"))["pairs"]
        recs = attribute(rows, _web_score, names)
        for x in recs:
            x["set"] = "dev web " + ("clean" if x["clean"] else "mangled")
    else:
        _offline(os.path.join(HERE, "holdout", "api_memo.json"))
        from sefaria_pairs import _SUPER
        web = json.load(open(os.path.join(HERE, "holdout", "web.json"), encoding="utf-8"))
        recs = attribute(web, _web_score, names)
        for x in recs:
            x["set"] = "held-out web " + ("clean" if x["clean"] else "mangled")
        sef = json.load(open(os.path.join(HERE, "holdout", "sefaria_sample.json"), encoding="utf-8"))
        for r in sef:
            r["raw"] = r["raw"].translate(_SUPER)
        srecs = attribute(sef, _sef_score_fn(), names)
        for x in srecs:
            x["set"] = "held-out " + (x["source"] or "sefaria")
        recs += srecs
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"{which}.{__import__('citenorm').code_fingerprint()}.json"), "w",
              encoding="utf-8") as f:
        json.dump(recs, f)
    return recs


GOOD = ("correct", "coarser", "finer")


def table(recs):
    sets = sorted({x["set"] for x in recs})
    print("\nOutcomes by set:")
    for s in sets:
        c = collections.Counter(x["outcome"] for x in recs if x["set"] == s)
        print(f"  {s:26} n={sum(c.values()):6}  " + ", ".join(f"{k} {c[k]}" for k in
              ("correct", "coarser", "finer", "label_noise", "WRONG", "unresolved", "unavailable") if c[k]))
    print("\nPaths (links found first by each): good (correct+coarser+finer) / WRONG per set")
    paths = collections.Counter(x["path"] for x in recs if x["path"] and x["outcome"] in GOOD + ("WRONG",))
    for p, _ in paths.most_common():
        cells = []
        for s in sets:
            sub = [x for x in recs if x["set"] == s and x["path"] == p]
            g = sum(x["outcome"] in GOOD for x in sub)
            w = sum(x["outcome"] == "WRONG" for x in sub)
            cells.append(f"{g:5}/{w:<3}")
        print(f"  {p[:62]:62} " + " ".join(cells))
    print("  sets: " + " | ".join(sets))
    print("\nFinal refusals: WRONG prevented / good lost (label noise, unresolved-by-label aside)")
    refs = collections.Counter(x["refusal"] for x in recs if x["refusal"])
    for p, _ in refs.most_common():
        cells = []
        for s in sets:
            sub = [x for x in recs if x["set"] == s and x["refusal"] == p]
            w = sum(x["refused_outcome"] == "WRONG" for x in sub)
            g = sum(x["refused_outcome"] in GOOD for x in sub)
            cells.append(f"{w:5}/{g:<3}")
        print(f"  {p[:62]:62} " + " ".join(cells))
    print("\nSuggestion refusals (no counterfactual: the suggestion wasn't resolved), count per set:")
    sr = collections.Counter(r for x in recs for r in set(x["suggestion_refusals"]))
    for p, _ in sr.most_common(15):
        cells = [str(sum(p in x["suggestion_refusals"] for x in recs if x["set"] == s)).rjust(6) for s in sets]
        print(f"  {p[:62]:62} " + " ".join(cells))


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    if which in ("dev", "holdout"):
        table(run(which))
    elif which == "both":
        fp = __import__("citenorm").code_fingerprint()
        recs = []
        for w in ("dev", "holdout"):
            p = os.path.join(OUT, f"{w}.{fp}.json")
            recs += json.load(open(p, encoding="utf-8")) if os.path.exists(p) else run(w)
        table(recs)
    else:
        print(__doc__)

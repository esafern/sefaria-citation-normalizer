"""The opt-in fallback to Sefaria's linker (find-refs), for citations citenorm leaves unlinked.

The owner's decision, 2026-12-24: offered as a setting, off by default, at a calibrated confidence
of 0.99. With it, citenorm gives up "unlinked, never mislinked" at a measured rate
(docs/EVALUATION.md, "citenorm as a careful client of the linker"): on development, +115 good
links and +5 WRONG (the confidence is in-sample there); held out, +6 and none (a small sample).

How an answer is taken. The citation is sent alone (find-refs?debug=1: alone, so no context can
come from another line), and the linker's linked span is accepted only when
  1. one reading: one reference, one option considered;
  2. no context: the linker filled in nothing from elsewhere;
  3. guess: resolve._guess_reason finds nothing filled in the citation never said;
  4. structure: resolve._structure_reason finds text there, a daf where a daf was cited, the
     part named;
  5. one citation: the linker linked one span, not two ("Berakhot 54a , Berakhot 61b" gave the
     first and dropped the second; audit 2026-12-27);
  6. nothing left out: the text outside the span names no commentator the answer lacks ("Rashi
     explains in Berakhot 5a" -> Berakhot 5a at 0.992 dropped Rashi; audit 2026-12-27). A
     commentator is a word that begins a commentary's title on Sefaria ("Rashi on ..."), or one
     of a few names writers use (Maharsha, Shach, Taz, ...); the Rambam may name his own
     Mishneh Torah;
  7. confidence: the calibrated model (linker_model.json, fit on the 2026-12-22 development run
     by pipeline/linker_calibrate.py) gives at least the cutoff.
citenorm's title-words check is not applied: on linker answers it refused mostly Sefaria's own
alternate titles and conventions (the measurement's "all but words" row).

The answer is cached (in the resolver's cache, under a key of its own) as the linker's reading with
each check's verdict and the confidence, so another cutoff, or --offline, needs no new request.
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import resolve as R

DEFAULT_CUTOFF = 0.99
CHECKS = ("one reading", "no context", "guess", "structure", "one citation", "nothing left out")
# names writers give commentators whose Sefaria titles begin otherwise
_NICKNAMES = {"maharsha", "shach", "taz", "netziv", "gra", "chida", "meiri", "rosh", "ran", "rif",
              "rashba", "ritva", "maharal", "raavad", "rabad", "tosfos", "tosafos", "tosfot",
              "tosafot", "rashi", "ramban", "rambam", "radak", "sforno", "seforno", "malbim",
              "maimonides", "nachmanides", "onkelos", "targum", "bartenura", "rashbam"}
# words that begin a commentary's title but are not a name ("Commentary on ...")
_NOT_NAMES = {"commentary", "commentaries", "notes", "explanation", "english", "introduction",
              "glosses", "footnotes", "torah", "mishnah", "talmud", "halakhah", "midrash",
              "sefer", "the", "new", "translation", "sources", "summary", "talks", "publishers",
              "essay", "brief", "corrections", "variants", "annotations", "treatise", "peirush",
              "perush", "rabbi", "david", "jacob", "yaakov", "yitzchak", "teshuvah", "ish", "har",
              "yam", "kos", "ohel", "sela", "peh", "migdal", "mikdash", "binah", "ezer", "hon",
              "kiryat", "chok", "rishon", "simchat", "mekor", "safa", "naftali", "barukh", "immanuel",
              "boaz", "alon", "bein", "tumat", "mishmeret"}
_COMMENTATORS = None
_AUTHOR_OF = {"rambam": "mishneh torah", "maimonides": "mishneh torah"}


def _commentators():
    """Word keys that name a commentator: the first word of Sefaria's "X on Y" titles that
    begins no title of a work of its own ("Shabbat", "Mishneh", "Rabbi" are out), and
    _NICKNAMES."""
    global _COMMENTATORS
    if _COMMENTATORS is None:
        firsts, works = set(), set()
        for t in R._load_titles():
            head = t.split(" on ", 1)[0] if " on " in t else None
            ws = R._distinctive(R._split_words(head if head is not None else t))
            if ws:
                (firsts if head is not None else works).add(ws[0])
        _COMMENTATORS = {k for k in firsts - works if k not in _NOT_NAMES and len(k) >= 3}
        _COMMENTATORS |= {R._word_key(w) for w in _NICKNAMES}
    return _COMMENTATORS


def left_out(citation, span, ref):
    """The commentator the citation names outside the linker's span and the answer lacks, or None."""
    s, e = span.get("startChar"), span.get("endChar")
    if isinstance(s, int) and isinstance(e, int) and 0 <= s <= e <= len(citation):
        outside = citation[:s] + " " + citation[e:]
    else:
        outside = citation.replace(span.get("text") or "", " ", 1)
    outside = re.sub(r"(?<=[A-Za-z])['\u2019]s\b", "", outside)       # Rashi's -> Rashi
    have = R._distinctive(R._split_words(ref))
    names = _commentators()
    for w in R._split_words(outside.replace('"', "")):
        k = R._word_key(w)
        if not k or k not in names or R._matches_any(k, have):
            continue
        if _AUTHOR_OF.get(k) and ref.lower().startswith(_AUTHOR_OF[k]):
            continue
        return w
    return None
_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linker_model.json")
_MODEL = None
# find-refs answers through /api/async: the seconds between polls (about 50 s in all)
_POLLS = (1, 1, 2, 2, 3, 3, 4, 5, 6, 8, 8, 8)
CACHE_PREFIX = "\u0000linker\u0000"


def cutoff_of(setting):
    """The cutoff a linker_fallback setting asks for: None (off), or a number in (0, 1]."""
    if setting is None or setting is False:
        return None
    if setting is True:
        return DEFAULT_CUTOFF
    c = float(setting)
    if not 0 < c <= 1:
        raise ValueError("linker_fallback: a confidence cutoff between 0 and 1 (e.g. 0.99), or True")
    return c


def _model():
    global _MODEL
    if _MODEL is None:
        with open(_MODEL_PATH, encoding="utf-8") as f:
            _MODEL = json.load(f)["weights"]
    return _MODEL


# --- the model's features: the one copy (pipeline/linker_calibrate.py and linker_confidence.py
# read these, so what was measured is what runs) -------------------------------------------------

def base_features(raw, refs, debug):
    """The confidence table's groups (pipeline/linker_confidence.py)."""
    d = debug or []
    o = d[0] if d else {}
    ctx = [x for x in d if x.get("context_type")]
    if not ctx:
        context = "none"
    else:
        cref = (ctx[0].get("context_ref") or "").split(" ")[0].lower()
        context = "same line" if cref and cref in raw.lower() else "other line"
    title = (o.get("resolved_part_strs") or [""])[0]
    book = (refs or [""])[0]
    exact = bool(title) and book.lower().startswith(title.lower())
    n = len(d)
    return {
        "options": "1" if n <= 1 else ("2" if n == 2 else "3+"),
        "context": context,
        "rewritten": "yes" if o.get("orig_part_strs") != o.get("final_part_strs") else "no",
        "parts": "+".join(sorted(set(o.get("resolved_part_classes") or []))) or "-",
        "title": "exact" if exact else "other",
    }


def _bucket(n, top):
    return str(n) if n < top else f"{top}+"


def features(raw, refs, debug):
    """The calibrated model's features, from what find-refs answers (pipeline/linker_calibrate.py)."""
    f = base_features(raw, refs, debug)
    d = (debug or [{}])[0] or {}
    ref = (refs or [""])[0]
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
    if len(refs or []) > 1:
        out["multiple"] = 1.0
    return out


def predict(weights, x):
    import math
    z = sum(weights.get(k, 0.0) * v for k, v in x.items())
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def confidence(raw, refs, debug):
    return predict(_model(), features(raw, refs, debug))


def ref_url(ref):
    """'Shulchan Arukh, Orach Chayim 100:1' -> https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.100.1"""
    m = re.match(r"^(.*?)\s+(\d[0-9ab:\-.]*)$", ref.strip())
    title, nums = (m.group(1), m.group(2)) if m else (ref.strip(), "")
    path = urllib.parse.quote(title.replace(" ", "_"), safe=",_'()")
    return R.BASE + "/" + path + ("." + nums.replace(":", ".") if nums else "")


# --- asking the linker ------------------------------------------------------------------------

def _post_json(path, body, timeout=30):
    req = urllib.request.Request(R.BASE + path, data=json.dumps(body).encode(),
                                 headers={"User-Agent": R.USER_AGENT, "Content-Type": "application/json"})
    return json.loads(R._urlopen(req, timeout=timeout))


def find_refs(text):
    """find-refs?debug=1 for `text` alone: [(span, debug readings)] for its citation spans. Every
    request is paced (resolve._urlopen); any failure, or no answer in about 50 s, raises
    ResolverUnavailable, and nothing is kept."""
    try:
        task = _post_json("/api/find-refs?debug=1", {"text": {"title": "", "body": text}})
        tid = task["task_id"]
        for wait in _POLLS:
            time.sleep(wait)
            req = urllib.request.Request(R.BASE + "/api/async/" + urllib.parse.quote(tid),
                                         headers={"User-Agent": R.USER_AGENT})
            d = json.loads(R._urlopen(req, timeout=30))
            if d.get("ready"):
                res = d.get("result")
                if isinstance(res, str):
                    res = json.loads(res)
                body = res.get("body", res) if isinstance(res, dict) else {}
                results = (body.get("results") if isinstance(body, dict) else None) or []
                dbg = (body.get("debugData") if isinstance(body, dict) else None) or []
                pairs = list(zip(results, dbg + [None] * (len(results) - len(dbg))))
                return [(r, g) for r, g in pairs if r.get("type") in (None, "citation")]
    except R.ResolverUnavailable:
        raise
    except Exception as e:
        raise R.ResolverUnavailable(f"find-refs: {e}") from e
    raise R.ResolverUnavailable(f"find-refs gave no answer in {sum(_POLLS)} s")


def evaluate(citation, polite=0.2):
    """The linker's reading of `citation` and each check's verdict (networked):
    {"url": the linker's URL or None, "ref", "confidence", "checks": {check: reason or None}}.
    Checks after the first refusal are still run, except the structure check, which asks Sefaria
    and is "not asked" once another check refused."""
    spans = find_refs(citation)
    linked = [(s, g) for s, g in spans if s.get("refs") and not s.get("linkFailed")]
    if not linked:
        return {"url": None, "ref": None, "confidence": None,
                "checks": {}, "found": bool(spans)}
    span, debug = linked[0]
    refs, debug = span["refs"], debug or []
    url = ref_url(refs[0])
    out = dict.fromkeys(CHECKS)
    if len(linked) > 1:
        out["one citation"] = f"{len(linked)} citations linked"
    who = left_out(citation, span, refs[0])
    if who:
        out["nothing left out"] = f"the citation names {who!r} outside the linker's span"
    if len(refs) != 1 or len(debug) > 1:
        out["one reading"] = f"{len(refs)} references, {len(debug)} readings"
    ctx = sorted({d["context_type"] for d in debug if d.get("context_type")})
    if ctx:
        out["no context"] = "context: " + ", ".join(ctx)
    out["guess"] = R._guess_reason(citation, url)
    if any(out[k] for k in ("one reading", "no context", "guess", "one citation", "nothing left out")):
        out["structure"] = "not asked"
    else:
        out["structure"] = R._structure_reason(citation, url, polite)
    return {"url": url, "ref": refs[0], "confidence": round(confidence(citation, refs, debug), 6),
            "checks": out, "found": True}


def decide(ev, cutoff):
    """(url or None, the reason it was refused or None) for an evaluate() answer at `cutoff`."""
    if ev.get("refused"):
        return None, ev["refused"]
    if not ev.get("url"):
        return None, ("the linker found the citation and didn't link it" if ev.get("found")
                      else "the linker found no citation")
    refused = [f"{k}: {v}" for k, v in ev["checks"].items() if v]
    if refused:
        return None, "; ".join(refused)
    if ev["confidence"] < cutoff:
        return None, f"confidence {ev['confidence']:.3f} below {cutoff:g}"
    return ev["url"], None

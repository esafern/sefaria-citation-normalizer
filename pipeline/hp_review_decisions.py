"""Append-only log of the Halachipedia triage decisions (data/hp_review_decisions.jsonl).

One JSON object per line, never rewritten: the current decision for a work is the last
line with its key, and the full history is every line with it. A rebuild of the queue
(pipeline/hp_triage.py) never touches this file, so it can't lose a human decision.
The pattern is yad-malachi's review_decisions.py.

Record:
  id        short random hex
  ts        ISO 8601 UTC, set when appended
  key       the work's key in pipeline/hp_triage.json (its name as word keys)
  name      the work's display name then (for reading the log on its own)
  decision  "title"      Sefaria has it, under `title`
            "absent"     Sefaria doesn't have it
            "depends"    the Sefaria title depends on the rest of the citation (Rashi, Tosfot:
                         which tractate or book)
            "not_a_work" not a citation of a work (a topic, a list marker, noise)
            "unsure"     looked at, undecided
  title     the Sefaria title, for "title"; else null
  note      free text
  reviewer  who decided (default "local")
"""
import json
import os
import uuid
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DECISIONS_PATH = os.environ.get("HP_REVIEW_DECISIONS") or os.path.join(ROOT, "data", "hp_review_decisions.jsonl")
DECISIONS = ("title", "absent", "depends", "not_a_work", "unsure")


def _path(path):
    # Resolved at call time, not as a default argument: a default binds at import, so
    # pointing DECISIONS_PATH at a scratch file later (tests) would silently be ignored
    # and the real log written instead (yad-malachi hit this twice).
    return path if path is not None else DECISIONS_PATH


def append(key, name, decision, title=None, note=None, reviewer="local", path=None):
    if decision not in DECISIONS:
        raise ValueError(f"unknown decision {decision!r}")
    title = (title or "").strip() or None
    if decision == "title" and not title:
        raise ValueError("a 'title' decision needs the Sefaria title")
    if decision != "title":
        title = None
    rec = {"id": uuid.uuid4().hex[:12], "ts": datetime.now(timezone.utc).isoformat(),
           "key": key, "name": name, "decision": decision, "title": title,
           "note": (note or "").strip() or None, "reviewer": reviewer}
    with open(_path(path), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read_all(path=None):
    p = _path(path)
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def current(path=None):
    """{key: latest record}"""
    out = {}
    for r in read_all(path):
        out[r["key"]] = r
    return out


def history(key, path=None):
    return [r for r in read_all(path) if r["key"] == key]

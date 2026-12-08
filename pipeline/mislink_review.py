#!/usr/bin/env python3
"""Review likely mislinks in a spreadsheet: one question per row, "which link matches the text?"

Rows are cases where our link and another link for the same citation disagree:
  web       development web pairs scored WRONG: ours vs the writer's own link
  jastrow   Jastrow citations scored WRONG: ours vs Sefaria's link in its Jastrow dictionary
  linker    Sefaria-linker citations scored WRONG: ours vs Sefaria's linker
  hp        Halachipedia links we reached by a guess-prone route whose reference Sefaria's linker
            didn't find on that page (pipeline/hp_check.py; the "other" column lists what it found)
Held-out data is never put here (pipeline/holdout.py).

  python3 pipeline/mislink_review.py export      # -> pipeline/mislink_review.csv
      fill in `verdict` (ours, other, both, neither, cant_tell) and `note`; save as CSV (UTF-8)
  python3 pipeline/mislink_review.py import [file.csv]
  python3 pipeline/mislink_review.py status

The export carries the current verdicts. Import is all or nothing and appends only changes to
data/mislink_review.jsonl (append-only: the current verdict for a row is its last line).
"""
import csv
import hashlib
import json
import os
import sys
import uuid
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CSV_PATH = os.path.join(HERE, "mislink_review.csv")
LOG = os.environ.get("MISLINK_REVIEW_LOG") or os.path.join(ROOT, "data", "mislink_review.jsonl")
VERDICTS = ("ours", "other", "both", "neither", "cant_tell")
COLUMNS = ["source", "citation", "context", "our_link", "other_link", "other_is", "verdict", "note", "key"]
WEB = os.path.join(HERE, "web_pairs_raw", "web_pairs_full_scored.json")
SAMPLE = os.path.join(HERE, "sefaria_dump", "sample_scored.json")
HP = os.path.join(HERE, "hp_check", "flagged.json")


def _url(ref):
    """Sefaria's page for a reference: 'Mishneh Torah, Tithes 3:7' -> .../Mishneh_Torah,_Tithes.3.7"""
    if not ref:
        return ""
    m = __import__("re").match(r"^(.*?)\s+(\d[\w:\-]*)$", ref)
    title, sec = (m.group(1), m.group(2)) if m else (ref, "")
    return "https://www.sefaria.org/" + title.replace(" ", "_") + ("." + sec.replace(":", ".") if sec else "")


def _key(citation, ours, other):
    return hashlib.sha1(f"{citation}\n{ours}\n{other}".encode()).hexdigest()[:12]


def rows():
    out = []
    if os.path.exists(WEB):
        for r in json.load(open(WEB, encoding="utf-8")):
            if not r.get("clean") and r.get("outcome") == "WRONG":
                out.append(("web", r["raw"], r.get("where", ""), r.get("ours") or "", _url(r["sefaria_ref"]),
                            "the writer's link"))
    if os.path.exists(SAMPLE):
        for r in json.load(open(SAMPLE, encoding="utf-8")):
            if r.get("outcome") == "WRONG":
                ctx = (f"Jastrow, entry {r.get('where')}" if r["source"] == "jastrow"
                       else f"in {r.get('where')} ({r.get('version')})")
                out.append((r["source"], r["raw"], ctx, r.get("ours") or "",
                            _url(r.get("label") or r["sefaria_ref"]),
                            "Sefaria's link" if r["source"] == "jastrow" else "Sefaria's linker"))
    if os.path.exists(HP):
        for r in json.load(open(HP, encoding="utf-8")):
            out.append(("hp", r["raw"], r["context"], r["ours"], " | ".join(r["page_refs"][:8]),
                        "refs Sefaria's linker finds in the page's footnotes"))
    return [dict(zip(COLUMNS, list(r) + ["", "", _key(r[1], r[3], r[4])])) for r in out]


def _read_log():
    if not os.path.exists(LOG):
        return {}
    cur = {}
    with open(LOG, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                cur[d["key"]] = d
    return cur


def export(path=None):
    path = path or CSV_PATH
    cur = _read_log()
    rs = rows()
    with open(path, "w", encoding="utf-8-sig", newline="") as f:     # the BOM is for Excel
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for r in rs:
            d = cur.get(r["key"]) or {}
            r["verdict"], r["note"] = d.get("verdict") or "", d.get("note") or ""
            w.writerow(r)
    return path, len(rs)


def do_import(path=None, reviewer="local"):
    path = path or CSV_PATH
    known = {r["key"]: r for r in rows()}
    cur = _read_log()
    todo, errors = [], []
    with open(path, encoding="utf-8-sig", newline="") as f:
        sheet = list(csv.DictReader(f))
    for n, r in enumerate(sheet, 2):
        v = (r.get("verdict") or "").strip().lower().replace(" ", "_").replace("'", "")
        note = (r.get("note") or "").strip()
        if not v:
            if note:
                errors.append(f"line {n}: a note but no verdict")
            continue
        if v not in VERDICTS:
            errors.append(f"line {n}: verdict {v!r} is not one of {', '.join(VERDICTS)}")
            continue
        k = r.get("key", "")
        if k not in known:
            errors.append(f"line {n}: unknown row (export again)")
            continue
        old = cur.get(k) or {}
        if (old.get("verdict"), old.get("note")) != (v, note or None):
            todo.append(dict(known[k], verdict=v, note=note or None))
    if errors:
        return 0, errors
    with open(LOG, "a", encoding="utf-8") as f:
        for r in todo:
            rec = {"id": uuid.uuid4().hex[:12], "ts": datetime.now(timezone.utc).isoformat(),
                   "reviewer": reviewer, **{k: r[k] for k in ("key", "source", "citation", "our_link",
                                                              "other_link", "verdict", "note")}}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return len(todo), []


def status():
    rs, cur = rows(), _read_log()
    done = [r for r in rs if r["key"] in cur]
    by = {}
    for r in done:
        by[cur[r["key"]]["verdict"]] = by.get(cur[r["key"]]["verdict"], 0) + 1
    per = {}
    for r in rs:
        per[r["source"]] = per.get(r["source"], 0) + 1
    return (f"{len(done)} of {len(rs)} rows answered ({', '.join(f'{k} {v}' for k, v in sorted(per.items()))})"
            + (": " + ", ".join(f"{k} {v}" for k, v in sorted(by.items())) if by else ""))


def main(argv):
    if not argv or argv[0] not in ("export", "import", "status"):
        print(__doc__)
        return 2
    if argv[0] == "export":
        path, n = export()
        print(f"{n} rows -> {os.path.relpath(path)}")
    elif argv[0] == "import":
        files = [a for a in argv[1:] if a.endswith(".csv")]
        n, errors = do_import(files[0] if files else None)
        if errors:
            print(f"nothing imported, {len(errors)} problem(s):")
            for e in errors:
                print("  " + e)
            return 1
        print(f"{n} verdict(s) appended to {os.path.relpath(LOG)}")
    print(status())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

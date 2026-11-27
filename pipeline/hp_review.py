#!/usr/bin/env python3
"""Review the Halachipedia triage queue in a spreadsheet.

  python3 pipeline/hp_triage.py                      # build the queue (offline)
  python3 pipeline/hp_review.py export [--top 200]   # -> pipeline/hp_review.csv
      ... fill in `decision`, `sefaria_title`, `note` in Excel, Numbers or Google Sheets,
      save as CSV (UTF-8) ...
  python3 pipeline/hp_review.py import [file.csv] [--reviewer NAME]
  python3 pipeline/hp_review.py status

decision is one of: title, absent, depends, not_a_work, unsure (pipeline/hp_review_decisions.py
says what each means); a blank one means not reviewed yet. For `title`, sefaria_title must be a
title Sefaria has (checked against its title list). The export carries the current decisions, so
the sheet always shows where things stand; it can be exported again at any time.

Import is all or nothing: any bad row and nothing is written. Only rows whose decision, title or
note changed are appended to data/hp_review_decisions.jsonl, so importing the same sheet twice
writes nothing the second time. The log is never rewritten.
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import hp_review_decisions as decisions  # noqa: E402

CSV_PATH = os.path.join(HERE, "hp_review.csv")
COLUMNS = ["rank", "citations", "unresolved_strings", "work", "most_wanted", "examples",
           "candidates", "decision", "sefaria_title", "note", "key"]
EXAMPLES = 5


def queue_path():
    return os.environ.get("HP_TRIAGE") or os.path.join(HERE, "hp_triage.json")


def load_queue():
    if not os.path.exists(queue_path()):
        sys.exit("no queue: run python3 pipeline/hp_triage.py first")
    with open(queue_path(), encoding="utf-8") as f:
        return json.load(f)


def _spread(xs, n):
    """n items spread over a sorted list (its first few are often typos: "Shluchan Aruch")."""
    if len(xs) <= n:
        return xs
    return [xs[int(i * len(xs) / n)] for i in range(n)]


def export(top=200, path=None):
    path = path or CSV_PATH
    q = load_queue()
    cur = decisions.current()
    with open(path, "w", encoding="utf-8-sig", newline="") as f:   # the BOM is for Excel
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for rank, item in enumerate(q["works"][:top], 1):
            d = cur.get(item["key"]) or {}
            w.writerow([rank, item["count"], item["n_strings"], item["name"],
                        "yes" if item.get("most_wanted") else "",
                        " \u00b7 ".join(_spread(item["strings"], EXAMPLES)),
                        " | ".join(item["candidates"]),
                        d.get("decision") or "", d.get("title") or "", d.get("note") or "",
                        item["key"]])
    return path, min(top, len(q["works"]))


def _sefaria_titles():
    from citenorm.resolve import _load_titles
    return set(_load_titles())


def plan_import(path):
    """(records to append, errors). Nothing is written here."""
    queue = {w["key"]: w for w in load_queue()["works"]}
    cur = decisions.current()
    titles = None
    todo, errors = [], []
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    missing = [c for c in ("key", "decision", "sefaria_title", "note") if rows and c not in rows[0]]
    if missing:
        return [], [f"the sheet has no column {', '.join(missing)}"]
    for n, row in enumerate(rows, 2):                      # line 1 is the header
        key = (row.get("key") or "").strip()
        dec = (row.get("decision") or "").strip().lower().replace(" ", "_")
        title = (row.get("sefaria_title") or "").strip()
        note = (row.get("note") or "").strip()
        where = f"line {n} ({row.get('work') or key})"
        if not dec:
            if title or note:
                errors.append(f"{where}: a title or note but no decision")
            continue
        if key not in queue:
            errors.append(f"{where}: unknown key {key!r} (rebuilt queue? export again)")
            continue
        if dec not in decisions.DECISIONS:
            errors.append(f"{where}: decision {dec!r} is not one of {', '.join(decisions.DECISIONS)}")
            continue
        if dec == "title":
            if not title:
                errors.append(f"{where}: decision 'title' needs sefaria_title")
                continue
            titles = titles if titles is not None else _sefaria_titles()
            if title not in titles:
                errors.append(f"{where}: {title!r} is not a Sefaria title (spelling and case must match)")
                continue
        elif title:
            errors.append(f"{where}: sefaria_title given, but decision is {dec!r}")
            continue
        old = cur.get(key) or {}
        new = (dec, title or None, note or None)
        if (old.get("decision"), old.get("title"), old.get("note")) == new:
            continue
        todo.append((key, queue[key]["name"], dec, title or None, note or None))
    return todo, errors


def do_import(path=None, reviewer="local"):
    path = path or CSV_PATH
    todo, errors = plan_import(path)
    if errors:
        return 0, errors
    for key, name, dec, title, note in todo:
        decisions.append(key, name, dec, title=title, note=note, reviewer=reviewer)
    return len(todo), []


def status():
    q = load_queue()
    cur = decisions.current()
    total = q["total_citations"]
    done = [w for w in q["works"] if w["key"] in cur and cur[w["key"]]["decision"] != "unsure"]
    by = {}
    for w in done:
        by[cur[w["key"]]["decision"]] = by.get(cur[w["key"]]["decision"], 0) + 1
    cov = sum(w["count"] for w in done)
    return (f"{len(done)} of {len(q['works'])} works decided, covering {cov}/{total} citations "
            f"({100 * cov / total:.0f}%): " + ", ".join(f"{k} {v}" for k, v in sorted(by.items())))


def main(argv):
    if not argv or argv[0] not in ("export", "import", "status"):
        print(__doc__)
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "export":
        top = int(rest[rest.index("--top") + 1]) if "--top" in rest else 200
        path, n = export(top)
        print(f"{n} works -> {os.path.relpath(path)}")
    elif cmd == "import":
        reviewer = rest[rest.index("--reviewer") + 1] if "--reviewer" in rest else "local"
        files = [a for a in rest if a.endswith(".csv")]
        n, errors = do_import(files[0] if files else None, reviewer)
        if errors:
            print(f"nothing imported, {len(errors)} problem(s):")
            for e in errors:
                print("  " + e)
            return 1
        print(f"{n} decision(s) appended to {os.path.relpath(decisions._path(None))}")
    print(status())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

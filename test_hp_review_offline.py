#!/usr/bin/env python3
"""Offline checks for the Halachipedia triage (pipeline/hp_triage.py, hp_review.py,
hp_review_decisions.py): work names, spelling twins, and the spreadsheet round trip into
the append-only decisions log. Runs on scratch files only; never touches
data/hp_review_decisions.jsonl."""
import csv
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "pipeline"))
sys.path.insert(0, HERE)

tmp = tempfile.mkdtemp()
os.environ["CITENORM_CACHE"] = tmp            # a stand-in title list, no network
titles = ["Shulchan Arukh, Orach Chayim", "Mishnah Berurah", "Pitchei Teshuva YD"] + \
         [f"Filler Title {i}" for i in range(10000)]
with open(os.path.join(tmp, "titles.json"), "w", encoding="utf-8") as f:
    json.dump({"books": titles}, f)

import hp_review  # noqa: E402
import hp_review_decisions as decisions  # noqa: E402
from hp_triage import head_of, _twins, _keys  # noqa: E402

REAL_LOG = os.path.join(HERE, "data", "hp_review_decisions.jsonl")
real_before = open(REAL_LOG, "rb").read() if os.path.exists(REAL_LOG) else None
decisions.DECISIONS_PATH = os.path.join(tmp, "decisions.jsonl")   # read at call time
os.environ["HP_TRIAGE"] = os.path.join(tmp, "queue.json")

fails = 0


def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


# --- work names
for raw, want in [("Yalkut Yosef (vol 3 pg 604)", "Yalkut Yosef"),
                  ("Shulchan Aruch O.C 271:1", "Shulchan Aruch"),
                  ("39 Melachos (Rabbi Ribiat, vol 4)", "39 Melachos"),
                  ("Laws of Brachos", "Laws of Brachos"),
                  ("S\u201dA YD 81:1", 'S"A'),
                  ('Sh"t Pear Hadur 11', "Pear Hadur"),
                  (". . Brachot 40a", "Brachot"),
                  ("See Taz Yoreh Deah 234:26", "Taz"),
                  ("Mishna Brurah (Intro to 337) . 39 Melachos", "Mishna Brurah")]:
    check(f"head_of({raw!r}) = {want!r}", head_of(raw) == want)

# --- spelling twins: real variants merge, different works don't
for a, b, same in [("Igrot Moshe", "Igros Moshe", True), ("Pitchei Teshuva", "Pischei Teshuva", True),
                   ("Kaf Hachaim", "Kaf Hachayim", True), ("Tosfot", "Tosefta", False),
                   ("Rosh", "Rash", False), ("Piskei Teshuvot", "Pitchei Teshuvot", False),
                   ("Orach", "Rokeach", False)]:
    check(f"{a} {'=' if same else '!='} {b}", _twins(_keys(a), _keys(b)) == same)

# --- the spreadsheet round trip
queue = {"total_citations": 100, "works": [
    {"key": "shulchan aruch", "name": "Shulchan Aruch", "count": 60, "n_strings": 2,
     "strings": ["Shulchan Aruch 1:1", "Shulchan Aruch O.C 2:3"], "candidates": ["Shulchan Arukh, Orach Chayim"],
     "most_wanted": None, "linked": True, "variants": []},
    {"key": "yalkut yosef", "name": "Yalkut Yosef", "count": 30, "n_strings": 1,
     "strings": ["Yalkut Yosef 5:1"], "candidates": [], "most_wanted": "Yalkut Yosef", "linked": False,
     "variants": []},
    {"key": "rashi", "name": "Rashi", "count": 10, "n_strings": 0, "strings": [], "candidates": [],
     "most_wanted": None, "linked": True, "variants": []}]}
with open(os.environ["HP_TRIAGE"], "w", encoding="utf-8") as f:
    json.dump(queue, f)
sheet = os.path.join(tmp, "sheet.csv")
hp_review.export(200, sheet)
check("export starts with a BOM (Excel reads it as UTF-8)", open(sheet, "rb").read(3) == b"\xef\xbb\xbf")


def edit(rows_by_key):
    with open(sheet, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r.update(rows_by_key.get(r["key"], {}))
    with open(sheet, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=hp_review.COLUMNS)
        w.writeheader()
        w.writerows(rows)


edit({"shulchan aruch": {"decision": "title", "sefaria_title": "Shulchan Arukh, Orach Chayim"},
      "yalkut yosef": {"decision": "absent"},
      "rashi": {"decision": "title", "sefaria_title": "Rashi on Everything"}})
n, errors = hp_review.do_import(sheet)
check("a title Sefaria doesn't have is refused", any("not a Sefaria title" in e for e in errors))
check("...and nothing is written (all or nothing)", n == 0 and decisions.read_all() == [])

edit({"rashi": {"decision": "Not a work", "sefaria_title": ""}})
n, errors = hp_review.do_import(sheet)
check("a clean sheet imports 3 decisions", n == 3 and not errors)
check("'Not a work' is read as not_a_work", decisions.current()["rashi"]["decision"] == "not_a_work")
n, errors = hp_review.do_import(sheet)
check("importing the same sheet again writes nothing", n == 0 and len(decisions.read_all()) == 3)

edit({"yalkut yosef": {"note": "R. Yitzchak Yosef; modern"}})
n, _ = hp_review.do_import(sheet)
check("a changed note appends one line, history kept",
      n == 1 and len(decisions.history("yalkut yosef")) == 2)
hp_review.export(200, sheet)
with open(sheet, encoding="utf-8-sig", newline="") as f:
    rows = {r["key"]: r for r in csv.DictReader(f)}
check("export carries the current decisions", rows["yalkut yosef"]["note"] == "R. Yitzchak Yosef; modern"
      and rows["shulchan aruch"]["sefaria_title"] == "Shulchan Arukh, Orach Chayim")

edit({"yalkut yosef": {"decision": "absent", "sefaria_title": "Mishnah Berurah"},
      "shulchan aruch": {"decision": "maybe"}})
n, errors = hp_review.do_import(sheet)
check("a title with a non-title decision, and an unknown decision, are refused", n == 0 and len(errors) == 2)
check("status counts decided works and their citations", "3 of 3 works decided, covering 100/100" in hp_review.status())

# --- the mislink review sheet (pipeline/mislink_review.py): same round trip, its own log
import mislink_review as mr  # noqa: E402
REAL_MR = mr.LOG
mr_before = open(REAL_MR, "rb").read() if os.path.exists(REAL_MR) else None
mr.LOG = os.path.join(tmp, "mislink.jsonl")
fake = [{"source": "web", "citation": "Y\"D 289", "context": "https://x/a/1",
         "our_link": "https://www.sefaria.org/Shulchan_Arukh,_Yoreh_De'ah.289",
         "other_link": "https://www.sefaria.org/Tur,_Yoreh_De'ah.289.1", "other_is": "the writer's link",
         "verdict": "", "note": "", "key": "k1"}]
mr.rows = lambda: [dict(r) for r in fake]
sheet2 = os.path.join(tmp, "mislink.csv")
mr.export(sheet2)
with open(sheet2, encoding="utf-8-sig", newline="") as f:
    rr = list(csv.DictReader(f))
rr[0]["verdict"] = "maybe"
with open(sheet2, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=mr.COLUMNS); w.writeheader(); w.writerows(rr)
n, errors = mr.do_import(sheet2)
check("mislink sheet: an unknown verdict is refused", n == 0 and errors)
rr[0]["verdict"] = "Other"
with open(sheet2, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=mr.COLUMNS); w.writeheader(); w.writerows(rr)
n, errors = mr.do_import(sheet2)
n2, _ = mr.do_import(sheet2)
check("mislink sheet: a verdict imports once, re-import writes nothing", n == 1 and not errors and n2 == 0)
check("mislink sheet: the real log is untouched",
      (open(REAL_MR, "rb").read() if os.path.exists(REAL_MR) else None) == mr_before)

after = open(REAL_LOG, "rb").read() if os.path.exists(REAL_LOG) else None
check("the real decisions log is untouched", after == real_before)

print(f"{'PASS' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)

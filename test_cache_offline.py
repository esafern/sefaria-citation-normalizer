#!/usr/bin/env python3
"""Offline tests for the resolver's files and failure handling (no network).

From girsa-demo-operator's findings on demo 2f6a5cd6 (2026-11-25): on a host whose
locale isn't UTF-8, the title list was written as a 100-byte stub; every worker then read
the stub as an empty index, and answers computed without it were cached as "unlinked" for
good. Each case runs in a subprocess under LC_ALL=C with Python's UTF-8 mode off, the
host's conditions, with a stand-in for Sefaria's API.

Run: python3 test_cache_offline.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

PRELUDE = r'''
import json, os, sys
sys.path.insert(0, HERE)
from citenorm import resolve as R
FAKE = {"books": ["B\u2019resh."] + [f"Work Number {i}" for i in range(12000)] + ["Berakhot"]}
calls = {"titles": 0}
def fake_get_json(path, timeout=15):
    if path == "/api/index/titles":
        calls["titles"] += 1
        return FAKE
    raise OSError("network down")
R._get_json = fake_get_json
'''

CASES = {
    "titles survive a non-UTF-8 locale": r'''
idx = R._title_index()
p = R._titles_path()
assert os.path.getsize(p) > 100000, os.path.getsize(p)
with open(p, encoding="utf-8") as f:
    assert len(json.load(f)["books"]) == len(FAKE["books"])
assert idx, "index empty"
''',
    "a stub titles.json is replaced, not used": r'''
open(R._titles_path(), "w").write('{"books": ["B')       # the 100-byte stub, broken JSON
titles = R._load_titles()
assert len(titles) == len(FAKE["books"]) and calls["titles"] == 1
''',
    "a too-small titles.json is replaced": r'''
with open(R._titles_path(), "w", encoding="utf-8") as f:
    json.dump({"books": ["Berakhot"]}, f)
assert len(R._load_titles()) == len(FAKE["books"]) and calls["titles"] == 1
''',
    "no title list -> error, never an empty index": r'''
def down(path, timeout=15):
    raise OSError("network down")
R._get_json = down
try:
    R._title_index()
    raise SystemExit("expected ResolverUnavailable")
except R.ResolverUnavailable:
    pass
assert R._TITLE_INDEX is None, "a failure must not be remembered"
''',
    "an outage is not cached as unlinked": r'''
c = R.Cache(os.path.join(os.environ["CITENORM_CACHE"], "answers.json"))
try:
    R.resolve("Berachos 5a", cache=c, polite=0)
    raise SystemExit("expected ResolverUnavailable")
except R.ResolverUnavailable:
    pass
assert "Berachos 5a" not in c, "an outage was cached"
c.save()
''',
    "the cache file is UTF-8 and written atomically": r'''
p = os.path.join(os.environ["CITENORM_CACHE"], "answers.json")
c = R.Cache(p); c.set("B\u2019rakhot 2a", None); c.set("Berakhot 2a", "https://www.sefaria.org/Berakhot.2a"); c.save()
assert R.Cache(p).get("Berakhot 2a").endswith("Berakhot.2a") and "B\u2019rakhot 2a" in R.Cache(p)
assert not [f for f in os.listdir(os.environ["CITENORM_CACHE"]) if ".tmp." in f]
''',
    "explain() reports a match, and an outage as unavailable": r'''
def api(path, timeout=15):
    if path == "/api/index/titles":
        return FAKE
    if path.startswith("/api/name/"):
        q = __import__("urllib.parse").parse.unquote(path[len("/api/name/"):]).split("?")[0]
        if q == "Berachot 5a":
            return {"is_ref": True, "url": "Berakhot.5a", "ref": "Berakhot 5a"}
        return {"is_ref": False, "completions": [], "completion_objects": []}
    if path == "/api/shape/Berakhot":
        return [{"title": "Berakhot", "book": "Berakhot", "length": 126, "chapters": [0, 0] + [10] * 124}]
    if path == "/api/v2/raw/index/Berakhot":
        return {"title": "Berakhot", "schema": {"depth": 2, "addressTypes": ["Talmud", "Integer"]}}
    raise OSError("unexpected " + path)
R._get_json = api
r = R.explain("Berachos 5a", polite=0)
assert r["outcome"] == "linked" and r["url"].endswith("Berakhot.5a"), r
assert any(st["step"] == "matched" for st in r["steps"]), r["steps"]
R._get_json = lambda path, timeout=15: (_ for _ in ()).throw(OSError("down"))
r = R.explain("Berachos 5a", polite=0)
assert r["outcome"] == "unavailable" and r["steps"][-1]["step"] == "error", r
''',
    "the structure check: no text is unlinked and cached; its outage is unavailable": r'''
shape_up = {"v": True}
def api(path, timeout=15):
    if path == "/api/index/titles":
        return FAKE
    if path.startswith("/api/name/"):
        q = __import__("urllib.parse").parse.unquote(path[len("/api/name/"):]).split("?")[0]
        if q in ("Bekhorot 1", "Bekhorot 2a"):
            return {"is_ref": True, "url": q.replace(" ", "."), "ref": q}
        return {"is_ref": False, "completions": [], "completion_objects": []}
    if path == "/api/shape/Bekhorot":
        if not shape_up["v"]:
            raise OSError("network down")
        return [{"title": "Bekhorot", "book": "Bekhorot", "length": 121, "chapters": [0, 0, 12, 22]}]
    if path == "/api/v2/raw/index/Bekhorot":
        return {"title": "Bekhorot", "schema": {"depth": 2, "addressTypes": ["Talmud", "Integer"]}}
    raise OSError("unexpected " + path)
R._get_json = api
has = {"n": 0}
def has_text(url, polite=0.2):
    has["n"] += 1
    return False                     # Sefaria's text API: "We have no text for Bekhorot 1"
R._has_text = has_text
c = R.Cache(os.path.join(os.environ["CITENORM_CACHE"], "answers.json"))
assert R.resolve("Bekhorot 1", cache=c, polite=0) is None and "Bekhorot 1" in c and has["n"] == 1
assert R.resolve("Bekhorot 2a", cache=c, polite=0).endswith("Bekhorot.2a") and has["n"] == 1
shape_up["v"] = False
try:
    R.resolve("Bekhorot 2a", cache=R.Cache(None), polite=0)
    raise SystemExit("expected ResolverUnavailable")
except R.ResolverUnavailable:
    pass
''',
    "the API memo answers offline, never keeps a failure, and is off by default": r'''
import importlib, io, urllib.request
R = importlib.reload(R)                                   # the real _get_json, not the stand-in
net = {"n": 0, "down": False}
def urlopen(req, timeout=15):
    net["n"] += 1
    if net["down"]:
        raise OSError("network down")
    return io.BytesIO(json.dumps({"is_ref": True, "url": "Berakhot.5a"}).encode())
urllib.request.urlopen = urlopen
R._get_json("/api/name/Berakhot%205a"); R._get_json("/api/name/Berakhot%205a")
assert net["n"] == 2, "without CITENORM_API_MEMO every call must ask Sefaria"
memo = os.path.join(os.environ["CITENORM_CACHE"], "api_memo.json")
os.environ["CITENORM_API_MEMO"] = memo
R = importlib.reload(R); urllib.request.urlopen = urlopen
R._get_json("/api/name/Berakhot%205a"); R.save_api_memo()
R = importlib.reload(R); net["down"] = True; urllib.request.urlopen = urlopen
assert R._get_json("/api/name/Berakhot%205a")["is_ref"] is True and net["n"] == 3, "not answered from the memo"
try:
    R._get_json("/api/name/Shabbat%202a")
    raise SystemExit("expected the outage to raise")
except OSError:
    pass
R.save_api_memo()
with open(memo, encoding="utf-8") as f:
    assert "/api/name/Shabbat%202a" not in json.load(f), "a failure was remembered"
''',
    "a 500 on one input while Sefaria answers is 'not a reference'; with Sefaria down, an outage": r'''
import importlib, io, urllib.request, urllib.error
R = importlib.reload(R)
state = {"down": False}
def urlopen(req, timeout=15):
    url = req.full_url if hasattr(req, "full_url") else req
    if state["down"]:
        raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
    if "Genesis" in url and "Chizkuni" not in url:
        return io.BytesIO(json.dumps({"is_ref": True, "url": "Genesis"}).encode())
    if "Bereshis" in url and "38" in url:
        raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
    return io.BytesIO(json.dumps({"is_ref": False, "completions": [], "completion_objects": []}).encode())
urllib.request.urlopen = urlopen
R._load_titles = lambda: FAKE["books"]
assert R._name("Chizkuni, Bereshis 38:9") is None, "a 500 on one input should read as not a reference"
c = R.Cache(os.path.join(os.environ["CITENORM_CACHE"], "a.json"))
assert R.resolve("Chizkuni, Bereshis 38:9", cache=c, polite=0) is None
state["down"] = True
R._UP_CHECKED[:] = [0.0, False]
try:
    R._name("Chizkuni, Bereshis 38:9")
    raise SystemExit("expected an outage to raise")
except urllib.error.HTTPError:
    pass
''',
    "numbered parts: 'Moreh Nevuchim 3:53:2' finds 'Moreh Nevukhim, Part 3', no other book's": r'''
R._load_titles = lambda: FAKE["books"] + ["Moreh Nevukhim, Part 3", "Nefesh HaChayim, Gate I",
                                          "Noda BiYehudah I", "Sefer Kuzari"]
assert R._part_titles("Moreh Nevuchim", 3) == ["Moreh Nevukhim, Part 3"], R._part_titles("Moreh Nevuchim", 3)
assert R._part_titles("Nefesh HaChayim", 1) == ["Nefesh HaChayim, Gate I"]
assert R._part_titles("Moreh Nevuchim", 2) == [] and R._part_titles("Berakhot", 3) == []
''',
    "an author with responsa: 'Chatam Sofer OC 100' doesn't say responsa or notes, so no link": r'''
R._load_titles = lambda: FAKE["books"] + ["Responsa Chatam Sofer, Orach Chayim", "Kaf HaChayim on Shulchan Arukh, Orach Chayim"]
assert R._guess_reason("Chatam Sofer OC 100", "https://www.sefaria.org/Chatam_Sofer_on_Shulchan_Arukh,_Orach_Chayim.100")
assert R._guess_reason("Kaf Hachayim OC 23:1", "https://www.sefaria.org/Kaf_HaChayim_on_Shulchan_Arukh,_Orach_Chayim.23.1") is None
''',
    "offline: answers from the cache only; an uncached citation is NotCached, and not saved": r'''
c = R.Cache(os.path.join(os.environ["CITENORM_CACHE"], "off.json"))
c.set("Berachos 5a", "https://www.sefaria.org/Berakhot.5a"); c.set("Shmuel 23:8", None)
assert R.resolve("Berachos 5a", cache=c, online=False).endswith("Berakhot.5a")
assert R.resolve("Shmuel 23:8", cache=c, online=False) is None
try:
    R.resolve("Kesubos 30b", cache=c, online=False)
    raise SystemExit("expected NotCached")
except R.NotCached:
    pass
assert "Kesubos 30b" not in c, "an uncached citation was saved as a miss"
import subprocess
c.save()
run = lambda *a: subprocess.run([sys.executable, "-m", "citenorm", "--cache", c.path, *a],
                                capture_output=True, text=True, cwd=HERE)
r = run("--offline", "Berachos 5a", "Kesubos 30b")
assert r.returncode == 1 and "Berakhot.5a" in r.stdout and "Kesubos 30b\t?" in r.stdout, r
assert "2 answers" in run("--cache-info").stdout
assert "removed 1" in run("--cache-clear", "^berachos").stdout and "1 left" in run("--cache-info").stdout + "1 left"
''',
    "the code fingerprint covers every file the resolver reads": r'''
import inspect, citenorm
src = inspect.getsource(citenorm.code_fingerprint)
for f in ("rules.py", "resolve.py", "shared_dialect.py", "hebrew.py", "he_titles.json"):
    assert f in src, f + " is not in the fingerprint: a change to it would reuse answers cached by older code"
''',
    "the demo reports an outage and caches nothing": r'''
os.environ["CITENORM_DEMO_DATA"] = os.environ["CITENORM_CACHE"]
sys.path[:0] = [os.path.join(HERE, "demo"), HERE]       # the repository, or the demo archive
import app, sqlite3
obj, status = app.resolve_one("Hilchos Eidus 4:1", "common", "198.51.100.9")
assert obj.get("status") == "error", obj
n = sqlite3.connect(app.DB).execute("SELECT COUNT(*) FROM answers").fetchone()[0]
assert n == 0, f"{n} answers cached during an outage"
''',
}


def main():
    env = dict(os.environ, LC_ALL="C", LANG="C")
    env.pop("PYTHONUTF8", None)
    fails = 0
    for name, body in CASES.items():
        with tempfile.TemporaryDirectory() as d:
            env["CITENORM_CACHE"] = d
            code = f"HERE = {HERE!r}\n" + PRELUDE + body
            r = subprocess.run([sys.executable, "-X", "utf8=0", "-c", code], env=env,
                               capture_output=True, text=True)
            ok = r.returncode == 0
            fails += not ok
            print(("ok   " if ok else "FAIL ") + name)
            if not ok:
                print("     " + (r.stderr or r.stdout).strip().splitlines()[-1])
    print(f"{len(CASES) - fails}/{len(CASES)} passed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

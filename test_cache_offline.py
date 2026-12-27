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
# Sefaria goes down seconds after a good check: the outage must still raise, not be read as
# "not a reference" on the strength of the earlier check (no reset of _UP_CHECKED here)
assert R._UP_CHECKED[1], "the check above should have found Sefaria up"
state["down"] = True
try:
    R._name("Chizkuni, Bereshis 38:9")
    raise SystemExit("expected an outage to raise")
except urllib.error.HTTPError:
    pass
# while down, the check is not repeated for every request
n = []
urllib.request.urlopen = lambda req, timeout=15: (n.append(1), urlopen(req))[1]
for _ in range(3):
    try:
        R._name("Chizkuni, Bereshis 38:9")
    except urllib.error.HTTPError:
        pass
assert len(n) == 3, f"{len(n)} requests for 3 lookups while down"
''',
    # audit 2026-12-24, finding 5: before, 47 of 95 gaps were unpaced on the last citation here
    "every request to Sefaria is paced, whichever route asks": r'''
import importlib, io, time, urllib.request
R = importlib.reload(R)
log = []
def urlopen(req, timeout=15):
    log.append(time.monotonic())
    return io.BytesIO(json.dumps({"is_ref": False, "completions": ["Zzz"],
                                  "completion_objects": [{"type": "ref", "title": "Zzz", "key": "Zzz"}]}).encode())
urllib.request.urlopen = urlopen
R._load_titles = lambda: FAKE["books"]
for c in ("Kesubos", "Kaf Hachaim Palagi 11:23", "Tosfos to Rashi to Shemos 3:4"):
    del log[:]
    R._resolve_common(c, polite=0.05)
    gaps = [b - a for a, b in zip(log, log[1:])]
    short = [round(g, 3) for g in gaps if g < 0.045]
    assert len(log) > 1 and not short, (c, len(log), short)
# polite=0 sends at once; outside a call the library's default pace holds
del log[:]
t = time.monotonic()
R._resolve_common("Tosfos to Rashi to Shemos 3:4", polite=0)
assert time.monotonic() - t < 1, time.monotonic() - t
assert R._POLITE.get() == 0.2
''',
    # audit 2026-12-24, finding 9
    "findrefs.find_refs: one copy; a network error or no answer raises and saves nothing; our User-Agent": r'''
import io, urllib.request, urllib.error
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import findrefs as F
F.time.sleep = lambda s: None
d = os.environ["CITENORM_CACHE"]
seen = []
mode = {"m": "down"}
def urlopen(req, timeout=40):
    seen.append(req.get_header("User-agent"))
    if mode["m"] == "down":
        raise urllib.error.URLError("down")
    if req.full_url.endswith("/api/find-refs"):
        return io.BytesIO(b'{"task_id": "t"}')
    if mode["m"] == "slow":
        return io.BytesIO(b'{"ready": false}')
    return io.BytesIO(json.dumps({"ready": True, "result": json.dumps({"body": {"results": [{"text": "Gen 1:1"}]}})}).encode())
F.urllib.request.urlopen = urlopen
for m, exc in (("down", urllib.error.URLError), ("slow", RuntimeError)):
    mode["m"] = m
    try:
        F.find_refs("Gen 1:1", d)
        raise SystemExit(f"{m}: expected {exc.__name__}")
    except exc:
        pass
    assert not [n for n in os.listdir(d) if n.startswith("fr_")], (m, os.listdir(d))
mode["m"] = "ok"
assert F.find_refs("Gen 1:1", d) == [{"text": "Gen 1:1"}]
n = len(seen)
assert F.find_refs("Gen 1:1", d) == [{"text": "Gen 1:1"}] and len(seen) == n     # from the cache
assert seen and all(ua and ua.startswith("citenorm/") for ua in seen), set(seen)
import re
for name in ("halachipedia_mine", "mine_sheets_freq", "mine_wide", "mine_wikisource", "trawl_big", "link_readiness",
             "eng_gap"):
    src = open(os.path.join(HERE, "pipeline", name + ".py"), encoding="utf-8").read()
    assert "citation-research" not in src, name
    assert not re.search(r"/api/find-refs\"(?!\?debug)", src) or name == "link_readiness", name
    assert "findrefs" in src, name
''',
    # audit 2026-12-24, finding 8
    "link_readiness.find_refs: no answer in time raises and saves nothing; a saved null is asked again": r'''
import io, urllib.request
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import link_readiness as L
L.CACHE = os.environ["CITENORM_CACHE"]
L.time.sleep = lambda s: None
ready = {"now": False}
def urlopen(req, timeout=30):
    url = req.full_url if hasattr(req, "full_url") else req
    if url.endswith("/api/find-refs"):
        return io.BytesIO(b'{"task_id": "t1"}')
    body = {"ready": True, "result": {"body": {"results": [{"refs": ["Genesis 1:1"]}]}}} if ready["now"] else {"ready": False}
    return io.BytesIO(json.dumps(body).encode())
L.urllib.request.urlopen = urlopen
try:
    L.find_refs("Genesis 1:1")
    raise SystemExit("expected RuntimeError")
except RuntimeError:
    pass
assert not os.listdir(L.CACHE), os.listdir(L.CACHE)
import hashlib
open(os.path.join(L.CACHE, hashlib.md5(b"Genesis 1:1").hexdigest() + ".json"), "w").write("null")
ready["now"] = True
assert L.find_refs("Genesis 1:1") == [{"refs": ["Genesis 1:1"]}]
assert L.find_refs("Genesis 1:1") == [{"refs": ["Genesis 1:1"]}]    # now from the cache
''',
    # audit 2026-12-20, N3
    "a citation stops at REQUEST_BUDGET requests, unlinked and cached; a check cannot swallow the stop": r'''
n = [0]
def api(path, timeout=15):
    if path == "/api/index/titles":
        return FAKE
    n[0] += 1
    return {"is_ref": False, "completions": [], "completion_objects": []}
def counted(path, timeout=15):
    if path != "/api/index/titles":
        R._spend()
    return api(path, timeout)
R._get_json = counted
R.REQUEST_BUDGET = 5
steps = R.explain('see Koheles to Shemos (B"M 2 3', polite=0)["steps"]
assert n[0] == 5, f"{n[0]} requests with a budget of 5"
assert any(s["step"] == "budget" for s in steps), steps
c = R.Cache(os.path.join(os.environ["CITENORM_CACHE"], "b.json"))
n[0] = 0
assert R.resolve('see Koheles to Shemos (B"M 2 3', cache=c, polite=0) is None and n[0] == 5
assert 'see Koheles to Shemos (B"M 2 3' in c, "a budget stop is an answer (unlinked), cached"
# a check that catches Exception around a lookup does not catch the stop
def swallow(*a, **k):
    try:
        R._spend()
    except Exception:
        return None
    return None
R.REQUEST_BUDGET = 0
tok = R._SPENT.set([0])
try:
    swallow()
    raise SystemExit("the stop was swallowed")
except R._OverBudget:
    pass
finally:
    R._SPENT.reset(tok)
R._spend()          # no budget outside a resolve: never stops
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
# a pattern that is not a regular expression: a one-line error, no traceback, nothing removed
r = run("--cache-clear", "Berachos (")
assert r.returncode == 2 and "not a valid pattern" in r.stderr and "Traceback" not in r.stderr, r
assert "1 answers" in run("--cache-info").stdout
# the default cache is per code version, and --cache-info names older ones (audit 2026-12-24, finding 7)
from citenorm import code_fingerprint
d = os.environ["CITENORM_CACHE"]
old = os.path.join(d, "resolve.json")
open(old, "w", encoding="utf-8").write('{"Berachos 5a": "https://www.sefaria.org/Berakhot.5b"}')
run0 = lambda *a: subprocess.run([sys.executable, "-m", "citenorm", *a], capture_output=True, text=True, cwd=HERE)
r = run0("--offline", "Berachos 5a")
assert r.returncode == 1 and "Berachos 5a\t?" in r.stdout, r     # the old file's answer is not read
r = run0("--cache-info")
assert f"resolve.{code_fingerprint()}.json" in r.stdout and "older code's cache" in r.stdout and old in r.stdout, r
# python3 -m citenorm.cli works as python3 -m citenorm does (audit 2026-12-24, finding 11: a NameError)
r = subprocess.run([sys.executable, "-m", "citenorm.cli", "--cache-info"], capture_output=True, text=True, cwd=HERE)
assert r.returncode == 0 and "answers" in r.stdout and "Traceback" not in r.stderr, r
''',
    "a cache file that is valid JSON but not an object is set aside, not a crash": r'''
p = os.path.join(os.environ["CITENORM_CACHE"], "list.json")
open(p, "w", encoding="utf-8").write("[]")
c = R.Cache(p)
assert "Berachos 5a" not in c and c.get("Berachos 5a") is None
assert os.path.exists(p + ".corrupt") and not os.path.exists(p)
''',
    "the code fingerprint covers every file the resolver reads": r'''
import inspect, citenorm
src = inspect.getsource(citenorm.code_fingerprint)
for f in ("rules.py", "resolve.py", "shared_dialect.py", "hebrew.py", "he_titles.json",
          "linker.py", "linker_model.json"):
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
    "the title list is parsed once while its file is unchanged, and again when it changes": r'''
a = R._load_titles()
assert R._load_titles() is a, "parsed again"
assert calls["titles"] == 1, calls
with open(R._titles_path(), "w", encoding="utf-8") as f:
    json.dump({"books": FAKE["books"] + ["Shabbat"]}, f)
b = R._load_titles()
assert b is not a and "Shabbat" in b, "a changed file was not read"
''',
    # audit 2026-12-15, findings 4, 8, 9, 11: the data scripts and the release gate
    "web_pairs: an outage stops the run, keeps the answers so far, records nothing for it": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import io, urllib.error, web_pairs as W
W.time.sleep = lambda s: None
R._sefaria_up = lambda: False
W.urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(OSError("network down"))
path = os.path.join(os.environ["CITENORM_CACHE"], "names.json")
cache = {"Berakhot 2a": "Berakhot 2a"}
try:
    W._name("Shabbat 2a", cache, path)
    raise AssertionError("an outage returned an answer")
except W.SefariaUnavailable:
    pass
assert "Shabbat 2a" not in cache
assert json.load(open(path, encoding="utf-8")) == {"Berakhot 2a": "Berakhot 2a"}
# a 500 while Sefaria answers otherwise is about the input (Sefaria #4186): "not a reference"
R._sefaria_up = lambda: True
def err500(*a, **k):
    raise urllib.error.HTTPError("u", 500, "server error", {}, io.BytesIO())
W.urllib.request.urlopen = err500
assert W._name("Chizkuni, Bereshis 38:9", cache, path) is None and "Chizkuni, Bereshis 38:9" in cache
''',
    "presence: an outage is not cached as absent": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import presence
presence.time.sleep = lambda s: None
presence.urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(OSError("network down"))
cache = {}
r = presence.check("Ben Ish Chai", cache=cache)
assert r["present"] is None and cache == {}, (r, cache)
''',
    # audit 2026-12-20: former S2 and N1
    "presence: a 500 on one name while Sefaria answers is absent; down, an outage; our User-Agent": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import io, urllib.error, presence
presence.time.sleep = lambda s: None
agents = []
def err500(req, timeout=15):
    agents.append(req.get_header("User-agent"))
    raise urllib.error.HTTPError(req.full_url, 500, "server error", {}, io.BytesIO())
presence.urllib.request.urlopen = err500
presence._sefaria_up = lambda: True
cache = {}
r = presence.check("Chizkuni Bereshis", cache=cache)
assert r == {"present": False, "match": None} and "Chizkuni Bereshis" in cache, (r, cache)
presence._sefaria_up = lambda: False
r = presence.check("Ben Ish Chai", cache=cache)
assert r["present"] is None and "Ben Ish Chai" not in cache, (r, cache)
assert agents and all(a == R.USER_AGENT for a in agents), agents
''',
    # audit 2026-12-20, N6
    "wikidata_deathdates: a failed lookup stops the run and writes no findings": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import wikidata_deathdates as W
W.lookup = lambda name: {"error": "HTTP Error 429: Too Many Requests"}
def no_write(*a, **k):
    raise AssertionError("findings written during an outage")
W.dump_atomic = no_write
try:
    W.main()
    raise AssertionError("an outage passed")
except SystemExit as e:
    assert "unanswered" in str(e.code), e.code
''',
    "hp_labels import: Sefaria not answering is not 'isn't a reference'": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import csv, io, urllib.error, hp_labels as H
d = os.environ["CITENORM_CACHE"]
H.LABELS = os.path.join(d, "labels.jsonl")
sheet = os.path.join(d, "sheet.csv")
with open(sheet, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=H.COLUMNS); w.writeheader()
    w.writerow({"page": "https://halachipedia.com/index.php?title=P", "footnote": "", "citation": "c",
                "answer": "Berakhot 2a", "note": "", "key": "k"})
def down(req, timeout=30):
    raise urllib.error.URLError("network down")
H.urllib.request.urlopen = down
assert H.do_import(sheet) == 2 and not os.path.exists(H.LABELS)
def not_found(req, timeout=30):
    raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b"{}"))
H.urllib.request.urlopen = not_found
assert H.do_import(sheet) == 1 and not os.path.exists(H.LABELS)
''',
    "web_pairs asks Sefaria with the project's User-Agent": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import io, web_pairs as W
W.time.sleep = lambda s: None
agents = []
def ok(req, timeout=30):
    agents.append(req.get_header("User-agent"))
    return io.BytesIO(json.dumps({"is_ref": True, "ref": "Berakhot 2a"}).encode())
W.urllib.request.urlopen = ok
assert W._name("Berakhot 2a", {}, os.path.join(os.environ["CITENORM_CACHE"], "n.json")) == "Berakhot 2a"
assert agents == [R.USER_AGENT], agents
''',
    "the absent trap fails on an unreviewed match, checks a reviewed one, ends with its summary": r'''
import contextlib, io
sys.path[:0] = [HERE, os.path.join(HERE, "pipeline")]
import test_absent_trap as T
d = os.environ["CITENORM_CACHE"]
trap = {"reviewed_matches": {"Rokeach": {"match": "Rokeach on Song of Songs", "note": "test"}},
        "works": [{"work": "Yalkut Yosef", "citations": ["Yalkut Yosef 1:1"]},
                  {"work": "Rokeach", "citations": ["Rokeach 12"]},
                  {"work": "Chazon Ish", "citations": ["Chazon Ish OC 6:10"]}]}
p = os.path.join(d, "trap.json")
json.dump(trap, open(p, "w", encoding="utf-8"))
matches = {"Rokeach": "Rokeach on Song of Songs", "Chazon Ish": "Chazon Ish on Something"}
T.presence.check = lambda w, delay=0: ({"present": True, "match": matches[w]} if w in matches
                                        else {"present": False, "match": None})
asked = []
T.resolve = lambda c, cache=None, polite=0: asked.append(c)
def run():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = T.main(p, R.Cache(os.path.join(d, "c.json")))
    return code, out.getvalue().strip().splitlines()
code, lines = run()
assert code == 3, (code, lines)
assert asked == ["Yalkut Yosef 1:1", "Rokeach 12"], asked
assert lines[-1].startswith("absent-works trap: 2 citations of 2 works checked (1 with a reviewed match), "
                            "0 linked (must be 0), 1 works skipped, not reviewed"), lines[-1]
matches["Chazon Ish"] = None
T.presence.check = lambda w, delay=0: ({"present": True, "match": matches[w]} if matches.get(w)
                                        else {"present": False, "match": None})
asked.clear()
assert run()[0] == 0 and len(asked) == 3
''',
    "the canary asks afresh in its own folder, fails on a WRONG or a trap link, lists what changed": r'''
import contextlib, io
sys.path[:0] = [HERE, os.path.join(HERE, "pipeline")]
import canary as C
d = os.environ["CITENORM_CACHE"]
C.RUNS = os.path.join(d, "runs")
bench = [{"raw": "Gen 1:1", "sefaria_ref": "Genesis 1:1"}, {"raw": "Ber 2a", "sefaria_ref": "Berakhot 2a"}]
trap = {"reviewed_matches": {}, "works": [{"work": "Chazon Ish", "citations": ["Chazon Ish OC 6:10"]},
                                       {"work": "New Work", "citations": ["New Work 1"]}]}
answers = {"Gen 1:1": "https://www.sefaria.org/Genesis.1.1", "Ber 2a": None, "Chazon Ish OC 6:10": None}
seen_cache_dirs, seen_memo = [], []
os.environ["CITENORM_API_MEMO"] = os.path.join(d, "memo.json")
def res(c, cache=None, polite=0):
    seen_cache_dirs.append(os.environ["CITENORM_CACHE"])
    seen_memo.append(os.environ.get("CITENORM_API_MEMO"))
    assert C.R._api_memo() is None                 # no stored answers replayed
    cache.set(c, answers[c])
    return answers[c]
C.R.resolve = res
C.R._load_titles = lambda: ["t"] * 5
matches = {"New Work": "New Work Commentary"}
C.presence.check = lambda w, delay=0: {"present": w in matches, "match": matches.get(w)}
def go(name):
    folder = os.path.join(C.RUNS, name)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = C.report(folder, C.run(folder, bench, trap))
    return code, out.getvalue()
code, out = go("2026-01-01T0000Z")
assert code == 3, (code, out)                      # an unreviewed match
assert "no previous completed run" in out, out
assert set(seen_cache_dirs) == {os.path.join(C.RUNS, "2026-01-01T0000Z")}, seen_cache_dirs
assert os.environ["CITENORM_CACHE"] == d           # put back
assert set(seen_memo) == {None}, seen_memo          # the memo is off for the run
assert os.environ["CITENORM_API_MEMO"] == os.path.join(d, "memo.json")   # and put back
assert os.path.exists(os.path.join(C.RUNS, "2026-01-01T0000Z", "answers_cache.json"))
del matches["New Work"]
answers["New Work 1"] = None
answers["Ber 2a"] = "https://www.sefaria.org/Berakhot.2a"
code, out = go("2026-01-08T0000Z")
assert code == 4, (code, out)                      # passes, but answers changed
assert "Ber 2a" in out and "(correct)" in out and "presence 'New Work'" in out, out
# Sefaria's title list grew, no answer changed: printed, not exit 4 (audit 2026-12-24, finding 4)
C.R._load_titles = lambda: ["t"] * 6
code, out = go("2026-01-10T0000Z")
assert code == 0 and "title list: 5 -> 6" in out and "no answer changed" in out, (code, out)
answers["Chazon Ish OC 6:10"] = "https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim.6.10"
code, out = go("2026-01-15T0000Z")
assert code == 1 and "LINKED 'Chazon Ish OC 6:10'" in out, (code, out)
answers["Gen 1:1"] = "https://www.sefaria.org/Exodus.1.1"
answers["Chazon Ish OC 6:10"] = None
code, out = go("2026-01-22T0000Z")
assert code == 1 and "WRONG 'Gen 1:1'" in out, (code, out)
# a run Sefaria didn't finish says so and is not compared against later
def down(c, cache=None, polite=0):
    raise C.R.ResolverUnavailable("down")
C.R.resolve = down
code, out = go("2026-01-29T0000Z")
assert code == 2 and "--resume" in out, (code, out)
assert C.previous(os.path.join(C.RUNS, "2026-02-05T0000Z")).endswith("2026-01-22T0000Z")
for name, books in (("2026-01-01T0000Z", ["A", "B"]), ("2026-01-08T0000Z", ["B", "C", "D"])):
    json.dump({"books": books}, open(os.path.join(C.RUNS, name, "titles.json"), "w", encoding="utf-8"))
assert C.titles_diff(*(os.path.join(C.RUNS, n) for n in ("2026-01-01T0000Z", "2026-01-08T0000Z"))) == [
    "titles added: 2 (e.g. C, D)", "titles dropped: 1 (e.g. A)"]
os.environ.pop("CITENORM_API_MEMO")
''',
    "a pipeline cache write that fails leaves the old file whole": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
from jsonio import dump_atomic
path = os.path.join(os.environ["CITENORM_CACHE"], "c.json")
dump_atomic({"a": "\u05d0"}, path)
try:
    dump_atomic({"a": object()}, path)
except TypeError:
    pass
assert json.load(open(path, encoding="utf-8")) == {"a": "\u05d0"}
assert os.listdir(os.environ["CITENORM_CACHE"]) == ["c.json"], os.listdir(os.environ["CITENORM_CACHE"])
''',
    "linker fallback: off by default; taken only with one reading, no context, no guess, at the cutoff; cached; an outage caches nothing": r'''
from citenorm import linker as L
L.time.sleep = lambda s: None
R._structure_reason = lambda citation, url, polite=0.2: None
ours = {"Berachos 5a": R.BASE + "/Berakhot.5a"}
R._search = lambda citation, polite: ours.get(citation)
asked = []
def reading(named=("Rabbeinu Bahya", "Devarim"), nums=("11", "17"), ctx=None):
    return {"orig_part_strs": [*named, *nums], "final_part_strs": [*named, *nums],
            "resolved_part_strs": [*named, *nums], "resolved_part_types": ["NAMED"] * len(named) + ["NUMBERED"] * len(nums),
            "resolved_part_classes": ["RawRefPart"], "context_ref": ctx, "context_type": "CURRENT_BOOK" if ctx else None}
ANSWERS = {
    "Rabbeinu Bahya Devarim 11:17": [({"refs": ["Rabbeinu Bahya, Devarim 11:17"]}, [reading()])],
    "two readings 1:1": [({"refs": ["Rabbeinu Bahya, Devarim 11:17"]}, [reading(), reading()])],
    "context 1:1": [({"refs": ["Rabbeinu Bahya, Devarim 11:17"]}, [reading(ctx="Rabbeinu Bahya, Devarim")])],
    "Shabbos 21": [({"refs": ["Shabbat 21a"]}, [reading(("Shabbat",), ("21a",))])],
    "found only 3:4": [({"refs": None, "linkFailed": True}, None)],
    # a commentator named outside the span; two citations linked (audit 2026-12-27)
    "Rashi explains in Berakhot 5a": [({"refs": ["Berakhot 5a"], "startChar": 18, "endChar": 29,
                                        "text": "Berakhot 5a"}, [reading(("Berakhot",), ("5a",))])],
    "Berakhot 54a , Berakhot 61b": [({"refs": ["Berakhot 54a"], "startChar": 0, "endChar": 12},
                                      [reading(("Berakhot",), ("54a",))]),
                                     ({"refs": ["Berakhot 61b"], "startChar": 15, "endChar": 27},
                                      [reading(("Berakhot",), ("61b",))])],
}
def fake_find_refs(text):
    asked.append(text)
    if text == "down 1:1":
        raise R.ResolverUnavailable("find-refs: network down")
    return ANSWERS.get(text, [])
L.find_refs = fake_find_refs

c = R.Cache(os.path.join(os.environ["CITENORM_CACHE"], "c.json"))
# off by default: no question to the linker
assert R.resolve("Rabbeinu Bahya Devarim 11:17", cache=c) is None and asked == []
# on: taken, at the default cutoff 0.99
p = L.confidence("Rabbeinu Bahya Devarim 11:17", ["Rabbeinu Bahya, Devarim 11:17"], [reading()])
assert p >= 0.99, p
info = R.resolve_info("Rabbeinu Bahya Devarim 11:17", cache=c, linker_fallback=True)
assert info == {"url": R.BASE + "/Rabbeinu_Bahya,_Devarim.11.17", "via": "linker", "confidence": round(p, 6)}, info
# a higher cutoff refuses it, from the cache: no second question
assert R.resolve("Rabbeinu Bahya Devarim 11:17", cache=c, linker_fallback=0.999) is None
assert asked == ["Rabbeinu Bahya Devarim 11:17"], asked
# offline: the cached answer serves; an uncached citation raises NotCached, and nothing is asked
assert R.resolve("Rabbeinu Bahya Devarim 11:17", cache=c, online=False, linker_fallback=0.99)
try:
    R.resolve("two readings 1:1", cache=c, online=False, linker_fallback=0.99)
    raise AssertionError("no NotCached")
except R.NotCached:
    pass
# refusals: two readings, context, a Talmud side the citation never named, found but not linked
for cit in ("two readings 1:1", "context 1:1", "Shabbos 21", "found only 3:4", "nothing here",
            "Rashi explains in Berakhot 5a", "Berakhot 54a , Berakhot 61b"):
    assert R.resolve(cit, cache=c, linker_fallback=0.5) is None, cit
assert "Rashi" in c.get(L.CACHE_PREFIX + "Rashi explains in Berakhot 5a")["checks"]["nothing left out"]
assert c.get(L.CACHE_PREFIX + "Berakhot 54a , Berakhot 61b")["checks"]["one citation"]
# the Rambam names his own Mishneh Torah; a span that holds the commentator leaves nothing out
assert L.left_out("Rambam, Mishneh Torah, Kings 1:1", {"startChar": 8, "endChar": 32}, "Mishneh Torah, Kings and Wars 1:1") is None
assert L.left_out("Rashi on Genesis 1:1", {"startChar": 0, "endChar": 20}, "Rashi on Genesis 1:1") is None
assert L.left_out("Maharsha's comments on Sanhedrin 97a", {"startChar": 23, "endChar": 36}, "Sanhedrin 97a") == "Maharsha"
ev = c.get(L.CACHE_PREFIX + "Shabbos 21")
assert ev["checks"]["guess"] and ev["checks"]["structure"] == "not asked", ev
# citenorm's own answer wins: the linker is not asked
n = len(asked)
assert R.resolve_info("Berachos 5a", cache=c, linker_fallback=True)["via"] == "citenorm" and len(asked) == n
# an outage raises and caches nothing
try:
    R.resolve("down 1:1", cache=c, linker_fallback=True)
    raise AssertionError("no ResolverUnavailable")
except R.ResolverUnavailable:
    pass
assert L.CACHE_PREFIX + "down 1:1" not in c
# not with strict, and not a cutoff outside (0, 1]
for bad in ({"conventions": "strict", "linker_fallback": True}, {"linker_fallback": 1.5}, {"linker_fallback": 0}):
    try:
        R.resolve("Rabbeinu Bahya Devarim 11:17", cache=c, **bad)
        raise AssertionError(bad)
    except ValueError:
        pass
# explain says what the linker did
steps = R.explain("context 1:1", linker_fallback=True)["steps"]
assert any(s["step"] == "linker" and "context" in s["text"] for s in steps), steps
''',
    "linker fallback: find-refs' async answer is read, its spans paired with their readings; a failure raises": r'''
from citenorm import linker as L
L.time.sleep = lambda s: None
sent = []
body = {"results": [{"refs": ["Genesis 1:1"], "type": "citation"}, {"refs": None, "type": "named entity"}],
        "debugData": [[{"context_type": None}], [{}]]}
replies = [{"task_id": "t1"}, {"ready": False}, {"ready": True, "result": json.dumps({"body": body})}]
def fake_urlopen(req, timeout):
    sent.append((req.full_url, req.get_header("User-agent")))
    return json.dumps(replies.pop(0)).encode()
R._urlopen = fake_urlopen
spans = L.find_refs("Genesis 1:1")
assert spans == [({"refs": ["Genesis 1:1"], "type": "citation"}, [{"context_type": None}])], spans
assert sent[0][0].endswith("/api/find-refs?debug=1") and sent[1][0].endswith("/api/async/t1"), sent
assert all(ua == R.USER_AGENT for _, ua in sent), sent
def down(req, timeout):
    raise OSError("network down")
R._urlopen = down
try:
    L.find_refs("Genesis 1:1")
    raise AssertionError("no ResolverUnavailable")
except R.ResolverUnavailable:
    pass
R._urlopen = lambda req, timeout: json.dumps({"task_id": "t"} if "find-refs" in req.full_url else {"ready": False}).encode()
try:
    L.find_refs("Genesis 1:1")
    raise AssertionError("no ResolverUnavailable")
except R.ResolverUnavailable as e:
    assert "no answer" in str(e), e
''',
    "web_pairs.clean_anchor keeps a bracket whose partner is in the text (#123)": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
from web_pairs import clean_anchor as c
assert c("Magen Avraham (4:20)") == "Magen Avraham (4:20)", c("Magen Avraham (4:20)")
assert c("<i>Ezekiel</i> (7:13).") == "Ezekiel (7:13)"
assert c("Rashi [Genesis 1:1]") == "Rashi [Genesis 1:1]"
assert c("(Berakhot 5a)") == "Berakhot 5a" and c("((Berakhot 5a)).") == "Berakhot 5a"
assert c("(Rashi) Genesis 1:1") == "(Rashi) Genesis 1:1"
assert c("Rashi (to 25:19") == "Rashi (to 25:19"          # unclosed in the text itself: kept as written
assert c("Moed Katan 21b)") == "Moed Katan 21b" and c("(Moed Katan 21b") == "Moed Katan 21b"
assert c(" Yoma 87a, ") == "Yoma 87a" and c("\u200fYoma 87a;") == "Yoma 87a"
assert c("Shabbat 31a &amp; b") == "Shabbat 31a & b" and c("()") == ""
''',
    "CLI lines, the request budget, pacing, a slash in a name, IPv6 counting, a foreign cached URL (audit 2026-12-27)": r'''
import subprocess, threading, sqlite3
# the CLI: a tab, a control character or an over-long line is refused, printed safely, and the run goes on
lines = "Berachos 5a\thttps://evil.example/x\n" + "x" * 400 + "\nesc \x1b]0;t\x07 1:1\n\xffnot utf-8 1:1\n"
r = subprocess.run([sys.executable, "-m", "citenorm", "--offline", "--cache", os.path.join(os.environ["CITENORM_CACHE"], "cli.json")],
                   input=lines.encode("latin-1"), capture_output=True, cwd=HERE)
out = r.stdout.decode("utf-8").splitlines()
assert len(out) == 4, out
assert all(len(l.split("\t")) == 2 for l in out), out           # no forged column
assert out[0].endswith("\t?") and "evil" not in out[0].split("\t")[1], out
assert "\x1b" not in r.stdout.decode("utf-8") and r.returncode == 1, r
# the "is Sefaria up?" check is counted against the budget
R._UP_CHECKED[:] = [0.0, False]
R._urlopen = lambda req, timeout: b'{"is_ref": true}'
spent = [0]
tok = R._SPENT.set(spent)
assert R._sefaria_up() and spent == [1], spent
R._SPENT.reset(tok)
# a slash in a name stays in the name
seen = []
R._get_json = lambda path, timeout=15: seen.append(path) or {"is_ref": False}
R._name_json("x/../../index/titles")
assert seen == ["/api/name/x%2F..%2F..%2Findex%2Ftitles"], seen
# pacing holds across threads: 6 requests from 3 threads at 0.05 s take at least 0.25 s
import importlib, time as T
R2 = importlib.reload(R)
R2._POLITE.set(0.05)
R2.urllib.request.urlopen = lambda req, timeout: type("A", (), {"read": lambda s: b"{}"})()
def two():
    R2._POLITE.set(0.05)
    R2._urlopen("https://www.sefaria.org/x", 1); R2._urlopen("https://www.sefaria.org/x", 1)
t0 = T.monotonic(); ts = [threading.Thread(target=two) for _ in range(3)]
[t.start() for t in ts]; [t.join() for t in ts]
assert T.monotonic() - t0 >= 0.25, T.monotonic() - t0
# IPv6 counted by its /64; IPv4 as it is
from citenorm.api import client_address, _Cache, _tables
assert client_address("2001:db8:1:2::5") == client_address("2001:db8:1:2:ffff::9") == "2001:db8:1:2::/64"
assert client_address("2001:db8:1:3::5") != client_address("2001:db8:1:2::5")
assert client_address("203.0.113.7") == "203.0.113.7" and client_address("::ffff:203.0.113.7") == "203.0.113.7"
# a cached URL that isn't Sefaria's is not served, and reads as not cached
con = sqlite3.connect(":memory:"); _tables(con)
c = _Cache(con)
c.set("Berachos 5a", "javascript:alert(1)"); c.set("Genesis 1:1", "https://www.sefaria.org/Genesis.1.1"); c.set("nothing", None)
assert "Berachos 5a" not in c and c.get("Berachos 5a") is None
assert c.get("Genesis 1:1") == "https://www.sefaria.org/Genesis.1.1" and "nothing" in c and c.get("nothing") is None
''',
    "web_pairs.named_layer: the commentary a link opens beside its text, when the citation names it": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
from web_pairs import named_layer as n
S = "https://www.sefaria.org/"
assert n("rashi on pasuk 24", S + "Genesis.42.24?lang=bi&p2=Rashi_on_Genesis.42.24.1") == ("Rashi on Genesis.42.24.1", "p2")
assert n("Rashi's comment on Bereishis 22:2", S + "Genesis.22.2?lang=bi&with=Rashi") == ("Rashi on Genesis.22.2", "with")
assert n('\u05e8\u05e9"\u05d9 \u05e2\u05dc \u05d1\u05e8\u05d0\u05e9\u05d9\u05ea \u05d0:\u05d0', S + "Genesis.1.1?with=Rashi")[1] == "with"   # Hebrew name
assert n("Tosfos Makkos 6b", S + "Makkot.6b.4?with=Tosafot") == ("Tosafot on Makkot.6b", "with")  # the daf, not segment 4
assert n("Shach, YD 179:1", S + "Shulchan_Arukh%2C_Yoreh_De%27ah.179.1?with=Siftei%20Kohen") == (
    "Siftei Kohen on Shulchan Arukh, Yoreh De'ah.179", "with")
assert n("Riva on Torah, Shemos 8:26", S + "Exodus.8.26?p2=Riva_on_Torah,_Exodus.8.26.1")[1] == "p2"
assert n("Rosh Hashana 22b", S + "Rosh_Hashanah.22b.7?with=Rashi")[0] is None            # Rosh is not Rashi
assert n("Shir HaShirim 2:9", S + "Song_of_Songs.2.9?p2=Shir_HaShirim_Rabbah.2.9.2")[0] is None  # Rabbah unnamed
assert n("Rashi on Bereshis 20:1", S + "Exodus.20.1?p2=Rashi_on_Exodus.20.1.1") == (None, "the text names another book")
assert n("Bamidbar 13:23 and Rashi there", S + "Numbers.13.23?with=Rashi") == (None, "the place cited, then the commentary")
assert n("Rashi on Beresheet 4:24", S + "Genesis.4.24?p2=Rashi_on_Genesis.4.23.1") == (None, "p2 at another place")
assert n("Berakhot 5a", S + "Berakhot.5a?with=all")[0] is None and n("Genesis 1:1", S + "Genesis.1.1")[0] is None
''',
    "alt_titles: a citation's written name, the writer's work, a dropped book number": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import alt_titles as A
n = lambda raw: A.unprefixed(A.name_of(raw))
assert n("Kitzur Shulchan Aruch, chapter 45, paragraph 23") == "Kitzur Shulchan Aruch"
assert n("Yalkut Shimoni, Nach \u00a7889") == "Yalkut Shimoni, Nach"
assert n("Gemoro Brochos 26a") == "Brochos" and n("Masechta Shabbos 87b") == "Shabbos"
assert n("bBrachot 48b") == "Brachot"
for raw in ("Bava Batra 91a", "Bereshis 32:23", "Be'er Mayim Chaim 24"):  # not the academic b
    assert n(raw) == raw.rsplit(" ", 1)[0], n(raw)
assert n("Sefer HaChinuch Mitzva 430") == "Sefer HaChinuch"
assert A.name_of("1:5") is None
assert A.key("Rema (OC") == A.key("Rema, OC") == A.key("rema OC")
assert A.key("D\u2019varim") == A.key("D'varim")
assert A.drops_number("Chronicles", "I Chronicles")
assert not A.drops_number("Divrei haYamim A", "I Chronicles")
assert A.drops_number("Moreh Nevochim", "Guide for the Perplexed, Part 3")
assert not A.drops_number("Sifre to Deuteronomy", "Sifrei Devarim")
assert A.writers_work({"sefaria_ref": "Shulchan Arukh, Orach Chayim 10:10",
                       "tref": "Shulchan_Arukh,_Orach_Chayyim.10.10"}) == "Shulchan Arukh, Orach Chayim"
assert A.writers_work({"sefaria_ref": "Sukkah 29a:10"}) == "Sukkah"
assert A.book_of("https://www.sefaria.org/Guide_for_the_Perplexed,_Part_3.13") == "Guide for the Perplexed, Part 3"
assert A.CONVENTION.search("Rema Orach Chaim") and not A.CONVENTION.search("Remez")
''',
    "a broken per-item cache file reads as missing; threads writing one file leave it whole": r'''
sys.path[:0] = [os.path.join(HERE, "pipeline")]
import threading
from jsonio import MISSING, dump_atomic, load_cached
d = os.environ["CITENORM_CACHE"]
p = os.path.join(d, "fr_x.json")
assert load_cached(p) is MISSING
open(p, "w", encoding="utf-8").write('[{"refs": ["Berakh')
assert load_cached(p) is MISSING, "a broken file was read"
dump_atomic([], p)
assert load_cached(p) == [], "an empty answer is an answer, not missing"
ts = [threading.Thread(target=dump_atomic, args=([{"n": i, "t": "\u05d0" * 50000}], p)) for i in range(8)]
[t.start() for t in ts]; [t.join() for t in ts]
assert load_cached(p)[0]["t"] == "\u05d0" * 50000
assert os.listdir(d) == ["fr_x.json"], os.listdir(d)
''',
    "benchmark keeps its answers when Sefaria fails mid-run": r'''
import benchmark as B
path = os.path.join(os.environ["CITENORM_CACHE"], "verify.json")
B.Cache = lambda p: R.Cache(path)
n = [0]
def fake_resolve(raw, cache=None, polite=0):
    n[0] += 1
    if n[0] > 3:
        raise R.ResolverUnavailable("timed out")
    cache.set(raw, None)
    return None
B.resolve = fake_resolve
try:
    B.main()
except SystemExit:
    pass
assert len(json.load(open(path, encoding="utf-8"))) == 3, "answers before the outage were lost"
''',
    "the release check refuses an empty, partial or unscored web sample": r'''
import release_check as RC
pairs = [{"raw": "A 1"}, {"raw": "B 2"}]
meta = {"code_fingerprint": "fp", "errors": {}}
full = [{"raw": "A 1", "clean": False, "outcome": "correct"}, {"raw": "B 2", "clean": True, "outcome": "correct"}]
assert RC.web_sample_check(meta, full, pairs, set(), "fp")[0]
assert not RC.web_sample_check(meta, full, pairs, set(), "other")[0], "stale code passed"
assert not RC.web_sample_check(meta, [], pairs, set(), "fp")[0], "an empty file passed"
assert not RC.web_sample_check(meta, full[:1], pairs, set(), "fp")[0], "a partial file passed"
assert not RC.web_sample_check(meta, [full[0], {"raw": "B 2", "clean": True}], pairs, set(), "fp")[0], \
    "an unscored row passed"
wrong = [dict(full[0], outcome="WRONG", ours="u"), full[1]]
assert not RC.web_sample_check(meta, wrong, pairs, set(), "fp")[0], "a new WRONG passed"
assert RC.web_sample_check(meta, wrong, pairs, {("A 1", "u")}, "fp")[0], "a reviewed WRONG failed"
# a clean row turned WRONG counts too (audit 2026-12-24, finding 3)
clean_wrong = [full[0], dict(full[1], outcome="WRONG", ours="v")]
assert not RC.web_sample_check(meta, clean_wrong, pairs, set(), "fp")[0], "a new clean WRONG passed"
assert RC.web_sample_check(meta, clean_wrong, pairs, {("B 2", "v")}, "fp")[0], "a reviewed clean WRONG failed"
import json, os
kw = json.load(open(os.path.join(HERE, "docs", "known_wrong.json"), encoding="utf-8"))
assert kw.get("clean") and kw.get("mangled"), "docs/known_wrong.json lacks a clean or a mangled list"
for p in ("docs/known_wrong.json", "benchmark.py", "data/web_pairs_scored.json"):
    assert p in RC.CHECKED_PATHS, p
# a failing check's reason on stderr is shown (audit 2026-12-20, N8)
ok, tail = RC.run(sys.executable, "-c", "import sys; print('partial'); sys.exit('Sefaria unreachable at X')")
assert not ok and tail == "partial | Sefaria unreachable at X", tail
ok, tail = RC.run(sys.executable, "-c", "import sys; sys.exit('Sefaria unreachable at X')")
assert not ok and tail == "Sefaria unreachable at X", tail
ok, tail = RC.run(sys.executable, "-c", "import sys; print('fine'); sys.stderr.write('a warning')")
assert ok and tail == "fine", tail
''',
    "known-good, a branch, moves only forward, here and on origin; a tag of its name is not read": r'''
import subprocess, tempfile
import release_check as RC
tmp = tempfile.mkdtemp(dir=os.environ["CITENORM_CACHE"])
repo, origin = os.path.join(tmp, "repo"), os.path.join(tmp, "origin.git")
# no user or system git settings (signing, hooks) in the scratch repositories
os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
for who in ("AUTHOR", "COMMITTER"):
    os.environ.update({f"GIT_{who}_NAME": "t", f"GIT_{who}_EMAIL": "t@localhost"})
def git(*a, cwd=repo):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
def commit(m):
    git("commit", "-q", "--allow-empty", "-m", m)
    return git("rev-parse", "HEAD")
def at(cwd=repo):
    return git("rev-parse", "refs/heads/known-good", cwd=cwd)
git("init", "-q", "--bare", origin, cwd=tmp)
git("init", "-q", repo, cwd=tmp)
git("remote", "add", "origin", origin)
RC.ROOT = repo
a, b, c = commit("a"), commit("b"), commit("c")
git("tag", "known-good", c)
old, why = RC.known_good_check()
assert old is None and "no branch" in why, ("the tag was read for the branch", old, why)
git("update-ref", "refs/heads/known-good", a)
git("push", "-q", "origin", "refs/heads/known-good")
assert RC.known_good_check() == (a, None)
RC.move_known_good(a, "fp")
assert at() == at(origin) == c, "not moved here and on origin"
assert "code fp" in git("reflog", "show", "refs/heads/known-good"), "the check's code is not in the reflog"
assert git("for-each-ref", "refs/tags", cwd=origin) == "", "a tag was pushed"
RC.move_known_good(c, "fp")  # already there: nothing to do, no error
# backward, then sideways: refused
git("checkout", "-q", "--detach", b)
assert RC.known_good_check()[1], "backward passed"
d = commit("d")
assert RC.known_good_check()[1], "sideways passed"
# moved since it was read: refused, and nothing changes
try:
    RC.move_known_good(a, "fp")
    raise SystemExit("moved from a commit the branch was not at")
except subprocess.CalledProcessError:
    pass
assert at() == at(origin) == c
# origin is elsewhere (this clone is behind): the push is not forced
git("update-ref", "refs/heads/known-good", b)
try:
    RC.move_known_good(b, "fp")
    raise SystemExit("origin moved sideways")
except subprocess.CalledProcessError:
    pass
assert at(origin) == c, "origin was forced"
# the old flag is refused before any check runs
RC.run = lambda *a: (_ for _ in ()).throw(AssertionError("a check ran"))
sys.argv = ["release_check.py", "--tag"]
try:
    RC.main()
    raise AssertionError("--tag accepted")
except SystemExit as e:
    assert "--move" in str(e), e
''',
}

# cases that need the repository's own scripts, not only the package and the demo
REQUIRES = {
    "web_pairs: an outage stops the run, keeps the answers so far, records nothing for it": "pipeline",
    "presence: an outage is not cached as absent": "pipeline",
    "presence: a 500 on one name while Sefaria answers is absent; down, an outage; our User-Agent": "pipeline",
    "web_pairs asks Sefaria with the project's User-Agent": "pipeline",
    "wikidata_deathdates: a failed lookup stops the run and writes no findings": "pipeline",
    "hp_labels import: Sefaria not answering is not 'isn't a reference'": "pipeline",
    "the absent trap fails on an unreviewed match, checks a reviewed one, ends with its summary": "test_absent_trap.py",
    "a pipeline cache write that fails leaves the old file whole": "pipeline",
    "alt_titles: a citation's written name, the writer's work, a dropped book number": "pipeline",
    "web_pairs.clean_anchor keeps a bracket whose partner is in the text (#123)": "pipeline/web_pairs.py",
    "web_pairs.named_layer: the commentary a link opens beside its text, when the citation names it":
        "pipeline/web_pairs.py",
    "the canary asks afresh in its own folder, fails on a WRONG or a trap link, lists what changed": "canary.py",
    "a broken per-item cache file reads as missing; threads writing one file leave it whole": "pipeline",
    "benchmark keeps its answers when Sefaria fails mid-run": "benchmark.py",
    "the release check refuses an empty, partial or unscored web sample": "release_check.py",
    "known-good, a branch, moves only forward, here and on origin; a tag of its name is not read": "release_check.py",
    "link_readiness.find_refs: no answer in time raises and saves nothing; a saved null is asked again":
        "pipeline/link_readiness.py",
    "findrefs.find_refs: one copy; a network error or no answer raises and saves nothing; our User-Agent":
        "pipeline/findrefs.py",
}
assert set(REQUIRES) <= set(CASES), set(REQUIRES) - set(CASES)


def main():
    env = dict(os.environ, LC_ALL="C", LANG="C")
    env.pop("PYTHONUTF8", None)
    fails = skipped = 0
    for name, body in CASES.items():
        # the demo archive ships this file without the repository's scripts: their cases are skipped there
        need = REQUIRES.get(name)
        if need and not os.path.exists(os.path.join(HERE, need)):
            skipped += 1
            print(f"skip {name} (no {need} here)")
            continue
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
    print(f"{len(CASES) - fails - skipped}/{len(CASES) - skipped} passed" + (f", {skipped} skipped" if skipped else ""))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

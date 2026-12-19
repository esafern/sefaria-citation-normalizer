# N1 probe for 12-15 findings 4, 8, 11, 12, 13 and the smaller items "--cache-clear", "_sefaria_up",
# "cache file not an object". Usage: CITENORM_CACHE=<dir with titles.json> python3 -I p03_pipeline_and_gate.py REPO_COPY
# REPO_COPY is a throwaway copy: the benchmark and release-gate checks write files into it.
# Offline: every network call is replaced in-process. Prints PASS (the fix holds) or FAIL per check.
import io, json, os, sys, contextlib, urllib.error, urllib.request, tempfile
root = sys.argv[1]
sys.path[:0] = [root, os.path.join(root, "pipeline")]
os.chdir(root)
res = []
def check(name, ok, detail=""):
    res.append(ok); print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}", flush=True)
def down(*a, **k): raise urllib.error.URLError("probe: no network")
import citenorm.resolve as R
# F4a: web_pairs._name stops the run on an outage instead of answering None ("dead link")
import web_pairs, time
time.sleep = lambda s: None
urllib.request.urlopen = down; web_pairs.urllib.request.urlopen = down; R.urllib.request.urlopen = down
R._UP_CHECKED[:] = [0.0, False]
tmpc = os.path.join(tempfile.mkdtemp(), "nc.json")
try:
    kw = {"path": tmpc} if "path" in web_pairs._name.__code__.co_varnames else {}
    v = web_pairs._name("Berakhot 2a", {}, **kw)
    check("F4 web_pairs._name on an outage", False, f"returned {v!r} (read as not a reference)")
except Exception as e:
    check("F4 web_pairs._name on an outage", type(e).__name__ != "URLError", f"raised {type(e).__name__}")
# F4b: presence.check does not cache an outage
import presence
presence.urllib.request.urlopen = down
cache = {}
r = presence.check("Probe Work", cache=cache, delay=0)
check("F4 presence.check keeps an outage out of the cache", "Probe Work" not in cache, f"{r}")
# F8: benchmark saves answers when Sefaria fails partway
import benchmark
data = json.load(open(os.path.join(root, "data", "citation_dataset.json"), encoding="utf-8"))
seen = [0]
def fake_resolve(raw, cache=None, **k):
    seen[0] += 1
    if seen[0] > 100:
        raise R.ResolverUnavailable("probe outage at citation 101")
    cache.set(raw, None); return None
benchmark.resolve = fake_resolve
from citenorm import code_fingerprint
cpath = os.path.join(root, "pipeline", f"verify_cache.{code_fingerprint()}.json")
if os.path.exists(cpath): os.remove(cpath)
try:
    with contextlib.redirect_stdout(io.StringIO()):
        benchmark.main()
except SystemExit:
    pass
n = len(json.load(open(cpath))) if os.path.exists(cpath) else 0
check("F8 benchmark keeps answers on an outage", n == 100, f"{n} of 100 answers saved")
# F11: the release gate refuses an empty scored sample whose stamp matches the code
import subprocess, release_check
fp = code_fingerprint()
json.dump([], open(os.path.join(root, "data", "web_pairs_scored.json"), "w"))
json.dump({"code_fingerprint": fp, "errors": {}}, open(os.path.join(root, "data", "web_pairs_scored.meta.json"), "w"))
release_check.run = lambda *cmd: (True, "probe: suite skipped")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    try:
        rc = release_check.main()
    except SystemExit as e:
        rc = e.code
check("F11 release gate fails on an empty scored sample", rc not in (0, None), out.getvalue().strip().splitlines()[-1][:90])
# F12: no "4: 2" candidate, and the casing fix keeps "4:2"
from citenorm.rules import candidates
c = candidates("Chovot Halevavot 4:2")
check("F12 spacing keeps 4:2", "Chovot HaLevavot 4:2" in c and not any("4: 2" in x for x in c), str(c[:4]))
# F13: the title list is parsed once per process
import json as J
n = [0]; real = J.load
def counting(*a, **k):
    n[0] += 1; return real(*a, **k)
R.json.load = counting
for _ in range(4): R._load_titles()
R.json.load = real
check("F13 title list parsed once", n[0] <= 1, f"{n[0]} parses for 4 calls")
# smaller: --cache-clear with a bad pattern
from citenorm import cli
err = io.StringIO()
cp = os.path.join(tempfile.mkdtemp(), "c.json"); json.dump({}, open(cp, "w"))
try:
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        rc = cli.main(["--cache", cp, "--cache-clear", "("])
    check("small --cache-clear bad pattern", "Traceback" not in err.getvalue(), f"exit {rc}")
except Exception as e:
    check("small --cache-clear bad pattern", False, f"raised {type(e).__name__}")
# smaller: _sefaria_up asks again after "up" (an outage right after a good check is seen)
calls = [0]
def up_once(req, timeout=None):
    calls[0] += 1
    if calls[0] == 1:
        return io.BytesIO(b'{"is_ref": true}')
    raise urllib.error.URLError("down now")
R.urllib.request.urlopen = up_once
R._UP_CHECKED[:] = [0.0, False]
a = R._sefaria_up(); b = R._sefaria_up()
check("small _sefaria_up not remembered as up", a is True and b is False, f"{a} then {b}")
# smaller: a cache file holding valid JSON that is not an object
cp2 = os.path.join(tempfile.mkdtemp(), "c.json"); open(cp2, "w").write("[]")
try:
    cc = R.Cache(cp2); "x" in cc; cc.set("x", None)
    check("small Cache with a JSON list file", True, "loads clean")
except Exception as e:
    check("small Cache with a JSON list file", False, f"{type(e).__name__}: {e}")
print(json.dumps({"root": root, "pass": sum(res), "fail": len(res) - sum(res)}))

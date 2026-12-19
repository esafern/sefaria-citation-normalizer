# N1 probe (new finding): pipeline/classify_mostwanted.py and refine_mostwanted.py, run today with
# Sefaria unreachable, against the published data/sefaria_most_wanted.json.
# Usage: python3 -I p06_stale_mostwanted.py REPO_COPY   (a throwaway copy: both scripts write into it)
import io, json, os, runpy, sys, time, urllib.error, urllib.request, contextlib
root = sys.argv[1]
pipe = os.path.join(root, "pipeline")
sys.path[:0] = [pipe, root]
def down(*a, **k): raise urllib.error.URLError("probe: no network")
urllib.request.urlopen = down
time.sleep = lambda s: None
target = os.path.join(root, "data", "sefaria_most_wanted.json")
before = json.load(open(target, encoding="utf-8"))
print("before:", sorted(before.keys()), "absent works:", len(before.get("absent_ranked", [])))
# refine_mostwanted reads a key the published file no longer has
try:
    with contextlib.redirect_stdout(io.StringIO()):
        runpy.run_path(os.path.join(pipe, "refine_mostwanted.py"), run_name="__main__")
    print("refine_mostwanted: ran")
except KeyError as e:
    print("refine_mostwanted: KeyError", e)
# classify_mostwanted with Sefaria down
for f in ("work_presence_cache.json",):
    p = os.path.join(pipe, f)
    if os.path.exists(p): os.remove(p)
with contextlib.redirect_stdout(io.StringIO()):
    runpy.run_path(os.path.join(pipe, "classify_mostwanted.py"), run_name="__main__")
after = json.load(open(target, encoding="utf-8"))
cache = json.load(open(os.path.join(pipe, "work_presence_cache.json"), encoding="utf-8"))
print("after classify_mostwanted:", sorted(after.keys()), "absent Hebrew works:",
      len(after.get("hebrew_source_works_absent", [])), "| cached 'err' answers:",
      sum(1 for v in cache.values() if v == "err"))

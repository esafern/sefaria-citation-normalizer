# N1 probe (new finding): pipeline/presence.check on Sefaria's known per-input HTTP 500
# (its issue #4186, which citenorm.resolve and web_pairs._name already read as "not a reference").
# Usage: python3 -I p08_presence_500.py REPO_ROOT
# Stand-in Sefaria: /api/name/Genesis answers; the probed work's name answers HTTP 500.
import io, json, os, sys, urllib.error, urllib.request
root = sys.argv[1]
sys.path[:0] = [root, os.path.join(root, "pipeline")]
import presence
import citenorm.resolve as R
def fake(req, timeout=None):
    url = req.full_url if hasattr(req, "full_url") else req
    if url.endswith("/api/name/Genesis"):
        return io.BytesIO(b'{"is_ref": true}')
    raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, io.BytesIO(b""))
presence.urllib.request.urlopen = fake
R.urllib.request.urlopen = fake
print("Sefaria up (citenorm's own check):", R._sefaria_up())
cache = {}
for i in range(3):
    r = presence.check("Probe Work Whose Name Crashes Sefaria", cache=cache, delay=0)
    print(f"run {i + 1}: present={r['present']!r} cached={'Probe Work Whose Name Crashes Sefaria' in cache}")
print("test_absent_trap.py and build_final.py read present=None as 'unreachable, rerun later'.")

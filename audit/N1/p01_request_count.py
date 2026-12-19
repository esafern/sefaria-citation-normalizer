# N1 probe for 12-15 finding 1: how many requests to Sefaria one demo-sized citation makes.
# Usage: python3 -I p01_request_count.py REPO_ROOT MODE CITATION...
#   MODE none   - a stand-in Sefaria that never matches and suggests nothing (the 12-15 stand-in)
#   MODE suggest - never matches, but every /api/name answer offers 5 ref completions
# No network: urllib.request.urlopen is replaced in-process. Needs CITENORM_CACHE with a titles.json.
import io, json, sys, time, signal, urllib.parse
root, mode, cits = sys.argv[1], sys.argv[2], sys.argv[3:]
sys.path.insert(0, root)
import citenorm.resolve as R
from citenorm import rules
calls = []
class Resp(io.BytesIO):
    pass
def fake_urlopen(req, timeout=None):
    url = req.full_url if hasattr(req, "full_url") else req
    calls.append(url)
    path = urllib.parse.unquote(url.split("sefaria.org", 1)[-1])
    if path.startswith("/api/name/"):
        q = path[len("/api/name/"):]
        if q == "Genesis":
            return Resp(json.dumps({"is_ref": True, "url": "Genesis", "ref": "Genesis"}).encode())
        d = {"is_ref": False, "completions": [], "completion_objects": []}
        if mode == "suggest":
            d["completion_objects"] = [{"type": "ref", "title": f"{q} Zz{i}", "key": f"{q} Zz{i}"} for i in range(5)]
            d["completions"] = [f"{q} Zz{i}" for i in range(5)]
        return Resp(json.dumps(d).encode())
    return Resp(json.dumps({}).encode())
R.urllib.request.urlopen = fake_urlopen
def alarm(*_): raise TimeoutError
signal.signal(signal.SIGALRM, alarm)
for c in cits:
    calls.clear()
    t = time.time()
    signal.alarm(60)
    try:
        n = len(rules.candidates(c))
        tc = time.time() - t
        url = R.resolve(c, polite=0)
        status = f"url={url}"
    except TimeoutError:
        status, n, tc = "TIMEOUT 60s", None, None
    finally:
        signal.alarm(0)
    print(json.dumps({"citation": c, "len": len(c), "mode": mode, "candidates": n,
                      "cand_seconds": None if tc is None else round(tc, 2),
                      "requests": len(calls), "total_seconds": round(time.time() - t, 2), "status": status}))

# N1 probe for 12-15 findings 2, 3, 5, 7, 10, 17 and the smaller items "HEAD body" and "salt".
# Usage: CITENORM_CACHE=<dir with titles.json> python3 -I p02_servers.py REPO_ROOT SCRATCH_DIR
# Offline: the resolver is replaced in-process. Prints one line per check: PASS (the fix holds) or FAIL.
import io, json, os, sys, importlib, contextlib
root, scratch = sys.argv[1], sys.argv[2]
os.makedirs(scratch, exist_ok=True)
os.environ["CITENORM_DEMO_DATA"] = os.path.join(scratch, "demo")
os.environ["CITENORM_API_DATA"] = os.path.join(scratch, "api")
os.environ.pop("CITENORM_DEMO_SALT", None); os.environ.pop("CITENORM_API_SALT", None)
sys.path[:0] = [root, os.path.join(root, "demo")]
import citenorm
from citenorm import code_fingerprint
import citenorm.api as api
app = importlib.import_module("app")
res = []
def check(name, ok, detail=""):
    res.append((name, ok)); print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
def call(application, environ):
    out = {}
    def sr(status, headers): out["status"], out["headers"] = status, headers
    env = {"REQUEST_METHOD": "GET", "PATH_INFO": "/", "QUERY_STRING": "", "REMOTE_ADDR": "203.0.113.9",
           "wsgi.errors": io.StringIO(), "wsgi.input": io.BytesIO(b"")}
    env.update(environ)
    body = b"".join(application(env, sr))
    return out["status"], dict(out["headers"]), body, env["wsgi.errors"]
# F2: demo cache named after the code version
check("F2 demo cache keyed by code version", code_fingerprint() in os.path.basename(app.DB), os.path.basename(app.DB))
# F3: a bug in the resolver is logged and not blamed on Sefaria (demo and API)
def boom(*a, **k): raise TypeError("probe bug")
app._resolve_common = boom
err = io.StringIO()
with contextlib.redirect_stderr(err):
    st, h, body, _ = call(app.application, {"PATH_INFO": "/api/resolve", "QUERY_STRING": "q=Probe+Bug+1"})
d = json.loads(body)
check("F3 demo logs a crash", "TypeError" in err.getvalue() and "Sefaria" not in d.get("error", ""),
      f"{st} {d.get('error')!r}; stderr {len(err.getvalue())} bytes")
api._resolve_common = boom
st, h, body, errs = call(api.application, {"PATH_INFO": "/v1/resolve", "QUERY_STRING": "q=Probe+Bug+2"})
check("F3 API logs a crash", st.startswith("500") and "TypeError" in errs.getvalue(), f"{st}; wsgi.errors {len(errs.getvalue())} bytes")
# F5: body checks
for raw in (b"[]", b'"x"', b"null"):
    st, h, body, _ = call(api.application, {"PATH_INFO": "/v1/resolve", "REQUEST_METHOD": "POST",
                                             "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw)})
    check(f"F5 API body {raw.decode()} is a 400", st.startswith("400"), st)
big = b'{"citations": [], "pad": "' + b"x" * 400000 + b'"}'
st, h, body, _ = call(api.application, {"PATH_INFO": "/v1/resolve", "REQUEST_METHOD": "POST",
                                         "CONTENT_LENGTH": "-1", "wsgi.input": io.BytesIO(big)})
check("F5 API Content-Length -1 refused", st.startswith("413"), st)
# F7: /cite redirect
st, h, body, _ = call(app.application, {"PATH_INFO": "", "SCRIPT_NAME": "/cite"})
check("F7 /cite -> /cite/", st.startswith("301") and h.get("Location") == "/cite/", f"{st} {h.get('Location')}")
# F10: one cache and limiter for both
check("F10 demo uses the API's limiter and display_ref",
      getattr(app, "_take", None) is getattr(api, "_take", 1) and getattr(app, "display_ref", None) is getattr(api, "display_ref", 1))
# F17: API drops answers of older code versions
import sqlite3
os.makedirs(api.DATA, exist_ok=True)
con = sqlite3.connect(api.DB); con.execute("CREATE TABLE IF NOT EXISTS answers (fp TEXT, citation TEXT, url TEXT, t REAL, PRIMARY KEY (fp, citation))")
con.execute("INSERT OR REPLACE INTO answers VALUES ('oldcode', 'x', NULL, 0)"); con.commit(); con.close()
if hasattr(api, "_PRUNED"): api._PRUNED.clear()
api._db().close()
n = sqlite3.connect(api.DB).execute("SELECT count(*) FROM answers WHERE fp='oldcode'").fetchone()[0]
check("F17 API prunes old-code rows", n == 0, f"{n} old rows left")
# smaller: HEAD gets no body (demo and API)
st, h, body, _ = call(app.application, {"REQUEST_METHOD": "HEAD", "PATH_INFO": "/api/health"})
check("small HEAD body (demo)", body == b"", f"{len(body)} bytes")
# smaller: salt not derived from the data path
import hashlib
check("small demo salt not derived from the path", app.SALT != hashlib.sha256(app.DATA.encode()).hexdigest())
print(json.dumps({"root": root, "pass": sum(ok for _, ok in res), "fail": sum(not ok for _, ok in res)}))

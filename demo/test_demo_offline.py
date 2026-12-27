#!/usr/bin/env python3
"""Offline checks of the demo app (no network): the per-visitor limit can't be dodged
with X-Forwarded-For, and the page and static files are served with the right headers.

Run: python3 demo/test_demo_offline.py
"""
import os
import sys
import tempfile

os.environ["CITENORM_DEMO_DATA"] = tempfile.mkdtemp(prefix="citenorm_demo_test_")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402

fails = []

# a cached answer, so no request goes to Sefaria
con = app._db()
app._Cache(con).set("Berachos 5a", "https://www.sefaria.org/Berakhot.5a")
con.close()


def call(path, query="", remote="198.51.100.7", xff=None, method="GET"):
    env = {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query, "REMOTE_ADDR": remote}
    if xff:
        env["HTTP_X_FORWARDED_FOR"] = xff
    out = {}

    def start(status, headers):
        out["status"], out["headers"] = status, dict(headers)
    body = b"".join(app.application(env, start))
    return out["status"], out["headers"], body


# 1. a spoofed X-Forwarded-For per request must not reset the visitor's count. The limit counts by
#    the minute: the clock is held still while the calls are counted, or a run across a minute's
#    end splits them between two counts (GitHub's run for bea4941 did, 2026-12-27)
import time as _time  # noqa: E402
import citenorm.api as _api  # noqa: E402


class _StillClock:
    def __init__(self, t):
        self.t = t

    def time(self):
        return self.t

    def __getattr__(self, name):
        return getattr(_time, name)


_real_time, _api.time = _api.time, _StillClock(_time.time() // 60 * 60 + 1)
codes = [call("/api/resolve", "q=Berachos%205a", xff=f"203.0.113.{i % 250}")[0][:3]
         for i in range(app.PER_IP_ALL + 5)]
_api.time = _real_time
if "429" not in codes:
    fails.append("per-visitor limit dodged with X-Forwarded-For")
# 2. another real address is counted separately
if call("/api/resolve", "q=Berachos%205a", remote="198.51.100.8")[0][:3] != "200":
    fails.append("a different REMOTE_ADDR was limited")
# 3. headers: the page is never cached, images may be
st, h, _ = call("/")
if not st.startswith("200") or h.get("Cache-Control") != "no-cache":
    fails.append(f"page headers: {st} {h.get('Cache-Control')}")
st, h, _ = call("/static/powered-by-sefaria-white.png")
if not st.startswith("200") or h.get("Content-Type") != "image/png":
    fails.append(f"badge: {st} {h.get('Content-Type')}")
# 4. no path traversal
if not call("/static/../app.py")[0].startswith("404"):
    fails.append("path traversal")

# 5. the reason for an unlinked citation: off by default; with CITENORM_DEMO_REASONS=1 it is the
#    resolver's own first refusal, and it is kept for the next visitor (answers come from the cache)
from citenorm import resolve as R  # noqa: E402
def fake_common(q, cache=None, polite=0):
    R._note("rejected", "Sefaria suggested 'I Samuel' for 'Shmuel': rejected, it adds 'I'")
    cache.set(q, None)
    return None
app._resolve_common = fake_common
obj, _ = app.resolve_one("Shmuel 23:8", "common", "198.51.100.20")
if "reason" in obj:
    fails.append("a reason was shown with CITENORM_DEMO_REASONS off")
app.SHOW_REASONS = True
obj, _ = app.resolve_one("Shmuel 23:9", "common", "198.51.100.21")
if "adds 'I'" not in obj.get("reason", ""):
    fails.append(f"no reason with CITENORM_DEMO_REASONS on: {obj}")
obj, _ = app.resolve_one("Shmuel 23:9", "common", "198.51.100.22")
if not obj.get("cached") or "adds 'I'" not in obj.get("reason", ""):
    fails.append(f"the reason was lost for a cached answer: {obj}")
# a search stopped by the request budget says so, ahead of any refusal seen before the stop (0.4.0)
if app._reason([{"step": "rejected", "text": "it adds 'I'"},
                {"step": "budget", "text": "stopped after 150 requests to Sefaria"}]) \
        != "stopped after 150 requests to Sefaria":
    fails.append("the request budget's stop is not the reason shown")

# 7. mounted at /cite, a request for /cite is sent to /cite/ (the page's links are relative); with no
#    mount, an empty path is the page (audit 2026-12-15, finding 7)
seen = {}
body = app.application({"REQUEST_METHOD": "GET", "PATH_INFO": "", "SCRIPT_NAME": "/cite"},
                       lambda s, h: seen.update(status=s, headers=dict(h)))
if not seen["status"].startswith("301") or seen["headers"].get("Location") != "/cite/":
    fails.append(f"/cite not sent to /cite/: {seen}")
body = app.application({"REQUEST_METHOD": "GET", "PATH_INFO": ""}, lambda s, h: seen.update(status=s))
if not seen["status"].startswith("200"):
    fails.append(f"an empty path with no mount is not the page: {seen['status']}")

# 8. a crash is not blamed on Sefaria, and its traceback reaches the error log; an outage is
#    still "Sefaria didn't answer" (audit 2026-12-15, finding 3)
import contextlib, io  # noqa: E401,E402
def crash(q, cache=None, polite=0):
    raise TypeError("a bug")
def outage(q, cache=None, polite=0):
    raise R.ResolverUnavailable("timed out")
app._resolve_common = crash
err = io.StringIO()
with contextlib.redirect_stderr(err):
    obj, _ = app.resolve_one("Crash 1:1", "common", "198.51.100.30")
if "Sefaria" in obj.get("error", "") or "TypeError: a bug" not in err.getvalue():
    fails.append(f"a crash: {obj}, logged {err.getvalue()[-80:]!r}")
app._resolve_common = outage
obj, _ = app.resolve_one("Outage 1:1", "common", "198.51.100.31")
if "Sefaria didn't answer" not in obj.get("error", ""):
    fails.append(f"an outage: {obj}")

# 9. with no CITENORM_DEMO_SALT, the salt is random, private and kept: not derived from the
#    data folder's path, which anyone can guess (audit 2026-12-15)
import hashlib, stat  # noqa: E401,E402
salt_file = os.path.join(app.DATA, "salt")
if "CITENORM_DEMO_SALT" not in os.environ:
    if (app.SALT == hashlib.sha256(app.DATA.encode()).hexdigest() or len(app.SALT) < 32
            or not os.path.exists(salt_file) or open(salt_file).read().strip() != app.SALT
            or stat.S_IMODE(os.stat(salt_file).st_mode) != 0o600
            or app.salt(app.DATA, "CITENORM_DEMO_SALT") != app.SALT):
        fails.append("the default salt is guessable, not kept, or readable by others")

# 10. check_demo.py asks a citation once more only when Sefaria didn't answer (never cached: a cold
#     first run met Sefaria not answering, girsa-demo-operator 2026-12-18), prints the error, and still
#     fails when the second answer is an error too; the app's own fault fails at once
import check_demo  # noqa: E402
app._resolve_common = outage
obj, _ = app.resolve_one("Outage 2:2", "common", "198.51.100.32")
if check_demo.NO_ANSWER != app.NO_ANSWER or obj.get("error") != check_demo.NO_ANSWER:
    fails.append(f"check_demo's NO_ANSWER differs from the app's outage answer: {obj}")
def answers(*seq):
    it = iter(seq)
    return lambda base, path: next(it)
ERR = {"status": "error", "error": check_demo.NO_ANSWER}
BUG = {"status": "error", "error": "something went wrong"}
OK = {"status": "linked", "ref": "Berakhot 5a"}
waits = []
ok, line = check_demo.check_one("x/", "Berachos 5a", "common", "linked", "Berakhot 5a",
                                fetch=answers(ERR, OK), wait=waits.append)
if not ok or waits != [check_demo.RETRY_WAIT] or "Sefaria didn't answer" not in line:
    fails.append(f"check_demo: no retry after an error: {ok} {waits} {line}")
ok, line = check_demo.check_one("x/", "Berachos 5a", "common", "linked", "Berakhot 5a",
                                fetch=answers(ERR, ERR), wait=lambda s: None)
if ok or "Sefaria didn't answer" not in line:
    fails.append(f"check_demo: two errors passed, or no error text: {line}")
ok, line = check_demo.check_one("x/", "Berachos 5a", "common", "linked", "Berakhot 5a",
                                fetch=answers(OK), wait=lambda s: fails.append("waited on a good answer"))
if not ok:
    fails.append(f"check_demo: a good answer failed: {line}")
waits = []
ok, line = check_demo.check_one("x/", "Berachos 5a", "common", "linked", "Berakhot 5a",
                                fetch=answers(BUG, OK), wait=waits.append)
if ok or waits or "something went wrong" not in line:
    fails.append(f"check_demo: the app's own error was retried or passed: {ok} {waits} {line}")

# 10b. an HTTP error from the demo (a 429) is a FAIL line, not a traceback; --version is compared
#      with the health answer (audit 2026-12-20, N7)
import io, contextlib, urllib.error, urllib.parse  # noqa: E401,E402
def too_many(req, timeout=120):
    raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, None)
r429 = check_demo.get("http://x/", "api/resolve?q=a", opener=too_many)
raw429 = check_demo.get("http://x/", "", raw=True, opener=too_many)
ok, line = check_demo.check_one("x/", "Berachos 5a", "common", "linked", "Berakhot 5a",
                                fetch=lambda b, p: r429, wait=lambda s: None)
if ok or "429" not in line or raw429[0] != 429:
    fails.append(f"check_demo: a 429 passed or lost its code: {r429} {raw429} {line}")
_real_get = check_demo.get
def fake_get(base, path, raw=False):
    if path == "api/health":
        return {"ok": True, "version": "0.3.0"}
    if raw:
        ct = "image/png" if path.startswith("static/") else "text/html"
        return 200, ct, b"Citation linker for Sefaria"
    q = urllib.parse.parse_qs(path.split("?", 1)[1])
    want = {(c, v): (s, ref) for c, v, s, ref in check_demo.EXPECT}[(q["q"][0], q["conventions"][0])]
    return {"status": want[0], "ref": want[1]}
check_demo.get = fake_get
for argv, want in ((["http://x/"], 0), (["http://x/", "--version", "0.3.0"], 0),
                   (["http://x/", "--version", "0.4.0"], 1), (["http://x/", "--version"], 2)):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        got = check_demo.main(argv)
    if got != want:
        fails.append(f"check_demo.main({argv}): exit {got}, expected {want}")
check_demo.get = _real_get

# 6. the answer cache is named after the resolver's code, so a deploy with changed rules shows no
#    answer cached by older code (audit 2026-12-15, finding 2)
from citenorm import code_fingerprint  # noqa: E402
if os.path.basename(app.DB) != f"demo.{code_fingerprint()}.sqlite3":
    fails.append(f"the answer cache is not per code version: {app.DB}")

# 8. HEAD: GET's status and headers, no body (audit 2026-12-15, a smaller item)
for p in ("/", "/api/health"):
    g, h = call(p), call(p, method="HEAD")
    if h[0] != g[0] or h[2] != b"" or h[1].get("Content-Length") != g[1].get("Content-Length"):
        fails.append(f"HEAD {p}: {h[0]}, {len(h[2])} body bytes, Content-Length {h[1].get('Content-Length')}")

# 7. lines the page does not look up (past the first 20, or after a 429) are counted on the page,
#    not dropped silently (audit 2026-12-24, finding 2; tried in headless Chrome with a stand-in fetch)
page = call("/")[2].decode("utf-8")
for needle in ('id="left"', "var MAX_LINES = 20", "slice(0, MAX_LINES)", "not checked: ",
               "the server asked to wait", "all.length - done"):
    if needle not in page:
        fails.append(f"the page does not count the lines it skips (no {needle!r})")

for f in fails:
    print("FAIL", f)
print("demo offline checks:", "PASS" if not fails else f"{len(fails)} failed")
sys.exit(1 if fails else 0)

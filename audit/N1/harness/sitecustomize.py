# N1 network harness (not part of norm): loaded by every Python process started with this folder on
# PYTHONPATH, subprocesses included. For requests to www.sefaria.org it
#   - waits so that no two requests start less than 1 s apart, across all processes;
#   - refuses (URLError) once N1_BUDGET requests have been sent, so a check stops as on an outage;
#   - adds the project's own User-Agent where the caller set none (presence.check, web_pairs._name);
#   - logs one line per request to N1_LOG.
# Other hosts (girsa.net) pass through untouched, apart from the log line.
import fcntl, json, os, time, urllib.error, urllib.request
_STATE = os.environ.get("N1_STATE")
_BUDGET = int(os.environ.get("N1_BUDGET", "500"))
_LOG = os.environ.get("N1_LOG")
_UA = "citenorm/0.3.0 (+https://github.com/esafern/sefaria-citation-normalizer)"
_real = urllib.request.urlopen

def _urlopen(req, *a, **k):
    url = req.full_url if isinstance(req, urllib.request.Request) else str(req)
    if _STATE and "sefaria.org" in url.split("/")[2]:
        if not isinstance(req, urllib.request.Request):
            req = urllib.request.Request(url)
        if not req.has_header("User-agent"):
            req.add_header("User-Agent", _UA)
        with open(_STATE, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            s = json.loads(f.read() or '{"n": 0, "last": 0}')
            if s["n"] >= _BUDGET:
                raise urllib.error.URLError(f"N1 harness: budget of {_BUDGET} Sefaria requests used")
            wait = s["last"] + 1.0 - time.time()
            if wait > 0:
                time.sleep(wait)
            s["n"] += 1
            s["last"] = time.time()
            f.seek(0); f.truncate(); f.write(json.dumps(s))
        n = s["n"]
    else:
        n = "-"
    if _LOG:
        with open(_LOG, "a") as lg:
            lg.write(f"{time.strftime('%H:%M:%S', time.gmtime())} {n} {os.getpid()} {url[:160]}\n")
    return _real(req, *a, **k)

urllib.request.urlopen = _urlopen

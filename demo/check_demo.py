#!/usr/bin/env python3
"""Check a running citenorm demo against known answers. Standard library only.

  python3 check_demo.py https://girsa.net/cite/       # a deployed copy
  python3 check_demo.py http://127.0.0.1:8765/         # local (python3 demo/app.py)
  python3 check_demo.py https://girsa.net/cite/ --version 0.3.0   # and health must say 0.3.0

An HTTP error from the demo (a 429 from its limits, a 5xx) is a FAIL line with its code, not a
traceback; with --version, the health answer's version must equal it (audit 2026-12-20, N7).

Exit 0 if everything matches, 1 otherwise. Each citation costs Sefaria requests
the first time (then it's cached on the server), so don't run it in a loop.

An answer with status "error" is printed with its text. If the text is NO_ANSWER (Sefaria didn't
answer one of the demo's requests within 15 s; never cached), the citation is asked once more
after RETRY_WAIT seconds: a first run on a fresh install can meet a slow Sefaria
(girsa-demo-operator, 2026-12-18: 2 of 7 failed on a first run, Sefaria not answering, and the
second run passed). Any
other error ("something went wrong" is the app's own fault) fails at once, without a retry.
"""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

EXPECT = [   # (citation, conventions, expected status, expected ref or None)
    ("Berachos 5a", "common", "linked", "Berakhot 5a"),
    ("Hilchos Eidus 4:1", "common", "linked", "Mishneh Torah, Testimony 4:1"),
    ("Ohr HaChaim to Shemot 23:2", "common", "linked", "Or HaChaim on Exodus 23:2"),
    ('B"M 59b', "common", "linked", "Bava Metzia 59b"),
    ("Shmuel 23:8", "common", "unlinked", None),
    ("YD 289", "common", "linked", "Shulchan Arukh, Yoreh De'ah 289"),
    ("YD 289", "strict", "unlinked", None),
]


def get(base, path, raw=False, opener=None):
    """(status, content type, body) with raw, else the JSON answer. An HTTP error is returned, not
    raised: raw, its status; else {"status": "http <code>", "error": ...}, which no check accepts."""
    req = urllib.request.Request(urllib.parse.urljoin(base, path), headers={"User-Agent": "citenorm-demo-check"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=120) as r:
            body = r.read()
            return (r.status, r.headers.get("Content-Type", ""), body) if raw else json.loads(body)
    except urllib.error.HTTPError as e:
        if raw:
            return e.code, e.headers.get("Content-Type", "") if e.headers else "", b""
        return {"status": f"http {e.code}", "error": f"HTTP {e.code} {e.reason}"}


RETRY_WAIT = 10   # seconds before asking a citation again after Sefaria didn't answer
# app.py's NO_ANSWER, named here too: this script runs against a remote demo and imports nothing
# of it. test_demo_offline.py checks the two are equal.
NO_ANSWER = "Sefaria didn't answer; please try again shortly"


def check_one(base, q, conv, want_status, want_ref, fetch=None, wait=time.sleep):
    """Ask the demo for one citation; once more if Sefaria didn't answer. (ok, line)."""
    fetch = fetch or get
    note = ""
    t = time.time()
    path = "api/resolve?" + urllib.parse.urlencode({"q": q, "conventions": conv})
    r = fetch(base, path)
    if r.get("status") == "error" and r.get("error") == NO_ANSWER:
        note = f"  [first answer after {time.time() - t:.1f}s: error {r.get('error')!r}; asked again]"
        wait(RETRY_WAIT)
        t = time.time()
        r = fetch(base, path)
    ok = r.get("status") == want_status and r.get("ref") == want_ref
    got = f"{r.get('status')} {r.get('ref')}" + (f" {r.get('error')!r}" if r.get("error") else "")
    return ok, f"{'ok  ' if ok else 'FAIL'} {q!r:32} {conv:6} -> {got}  ({time.time() - t:.1f}s){note}"


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    version = None
    if "--version" in args:
        i = args.index("--version")
        version = args[i + 1] if i + 1 < len(args) else None
        if not version:
            print("--version needs a version, e.g. --version 0.3.0", file=sys.stderr)
            return 2
        del args[i:i + 2]
    base = args[0] if args else "http://127.0.0.1:8765/"
    if not base.endswith("/"):
        base += "/"
    fails = []
    h = get(base, "api/health")
    print("health:", h)
    if not h.get("ok"):
        fails.append("health")
    if version is not None and h.get("version") != version:
        print(f"FAIL version: health says {h.get('version')!r}, expected {version!r}")
        fails.append("version")
    st, ct, body = get(base, "", raw=True)
    print(f"page: {st} {ct} {len(body)} bytes")
    if st != 200 or b"Citation linker for Sefaria" not in body:
        fails.append("page")
    for img in ("powered-by-sefaria-white.png", "powered-by-sefaria-blue.png"):
        st, ct, body = get(base, "static/" + img, raw=True)
        if st != 200 or ct != "image/png":
            fails.append(img)
    for q, conv, want_status, want_ref in EXPECT:
        ok, line = check_one(base, q, conv, want_status, want_ref)
        print(line, flush=True)
        if not ok:
            fails.append(q)
    print("PASS" if not fails else f"FAILED: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""The live checks behind docs/upstream/issue-find-refs-unclosed-paren-500.md: which forms of a
citation with an unclosed parenthesis make find-refs answer HTTP 500, with and without debug=1.
Ten requests, 10 s apart; a 500 is retried once after 60 s. Output: one JSON line per case
(kept in pipeline/linker_eval/crash_checks.log, gitignored).

  python3 pipeline/find_refs_crash_checks.py
"""
import json,sys,time,urllib.request,urllib.error
import os
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path[:0]=[HERE,os.path.dirname(HERE)]
from link_readiness import UA
def ask(body, debug):
    url="https://www.sefaria.org/api/find-refs"+("?debug=1" if debug else "")
    req=urllib.request.Request(url,data=json.dumps({"text":{"title":"","body":body}}).encode(),headers=UA)
    try:
        tid=json.loads(urllib.request.urlopen(req,timeout=30).read())["task_id"]
        for w in (3,3,4,5,5,10,10,10,15,15,20,20):
            time.sleep(w)
            d=json.loads(urllib.request.urlopen("https://www.sefaria.org/api/async/"+tid,timeout=30).read())
            if d.get("ready"):
                res=d["result"]["body"].get("results") or []
                return "ok "+str([r.get("refs") for r in res])
        return "no answer"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}"
cases=[("Ezekiel (7:13",True),("Ezekiel (7:13",False),("(7:13",True),("Ezekiel (7:13 says",True),
       ("Ezekiel (7:13 says",False),("Moed katan (21b",False),("Shach (Yoreh Deah 141:35",False),("See Ezekiel (7:13",True),
       ("Ezekiel (7:13)",False),("Genesis 1:1",True)]
for body,dbg in cases:
    r=ask(body,dbg)
    if r=="HTTP 500":
        time.sleep(60); r2=ask(body,dbg); r=r+", again: "+r2
    print(json.dumps({"body":body,"debug":dbg,"result":r},ensure_ascii=False),flush=True)
    time.sleep(10)

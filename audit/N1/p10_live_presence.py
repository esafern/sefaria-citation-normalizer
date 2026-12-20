# N1 live probe (run under harness/sitecustomize.py, which paces and caps requests to Sefaria):
# presence.check, as test_absent_trap.py calls it, on every work of data/absent_works_trap.json.
# Reports which works Sefaria now seems to have (the trap would skip them) and which come back
# present=None (the trap would exit 2), and for those, the HTTP status of the lookup.
# Usage: python3 p10_live_presence.py REPO_ROOT
import json, os, sys, urllib.error, urllib.parse, urllib.request
root = sys.argv[1]
sys.path[:0] = [root, os.path.join(root, "pipeline")]
import presence
trap = json.load(open(os.path.join(root, "data", "absent_works_trap.json"), encoding="utf-8"))
skipped, none_, absent = [], [], 0
for w in trap["works"]:
    p = presence.check(w["work"], delay=0)
    if p["present"] is None:
        none_.append((w["work"], p["match"]))
    elif p["present"]:
        skipped.append((w["work"], p["match"], len(w["citations"])))
    else:
        absent += 1
print(json.dumps({"works": len(trap["works"]), "still_absent": absent, "now_present_skipped": skipped,
                  "present_none": none_}, ensure_ascii=False, indent=1))

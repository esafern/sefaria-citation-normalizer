# N1 probe helper: a stand-in for Sefaria's /api/index/titles so the "offline" rules suite can run
# in a container that cannot reach Sefaria. 10,000 filler titles (the loader's minimum) and no real
# work names, so every title-list lookup answers "not found".
import json, sys
out = sys.argv[1]
json.dump({"books": ["Zzfiller Work %05d" % i for i in range(10000)]}, open(out, "w"))
print("wrote", out)

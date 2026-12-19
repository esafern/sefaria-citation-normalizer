# N1 probe helper: like make_stub_titles.py, plus spelling variants of the probe citation's work
# names, so the resolver's title-list ("vocabulary") pass has titles to try for each candidate.
import json, sys
names = ["Kohelet", "Koheleth", "Qohelet", "Kohelet Rabbah", "Shemot", "Shemoth", "Shmot", "Shemot Rabbah",
         "Bava Metzia", "Bava Metsia", "Baba Metzia", "Bereshit", "Bereishit", "Vayikra", "Vayikra Rabbah"]
books = names + ["Zzfiller Work %05d" % i for i in range(10000)]
json.dump({"books": books}, open(sys.argv[1], "w"))
print("wrote", sys.argv[1], len(books))

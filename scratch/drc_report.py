import json
import sys
from collections import Counter

sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
from actions import executor

SID = "a0258c72-9f70-4c37-af1e-04d11f2e67f2"


def js(path):
    return executor.invoke(SID, open(path, encoding="utf-8").read(), {}, 300000)["value"]


ids = {c["id"]: c["des"] for c in js(r"D:\MOD\LCEDA-PILOT\scratch\map_ids.js")}
res = js(r"D:\MOD\LCEDA-PILOT\scratch\run_drc2.js")
print("state", res["state"], "total", res["total"], "count", res["count"])
cnt = Counter()
for v in res["items"]:
    a = ids.get((v["o1"] or "")[:16], (v["o1"] or "?")[:8])
    b = ids.get((v["o2"] or "")[:16], (v["o2"] or "?")[:8])
    cnt[(v["rule"], v["t1"], v["t2"], a, b)] += 1
for k, n in cnt.most_common(30):
    print(n, k)
json.dump(res, open(r"D:\MOD\LCEDA-PILOT\runs\pcb_drc_v5b.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

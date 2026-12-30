import json, collections
d = json.load(open("runs/pcb_drc_v124.json", encoding="utf-8"))
vs = d.get("violations") or []
c = collections.Counter((v.get("errorType"), v.get("obj1Type"), v.get("obj2Type")) for v in vs)
for k, n in c.most_common():
    print(n, k)

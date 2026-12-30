import json, collections
d = json.load(open("runs/pcb_drc_v122.json", encoding="utf-8"))
vs = d.get("violations") or []
print("total", len(vs))
c = collections.Counter()
for v in vs:
    o1 = v.get("obj1") or {}
    net = o1.get("net") if isinstance(o1, dict) else None
    c[(v.get("errorType"), v.get("ruleName"), net)] += 1
for k, n in c.most_common(20):
    print(n, k)

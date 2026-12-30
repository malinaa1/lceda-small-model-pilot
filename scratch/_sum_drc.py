import json
d = json.load(open("runs/pcb_drc_v112.json", encoding="utf-8"))
vs = d.get("violations", d if isinstance(d, list) else [])
rows = []
for v in vs:
    t = v.get("errorType"); r = v.get("ruleName")
    pos = v.get("position")
    o1 = v.get("obj1") or {}; o2 = v.get("obj2") or {}
    def nm(o):
        if isinstance(o, dict):
            return "%s:%s" % (o.get("objType"), (o.get("net") or o.get("designator") or o.get("id") or "")[:10])
        return str(o)[:20]
    rows.append((t, nm(o1), nm(o2), pos, v.get("minDistance")))
for r in rows:
    print(r)
print("total", len(rows))

import json, collections
d = json.load(open("runs/pcb_drc_v73.json", encoding="utf-8"))
print(type(d), list(d.keys())[:8] if isinstance(d, dict) else len(d))
v = d.get("violations") if isinstance(d, dict) else d
print("n", len(v))
print(json.dumps(v[:3], ensure_ascii=False, indent=1)[:1200])
c = collections.Counter((x.get("ruleName"), x.get("errorType")) for x in v)
for k, n in c.most_common(10):
    print(n, "|", k)

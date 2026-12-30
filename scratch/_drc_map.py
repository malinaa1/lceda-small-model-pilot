import json,collections,math
st=json.load(open(r"runs\pcb_state_v32.json",encoding="utf-8"))
d=json.load(open(r"runs\pcb_drc_v32.json",encoding="utf-8"))
v=d["violations"]
pads=[]
for c in st["components"]:
    for p in c.get("pads",[]):
        pads.append((c["designator"],p.get("num"),p.get("x"),p.get("y"),p.get("net"),p.get("w"),p.get("h"),p.get("rot")))
def near(x,y):
    best=None
    for q in pads:
        dd=math.hypot(q[2]-x,q[3]-y)
        if best is None or dd<best[0]: best=(dd,q)
    return best
buckets=collections.defaultdict(list)
for it in v:
    x=it["position"]["x"]; y=it["position"]["y"]
    dd,q=near(x,y)
    buckets[it["errorType"]].append((round(dd,1),q[0],q[1],q[4],round(it.get("minDistance") or 0,3),round(it.get("clearance") or 0,3),round(x),round(y)))
for k,items in buckets.items():
    items.sort()
    print("=====",k,len(items))
    for it in items[:14]: print("  d=%s %s.%s net=%s minD=%s need=%s @(%s,%s)"%it)
    print("  远端距离分布:",collections.Counter(int(i[0]//10*10) for i in items).most_common(6))

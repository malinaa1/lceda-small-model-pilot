import json,collections
d=json.load(open(r"runs\pcb_drc_v32.json",encoding="utf-8"))
v=d.get("violations") or d.get("failedItems") or []
print("total",len(v))
def key(x): return (x.get("errorType"),x.get("ruleName"))
c=collections.Counter(key(x) for x in v)
for k,n in c.most_common(): print(n,k)
print("--- samples per type ---")
seen=set()
for x in v:
    k=key(x)
    if k in seen: continue
    seen.add(k)
    print(json.dumps({kk:x[kk] for kk in x if kk in ("ruleName","errorType","position","obj1","obj2","objType","minDistance","clearance","explanation","layerIds")},ensure_ascii=False))

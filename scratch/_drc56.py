import json, collections
d=json.load(open(r"runs\pcb_drc_v56.json",encoding="utf-8"))
v=d.get("violations") or []
print("DRC 总数", d.get("totalCount"), "条目", len(v))
print(collections.Counter([x.get("ruleName","?") for x in v]).most_common(10))
for x in v[:12]:
    pos=x.get("position") or {}
    print("  %-22s %-18s (%s,%s) %s | %s"%(x.get("ruleName"),x.get("errorType"),pos.get("x"),pos.get("y"),x.get("obj1"),x.get("obj2")))

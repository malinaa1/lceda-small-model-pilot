import json,collections
d=json.load(open(r"runs\pcb_drc_v49.json",encoding="utf-8"))
v=d.get("violations") or []
print("DRC 总数",d.get("totalCount"),"条目",len(v))
print(collections.Counter([x.get("ruleName","?") for x in v]).most_common(8))

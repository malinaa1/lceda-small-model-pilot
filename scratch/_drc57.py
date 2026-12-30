import json, collections
d=json.load(open(r"runs\pcb_drc_v57.json",encoding="utf-8"))
v=d.get("violations") or []
print("DRC 总数", d.get("totalCount"))
print(collections.Counter([x.get("errorType","?") for x in v]).most_common(8))
print(collections.Counter([x.get("ruleName","?") for x in v]).most_common(8))

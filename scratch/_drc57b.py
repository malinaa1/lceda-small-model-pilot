import json, collections
d=json.load(open(r"runs\pcb_drc_v57b.json",encoding="utf-8"))
v=d.get("violations") or []
print("重开文档后 DRC 总数", d.get("totalCount"))
print(collections.Counter([x.get("errorType","?") for x in v]).most_common(8))
gnd=[x for x in v if "No Connection" in str(x.get("errorType"))]
print("No Connection 前 6 条坐标:", [(round((x.get("position") or {}).get("x",0)), round((x.get("position") or {}).get("y",0))) for x in gnd[:6]])

import json
d = json.load(open("runs/pcb_drc_v122.json", encoding="utf-8"))
vs = d.get("violations") or []
nc = [v for v in vs if v.get("errorType")=="No Connection"]
ss = [v for v in vs if v.get("errorType")!="No Connection"]
print(json.dumps(nc[:3], ensure_ascii=False)[:1200])
print("---")
print(json.dumps(ss[:2], ensure_ascii=False)[:800])

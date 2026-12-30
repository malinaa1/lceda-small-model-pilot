import json
st = json.load(open(r"runs\pcb_state_v95.json", encoding="utf-8"))
c = st["components"][1]
print(json.dumps({k: v for k, v in c.items() if k != "pads"}, ensure_ascii=False))
print(json.dumps(c["pads"][:2], ensure_ascii=False))
print("outline", json.dumps(st["outline"], ensure_ascii=False)[:300])
print("units", st["units"])

import json
p = json.load(open(r"runs\pcb_place_v9.json", encoding="utf-8"))
pl = p["place"]
print(type(pl), len(pl))
k0 = list(pl)[0]
print(k0, json.dumps(pl[k0], ensure_ascii=False))
for k, v in pl.items():
    print(k, v)

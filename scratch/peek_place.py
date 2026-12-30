import json
p = json.load(open(r"runs\pcb_place_v9.json", encoding="utf-8"))
print(json.dumps({k: v for k, v in p.items() if k != "place"}, ensure_ascii=False))
print("place[0]", json.dumps(p["place"][0], ensure_ascii=False))
print("n", len(p["place"]))
print("des", [x.get("des") for x in p["place"]])

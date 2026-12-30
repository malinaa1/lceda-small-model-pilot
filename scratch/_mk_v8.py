import json
p = "runs/pcb_place_v7.json"
d = json.load(open(p, encoding="utf-8"))
d["place"]["BT1"] = [1725, 675, 0, 2]   # 电池座居中：板框 3450x1350 的中心
json.dump(d, open("runs/pcb_place_v8.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("BT1 ->", d["place"]["BT1"])

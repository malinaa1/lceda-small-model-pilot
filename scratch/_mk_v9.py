import json
v7 = json.load(open("runs/pcb_place_v7.json", encoding="utf-8"))
old = v7["place"]
X0, Y0, X1, Y1 = 245, 250, 3205, 1100
place = {}
for des, v in old.items():
    if des == "BT1":
        place[des] = [1725, 675, 0, 2]
        continue
    x, y, rot = v[0], v[1], v[2]
    layer = v[3] if len(v) > 3 else 1
    nx = 380 + (x - 110) * (3120 - 380) / (3200 - 110)
    ny = 675 + (y - 300) * 1.45
    place[des] = [round(nx, 1), round(ny, 1), rot] if layer == 1 else [round(nx, 1), round(ny, 1), rot, layer]
data = {
    "box": [X0, Y0, X1, Y1],
    "box_poly": [X0, Y1, X1 - X0, Y1 - Y0],
    "place": place,
    "zones": {
        "A_input": [330, 560, 900, 950],
        "C_gauge": [1100, 640, 1500, 900],
        "D_sense": [1560, 560, 2150, 900],
        "E_led": [2300, 330, 3050, 640],
        "B_batt": [250, 250, 3200, 1100],
    },
}
json.dump(data, open("runs/pcb_place_v9.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("oks")

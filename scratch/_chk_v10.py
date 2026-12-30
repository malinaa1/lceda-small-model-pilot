import json
st = json.load(open(r"runs\pcb_state_v100.json", encoding="utf-8"))
ol = st["outline"][0]["src"]
print("outline", ol)
X0, Y0, X1, Y1 = min(ol[1], ol[3]), min(ol[2], ol[4]), max(ol[1], ol[3]), max(ol[2], ol[4])
print("board", X0, Y0, X1, Y1, "W", round(X1-X0), "H", round(Y1-Y0))
bt = [c for c in st["components"] if c["designator"] == "BT1"][0]
holes = [(p["x"], p["y"]) for p in bt["pads"]]
print("BT1 pads", holes, "layer", bt["layer"])
bad = []
for c in st["components"]:
    if c["designator"] == "BT1":
        continue
    for p in c["pads"]:
        if not (X0 <= p["x"] <= X1 and Y0 <= p["y"] <= Y1):
            bad.append(("OUT", c["designator"], p["num"], p["x"], p["y"]))
        for hx, hy in holes:
            if abs(p["x"]-hx) < 130 and abs(p["y"]-hy) < 130:
                bad.append(("NEAR_HOLE", c["designator"], p["num"], round(p["x"]), round(p["y"])))
print("问题数", len(bad))
for r in bad[:15]: print(r)

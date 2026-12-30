import json
st = json.load(open("runs/pcb_state_v9.json", encoding="utf-8"))
X0, Y0, X1, Y1 = 245, 250, 3205, 1100
bt = [c for c in st["components"] if c["designator"] == "BT1"][0]
holes = [(p["x"], p["y"]) for p in bt["pads"]]
out = []
for c in st["components"]:
    if c["designator"] == "BT1":
        continue
    for p in c["pads"]:
        if not (X0 <= p["x"] <= X1 and Y0 <= p["y"] <= Y1):
            out.append(("OUT", c["designator"], p["num"], p["x"], p["y"]))
        for hx, hy in holes:
            if abs(p["x"] - hx) < 130 and abs(p["y"] - hy) < 130:
                out.append(("NEAR_HOLE", c["designator"], p["num"], p["x"], p["y"], "hole", hx, hy))
print("问题数", len(out))
for r in out[:20]:
    print(r)
# 同层焊盘重叠
comps = [c for c in st["components"] if c["designator"] != "BT1"]
over = 0
for i in range(len(comps)):
    for j in range(i + 1, len(comps)):
        a, b = comps[i], comps[j]
        if a.get("layer") != b.get("layer"):
            continue
        ax = [p["x"] for p in a["pads"]]; ay = [p["y"] for p in a["pads"]]
        bx = [p["x"] for p in b["pads"]]; by = [p["y"] for p in b["pads"]]
        if not ax or not bx:
            continue
        if not (max(ax) < min(bx) - 1 or min(ax) > max(bx) + 1 or max(ay) < min(by) - 1 or min(ay) > max(by) + 1):
            over += 1
            print("重叠", a["designator"], b["designator"])
print("同层重叠对数", over)

import json
st = json.load(open("runs/pcb_state_v8.json", encoding="utf-8"))
bt = [c for c in st["components"] if c["designator"] == "BT1"][0]
xs = [p["x"] for p in bt["pads"]]; ys = [p["y"] for p in bt["pads"]]
print("BT1 pads bbox x", round(min(xs),1), round(max(xs),1), "y", round(min(ys),1), round(max(ys),1))
print("板框 0..3450 / 0..1350")
for c in st["components"]:
    if c["designator"] == "BT1": continue
    if c.get("layer") not in (1, 12): continue
    px = [p["x"] for p in c["pads"]]; py = [p["y"] for p in c["pads"]]
    if not px: continue
    ov = not (max(px) < min(xs) or min(px) > max(xs) or max(py) < min(ys) or min(py) > max(ys))
    if ov: print("  与电池座范围相交(仅投影):", c["designator"], c.get("layer"), round(min(px),1), round(max(px),1), round(min(py),1), round(max(py),1))

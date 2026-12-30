import json
st = json.load(open("runs/pcb_state_v81.json", encoding="utf-8"))
bt = [c for c in st["components"] if c["designator"] == "BT1"][0]
print("BT1 x,y,rot,layer:", bt["x"], bt["y"], bt.get("rotation"), bt.get("layer"))
for p in sorted(bt["pads"], key=lambda p: (round(p["y"]), p["x"])):
    print(" pad", p["num"], "net", p.get("net"), "x", p["x"], "y", p["y"], "w", p.get("w"), "h", p.get("h"), "shape", p.get("shape"), "hole", p.get("hole"))

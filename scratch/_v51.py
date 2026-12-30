import json
st=json.load(open(r"runs\pcb_state_v51.json",encoding="utf-8"))
bt=[c for c in st["components"] if c["designator"]=="BT1"][0]
print("BT1 layer=",bt.get("layer"),"rot=",bt.get("rotation"),"xy=",bt["x"],bt["y"])
print("pads y:",sorted(set(round(p["y"],1) for p in bt["pads"])))
print("outline:",st.get("outline"))

import json
st=json.load(open(r"runs\pcb_state_v52.json",encoding="utf-8"))
bt=[c for c in st["components"] if c["designator"]=="BT1"][0]
print("BT1 layer=",bt.get("layer"),"pads y:",sorted(set(round(p["y"],1) for p in bt["pads"])))
print("outline:",st.get("outline"))
print("front parts y range:", min(min(p["y"] for p in c["pads"]) for c in st["components"] if c.get("pads") and c["designator"]!="BT1"))

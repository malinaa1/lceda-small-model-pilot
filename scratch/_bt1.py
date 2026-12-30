import json
st=json.load(open(r"runs\pcb_state_v49.json",encoding="utf-8"))
for c in st["components"]:
    if c["designator"] in ("BT1","J1","S1","U1","U3"):
        pads=c.get("pads") or []
        xs=[p["x"] for p in pads]; ys=[p["y"] for p in pads]
        print("%-4s layer=%s footprint=%s rot=%s"%(c["designator"],c.get("layer"),c.get("footprint"),c.get("rotation")))
        if pads:
            print("     padbbox x[%.1f,%.1f] y[%.1f,%.1f]"%(min(xs),max(xs),min(ys),max(ys)))
            print("     pads %d  nums=%s"%(len(pads),[p["num"] for p in pads][:8]))
print("board outlines:",st.get("outlines"))
print("pours:",st.get("pours"))

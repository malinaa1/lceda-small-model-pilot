import json
st=json.load(open(r"runs\pcb_state_v50.json",encoding="utf-8"))
bt=[c for c in st["components"] if c["designator"]=="BT1"][0]
print("BT1 origin",bt["x"],bt["y"],"rot",bt["rotation"],"layer",bt.get("layer"))
for p in bt["pads"]:
    print("  pad %s x=%.1f y=%.1f w=%.1f h=%.1f net=%s"%(p["num"],p["x"],p["y"],p["w"],p["h"],p.get("net")))
print()
for c in sorted(st["components"],key=lambda c:c["designator"]):
    ps=c.get("pads") or []
    ys=[p["y"] for p in ps]; xs=[p["x"] for p in ps]
    print("%-4s y[%7.1f,%7.1f] x[%6.1f,%6.1f]"%(c["designator"],min(ys),max(ys),min(xs),max(xs)))

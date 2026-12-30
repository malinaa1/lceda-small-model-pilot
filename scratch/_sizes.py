import json
st=json.load(open(r"runs\pcb_state_rot.json",encoding="utf-8"))
print("%-5s %-4s %-8s %-8s %-8s %-8s"%("des","rot","x0","y0","w","h"))
for c in sorted(st["components"],key=lambda c:c["designator"]):
    ps=c["pads"]; xs=[p["x"] for p in ps]; ys=[p["y"] for p in ps]
    print("%-5s %-4s %-8.1f %-8.1f %-8.1f %-8.1f"%(c["designator"],c.get("rotation"),min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys)))

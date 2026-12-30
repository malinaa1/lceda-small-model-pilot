import json
st=json.load(open(r"runs\pcb_state_v39.json",encoding="utf-8"))
print("board",st["outline"][:3] if isinstance(st["outline"],dict) else st["outline"])
for c in sorted(st["components"],key=lambda c:c["designator"]):
    ps=c.get("pads") or []
    xs=[p["x"] for p in ps]; ys=[p["y"] for p in ps]
    print("%-4s pos=(%7.1f,%7.1f) rot=%-5s pads=%2d  padbox x[%.1f,%.1f] y[%.1f,%.1f]  size=%.1fx%.1f"%(
        c["designator"],c.get("x") or 0,c.get("y") or 0,c.get("rotation"),len(ps),
        min(xs),max(xs),min(ys),max(ys),max(xs)-min(xs),max(ys)-min(ys)))
print("---- J1 pads detail ----")
for c in st["components"]:
    if c["designator"]=="J1":
        print("comp",{k:c[k] for k in c if k!="pads"})
        for p in sorted(c["pads"],key=lambda p:(p["x"],p["y"])):
            print("  %-8s x=%7.1f y=%7.1f w=%5.1f h=%5.1f rot=%s net=%s shape=%s hole=%s"%(p["num"],p["x"],p["y"],p["w"],p["h"],p.get("rot"),p.get("net"),p.get("shape"),p.get("hole")))

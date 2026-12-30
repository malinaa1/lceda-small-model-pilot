import json
st=json.load(open(r"runs\pcb_state_rot.json",encoding="utf-8"))
c=[x for x in st["components"] if x["designator"]=="J1"][0]
print("rot",c.get("rotation"))
ps=sorted(c["pads"],key=lambda p:p["num"])
for p in ps: print("  %-6s x=%7.1f y=%8.1f w=%5.1f h=%5.1f"%(p["num"],p["x"],p["y"],p["w"],p["h"]))

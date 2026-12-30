import json
st=json.load(open(r"runs\pcb_state_rot270.json",encoding="utf-8"))
c=[x for x in st["components"] if x["designator"]=="J1"][0]
print("J1 rot",c.get("rotation"))
for p in sorted(c["pads"],key=lambda p:(p["x"],p["y"])):
    print("  %-6s x=%7.1f y=%8.1f w=%5.1f h=%5.1f"%(p["num"],p["x"],p["y"],p["w"],p["h"]))

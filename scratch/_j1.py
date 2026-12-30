import json
st=json.load(open(r"runs\pcb_state_v39.json",encoding="utf-8"))
for c in st["components"]:
    if c["designator"] in ("J1","U1","BT1","S1"):
        print("==",c["designator"],"rot=",c.get("rotation"),"pads=",len(c.get("pads",[])))
        for p in c.get("pads",[])[:20]:
            print("   num=%-6s x=%7.1f y=%8.1f w=%5.1f h=%5.1f rot=%s layer=%s net=%s"%(p["num"],p["x"],p["y"],p["w"],p["h"],p.get("rot"),p.get("layer"),p.get("net")))
print("outline",st["outline"])

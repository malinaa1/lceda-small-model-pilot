import json
st=json.load(open(r"runs\pcb_state_v41.json",encoding="utf-8"))
for c in st["components"]:
    if c["designator"] in ("R1","R2","R3","R4","R5","U3","U4","U2","C2","C3","C4"):
        print(c["designator"], "rot",c.get("rotation"), [(p["num"],p.get("net"),round(p["x"],1),round(p["y"],1)) for p in c["pads"]])

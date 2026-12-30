import json, math
st=json.load(open(r"runs\pcb_state_v37.json",encoding="utf-8"))
d=json.load(open(r"runs\pcb_drc_v37.json",encoding="utf-8"))
pads=[]
for c in st["components"]:
    for p in c.get("pads",[]):
        pads.append((c["designator"],p["num"],p["x"],p["y"],p.get("net"),p["w"],p["h"],p.get("layer"),p.get("shape")))
print("pad count",len(pads))
for it in d["violations"]:
    if it["errorType"]!="No Connection": continue
    x,y=it["position"]["x"],it["position"]["y"]
    near=sorted(pads,key=lambda q: math.hypot(q[2]-x,q[3]-y))[:3]
    print("%s @(%.0f,%.0f)"%(it.get("obj1","")[:10],x,y), " | ".join("%s.%s net=%s d=%.1f w=%s h=%s L=%s %s"%(n[0],n[1],n[4],math.hypot(n[2]-x,n[3]-y),n[5],n[6],n[7],n[8]) for n in near))

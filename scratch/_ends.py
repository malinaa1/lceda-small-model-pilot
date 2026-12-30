import json,collections,math
st=json.load(open(r"runs\pcb_state_now.json",encoding="utf-8"))
ends=collections.defaultdict(lambda: collections.defaultdict(list))
for t in st["tracks"]:
    ends[(t["net"],round(t["x1"]),round(t["y1"]))][t["layer"]].append(("seg",t["x2"],t["y2"]))
    ends[(t["net"],round(t["x2"]),round(t["y2"]))][t["layer"]].append(("seg",t["x1"],t["y1"]))
vias={(v["net"],round(v["x"]),round(v["y"])) for v in st["vias"]}
pads=[(p["net"],round(p["x"]),round(p["y"])) for c in st["components"] for p in c.get("pads",[]) if p.get("net")]
cross=[];solo=[]
for k,v in ends.items():
    if len(v)>=2 and k not in vias and k not in pads:
        # 端点重合但跨层且无过孔
        cross.append((k,{L:len(x) for L,x in v.items()}))
    if len(v)==1 and k not in pads and k not in vias:
        solo.append(k)
print("跨层重合无过孔:",len(cross))
for c in cross[:12]: print("  ",c)
print("单端点(只一条线的自由端):",len(solo))
for s in solo[:12]: print("  ",s)

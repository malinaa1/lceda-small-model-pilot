import json,collections,math
st=json.load(open(r"runs\pcb_state_v39.json",encoding="utf-8"))
d=json.load(open(r"runs\pcb_drc_v39.json",encoding="utf-8"))
pads=[(c["designator"],p["x"],p["y"]) for c in st["components"] for p in c.get("pads",[])]
cnt=collections.Counter()
for it in d["violations"]:
    if it["errorType"]!="Safe Spacing": continue
    x,y=it["position"]["x"],it["position"]["y"]
    best=min(pads,key=lambda q: math.hypot(q[1]-x,q[2]-y))
    cnt[best[0]]+=1
print("间距违规按最近器件分布:",cnt.most_common())

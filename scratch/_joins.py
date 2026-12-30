import json,collections
st=json.load(open(r"runs\pcb_state_now.json",encoding="utf-8"))
seg=collections.defaultdict(list)
for t in st["tracks"]:
    seg[(t["net"],t["layer"])].append((t["x1"],t["y1"],t["x2"],t["y2"]))
bad=[]
for k,ss in seg.items():
    pts=collections.Counter()
    for s in ss:
        pts[(s[0],s[1])]+=1; pts[(s[2],s[3])]+=1
    # 找"很近但不相等"的端点对
    ks=list(pts)
    for i in range(len(ks)):
        for j in range(i+1,len(ks)):
            dx=abs(ks[i][0]-ks[j][0]); dy=abs(ks[i][1]-ks[j][1])
            if dx<6 and dy<6 and (dx>0 or dy>0):
                bad.append((k,ks[i],ks[j],round(dx,2),round(dy,2)))
print("近似但不相等的端点对:",len(bad))
for b in bad[:12]: print("  ",b)
frac=[s for ss in seg.values() for s in ss if any(abs(v-round(v))>1e-9 for v in s)]
print("含小数坐标的线段:",len(frac),"示例:",frac[:3])

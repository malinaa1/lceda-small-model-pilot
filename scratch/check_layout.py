import json, itertools, pathlib
st = json.load(open("runs/pcb_state_v7.json", encoding="utf-8"))
comps = st["components"]
W, H = 3450, 1350
def bbox(c):
    xs=[]; ys=[]
    for p in c["pads"]:
        w = p["w"] or 0; h = p["h"] or 0
        if p.get("rot") in (90, 270, -90): w, h = h, w
        xs += [p["x"]-w/2, p["x"]+w/2]; ys += [p["y"]-h/2, p["y"]+h/2]
    return (min(xs), min(ys), max(xs), max(ys))
boxes = {}
for c in comps:
    boxes[c["designator"]] = bbox(c)
print("== 出板框检查 ==")
bad = 0
for d,b in boxes.items():
    if b[0] < 0 or b[1] < 0 or b[2] > W or b[3] > H:
        print("  OUT", d, [round(v,1) for v in b]); bad += 1
print("  出框数", bad)
print("== 同层重叠检查 ==")
ov = 0
for a, b in itertools.combinations(comps, 2):
    if a.get("layer") != b.get("layer"): continue
    A, B = boxes[a["designator"]], boxes[b["designator"]]
    if A[0] < B[2] and B[0] < A[2] and A[1] < B[3] and B[1] < A[3]:
        dx = min(A[2],B[2]) - max(A[0],B[0]); dy = min(A[3],B[3]) - max(A[1],B[1])
        print(f"  重叠 {a['designator']}-{b['designator']} {round(dx,1)}x{round(dy,1)}mil"); ov += 1
print("  重叠对数", ov)
print("== 正面器件与电池座通孔是否打架 ==")
bt = boxes["BT1"]
for c in comps:
    if c["layer"] != 1 or c["designator"] == "BT1": continue
    B = boxes[c["designator"]]
    if B[0] < bt[2] and bt[0] < B[2] and B[1] < bt[3] and bt[1] < B[3]:
        print("  压电池区", c["designator"])
print("done")

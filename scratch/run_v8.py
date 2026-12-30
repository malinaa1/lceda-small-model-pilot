import json
import sys

sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
from pcb import repair as P
from pcb import route as R

st = json.load(open(r"D:\MOD\LCEDA-PILOT\runs\pcb_state_v3b.json", encoding="utf-8"))
box = tuple(json.load(open(r"D:\MOD\LCEDA-PILOT\runs\pcb_place_v3.json", encoding="utf-8"))["box"])
nets = {p["net"] for c in st["components"] for p in R.pads_of(c) if p["net"]}
out = P.route_subset(st, box, nets, [], [])
v = P.violations(out["segments"])
print("段", len(out["segments"]), "过孔", len(out["vias"]), "未布", len(out["failed"]),
      "铜桥", len(out["bridged"]), "违例", len(v))
for dd, i, j in v[:10]:
    s1, s2 = out["segments"][i], out["segments"][j]
    print(" ", round(dd, 1), s1[0], (round(s1[2]), round(s1[3]), round(s1[4]), round(s1[5])),
          "|", s2[0], (round(s2[2]), round(s2[3]), round(s2[4]), round(s2[5])))
json.dump(out, open(r"D:\MOD\LCEDA-PILOT\runs\pcb_route_v8.json", "w", encoding="utf-8"), ensure_ascii=False)

import json
st = json.load(open(r"runs\pcb_state_v95.json", encoding="utf-8"))
print("keys", list(st.keys()))
print("box", st.get("box") or st.get("board"))
for c in st["components"]:
    pads = c.get("pads", [])
    xs = [p["x"] for p in pads]; ys = [p["y"] for p in pads]
    print(c.get("des"), "n=", len(pads), "x", (round(min(xs)), round(max(xs))) if xs else None,
          "y", (round(min(ys)), round(max(ys))) if ys else None)

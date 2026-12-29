import json,glob
for p in sorted(glob.glob("template/library/*.json")):
    d=json.loads(open(p,encoding="utf-8").read())
    v=d.get("verified",{})
    print("%-32s %-3s 器件%2d 网%2d 步%2d placeable=%s score=%s"%(d["id"],d.get("level"),len(d.get("parts",[])),len(d.get("nets",{})),len(d.get("steps",[])),v.get("placeable"),v.get("layout_score")))

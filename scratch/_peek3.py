import json
d=json.loads(open("runs/holdout_v4_v5.json",encoding="utf-8").read())
for r in d["rows"]:
    if r["verdict"] not in ("lib_hit","gap_refuse","edge_ok"):
        print(r["id"], r["verdict"])
        print("  raw:", r["raw"][:300])

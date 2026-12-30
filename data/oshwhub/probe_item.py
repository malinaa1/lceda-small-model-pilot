import glob, json, os
f = sorted(glob.glob(os.path.join(os.environ["USERPROFILE"], "Downloads", "project*.json")))[0]
j = json.load(open(f, encoding="utf-8"))
it = j["result"]["lists"][0]
print("字段:", list(it.keys()))
for k, v in it.items():
    s = json.dumps(v, ensure_ascii=False)
    print(f"  {k}: {s[:120]}")

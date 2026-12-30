import glob, json, os, csv
files = sorted(glob.glob(os.path.join(os.environ["USERPROFILE"], "Downloads", "project*.json")))
rows, seen = [], set()
for f in files:
    try:
        j = json.load(open(f, encoding="utf-8"))
    except Exception as e:
        print("坏文件", os.path.basename(f), e); continue
    for it in j.get("result", {}).get("lists", []):
        uid = it.get("uuid")
        if not uid or uid in seen: continue
        seen.add(uid)
        rows.append({
            "uuid": uid,
            "name": (it.get("name") or "").replace("\n", " ").strip(),
            "owner": (it.get("owner") or {}).get("username", ""),
        })
with open("catalog.csv", "w", encoding="utf-8-sig", newline="") as fp:
    w = csv.DictWriter(fp, fieldnames=["uuid","name","owner"]); w.writeheader(); w.writerows(rows)
print("文件数", len(files), "唯一工程", len(rows))
print("样例:", rows[0] if rows else None)

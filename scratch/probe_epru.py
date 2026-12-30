import json, collections, sys
p = r"D:\MOD\LCEDA-PILOT\data\oshwhub\osh_001\多功能电子负载仪.epru"
docs=[]; cur=None
for line in open(p, encoding="utf-8"):
    line=line.strip()
    if not line: continue
    parts=line.split("||")
    for part in parts:
        try: obj=json.loads(part)
        except Exception: continue
        if obj.get("type")=="DOCHEAD":
            cur={"head":obj,"items":[]}; docs.append(cur); continue
        if cur is None: continue
        cur["items"].append(obj)
print("docs:", len(docs))
for d in docs:
    c=collections.Counter(i.get("type") for i in d["items"])
    print(d["head"].get("docType"), len(d["items"]), dict(list(c.items())[:12]))

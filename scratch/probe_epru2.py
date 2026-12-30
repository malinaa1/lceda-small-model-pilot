import json, collections
p = r"D:\MOD\LCEDA-PILOT\data\oshwhub\osh_001\多功能电子负载仪.epru"
docs=[]; cur=None
for line in open(p, encoding="utf-8"):
    for part in line.strip().split("||"):
        if not part.strip(): continue
        try: obj=json.loads(part)
        except Exception: continue
        if obj.get("type")=="DOCHEAD": cur={"head":obj,"items":[],"meta":None}; docs.append(cur); continue
        if cur is None: continue
        if "docType" in obj and cur["meta"] is None: cur["meta"]=obj
        cur["items"].append(obj)
print("payload.docType keys:", collections.Counter(d["meta"].get("docType") for d in docs if d["meta"]))
pcb=[d for d in docs if d["meta"] and d["meta"].get("docType")=="PCB"]
print("PCB docs:", [(d["meta"].get("uuid"), d["meta"].get("title") or d["meta"].get("name"), len(d["items"])) for d in pcb])
for d in pcb:
    c=collections.Counter(i.get("type") for i in d["items"])
    print("types:", dict(c))
    for i in d["items"][:3]: print(json.dumps(i)[:300])

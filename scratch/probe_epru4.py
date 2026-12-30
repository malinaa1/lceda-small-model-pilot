import json
p = r"D:\MOD\LCEDA-PILOT\data\oshwhub\osh_001\多功能电子负载仪.epru"
def objs(line):
    for part in line.split("||"):
        part=part.strip().strip("|").strip()
        if not part: continue
        try: yield json.loads(part)
        except Exception: pass
docs=[]; cur=None
for line in open(p, encoding="utf-8"):
    for obj in objs(line):
        if obj.get("type")=="DOCHEAD": cur={"head":obj,"items":[],"meta":None}; docs.append(cur); continue
        if cur is None: continue
        if "docType" in obj and cur["meta"] is None: cur["meta"]=obj
        cur["items"].append(obj)
pcb=[d for d in docs if d["meta"] and d["meta"].get("docType")=="PCB"][0]
seen={}
for i in pcb["items"]:
    t=i.get("type")
    if t in ("LINE","VIA","PAD_NET","POUR","POURED","REGION","COMPONENT","NET","TEARDROP") and t not in seen:
        seen[t]=1
        print("==",t,"==")
        print(json.dumps(i, ensure_ascii=False)[:700])

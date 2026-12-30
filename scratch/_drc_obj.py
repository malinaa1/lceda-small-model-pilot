import json,collections
st=json.load(open(r"runs\pcb_state_v32.json",encoding="utf-8"))
d=json.load(open(r"runs\pcb_drc_v32.json",encoding="utf-8"))
print("state keys:",list(st.keys()))
ids={}
for k in ("lines","tracks","vias","pads","pours","polylines"):
    v=st.get(k)
    if isinstance(v,list):
        print(k,len(v),"sample:",json.dumps(v[0],ensure_ascii=False)[:200] if v else "")
        for it in v:
            if isinstance(it,dict) and it.get("id"): ids[it["id"]]=k
objtypes=collections.Counter()
for it in d["violations"]:
    for f in ("obj1","obj2"):
        o=it.get(f)
        if o: objtypes[(it["errorType"],ids.get(o,"<not in state>"))]+=1
for k,n in objtypes.most_common(12): print(n,k)

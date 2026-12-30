import json
f="data/oshwhub/fingerprints_client.jsonl"
keep=[];drop=0
for ln in open(f,encoding="utf-8"):
    r=json.loads(ln)
    if "Assignment to constant" in str(r.get("err")) or (not r.get("ok") and r.get("stage")=="stats" and not r.get("cands")):
        drop+=1; continue
    keep.append(ln)
open(f,"w",encoding="utf-8").writelines(keep)
print("清掉待重跑",drop,"保留",len(keep))

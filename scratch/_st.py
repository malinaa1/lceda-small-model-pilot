import json
r=[json.loads(l) for l in open("data/oshwhub/fingerprints_client.jsonl",encoding="utf-8")]
ok=[x for x in r if x.get("ok")]
print("总",len(r),"成功",len(ok),"成功率",round(len(ok)/max(1,len(r))*100),"％")

import json,collections
recs=[json.loads(l) for l in open("data/oshwhub/fingerprints_client.jsonl",encoding="utf-8")]
ok=[r for r in recs if r.get("ok")]
print("总",len(recs),"成功",len(ok),"失败",len(recs)-len(ok))
print(collections.Counter(r.get("stage") for r in recs if not r.get("ok")))

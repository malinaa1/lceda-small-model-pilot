import json
recs=[json.loads(l) for l in open("data/oshwhub/fingerprints_client.jsonl",encoding="utf-8")]
fails=[r for r in recs if not r.get("ok")]
print("失败数", len(fails), " 成功数", len(recs)-len(fails))
for r in fails[-3:]:
    print(r.get("stage"),"|",r.get("name","")[:16],"| cands:",r.get("cands"),"| err:",str(r.get("err"))[:90])

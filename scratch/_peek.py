import json
d=json.loads(open("eval/holdout_tasks.json",encoding="utf-8").read())
print(list(d.keys())[:5])
t=d["tasks"] if "tasks" in d else d
for x in t[:14]:
    print("---",x.get("id"))
    print(json.dumps({k:v for k,v in x.items() if k!="id"},ensure_ascii=False)[:420])

import json
recs=[json.loads(l) for l in open("data/oshwhub/fingerprints_client.jsonl",encoding="utf-8")]
for r in recs:
    if not r.get("ok"):
        print(r.get("stage"), "|", r.get("name","")[:18], "|", (r.get("err") or "")[:150], "| cands:", r.get("cands"))

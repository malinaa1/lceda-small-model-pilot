import json, sys
sys.path.insert(0, ".")
from actions import executor

SID, JS = sys.argv[1], sys.argv[2]
code = open(JS, encoding="utf-8").read()
r = executor.invoke(SID, code, {}, 120000)
print("ok=", r.get("ok"))
print(json.dumps(r.get("value") or r.get("error"), ensure_ascii=False, indent=1)[:6000])

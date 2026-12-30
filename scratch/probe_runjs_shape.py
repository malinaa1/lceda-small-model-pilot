import json, sys
sys.path.insert(0, ".")
from actions import executor
code = "JSON.stringify({a:1})"
r = executor.invoke("1948124a-1ebc-432a-8210-5fd6c73256fe", code, {}, 60000)
print("keys:", list(r.keys()))
print(json.dumps(r, ensure_ascii=False)[:1500])

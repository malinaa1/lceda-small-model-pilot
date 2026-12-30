import json, sys
sys.path.insert(0, ".")
from actions import executor
SID="1948124a-1ebc-432a-8210-5fd6c73256fe"
tests = {
 "return_str": 'return "hi";',
 "console": 'console.log("logged"); return "ok2";',
 "expr": '1+1',
 "await": 'var r = await eda.dmt_MessageBox ? 1 : 0; return "async_ok";',
}
for k, code in tests.items():
    r = executor.invoke(SID, code, {}, 30000)
    print(k, "->", r.get("ok"), repr(r.get("value"))[:120], "logs", r.get("logs"), r.get("durationMs"), (r.get("error") or {}).get("code"))

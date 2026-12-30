import json, sys, time
sys.path.insert(0, ".")
from actions import executor

SID = sys.argv[1]
t0 = time.time()
r = executor.execute_action("import_netlist", {"force": True}, SID)
print("import ok=", r.get("ok"), json.dumps(r.get("value") or r.get("error"), ensure_ascii=False)[:400], f"{time.time()-t0:.1f}s")

v = executor.execute_action("get_pcb_components", {}, SID)
print("components ok=", v.get("ok"), "count=", (v.get("value") or {}).get("count"))
for it in ((v.get("value") or {}).get("items") or [])[:30]:
    print(json.dumps(it, ensure_ascii=False))

n = executor.execute_action("get_pcb_netlist", {}, SID)
val = n.get("value") or {}
print("netCount=", val.get("netCount"))
print("names=", val.get("names"))

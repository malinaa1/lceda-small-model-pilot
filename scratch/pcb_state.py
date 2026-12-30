import json, sys
sys.path.insert(0, ".")
from actions import executor

SID = sys.argv[1]
ws = json.loads(open("actions/workspace.json", encoding="utf-8").read())
print("open_project", executor.execute_action("open_project", {"project_uuid": ws["project_uuid"]}, SID).get("ok"))
r = executor.execute_action("open_pcb", {}, SID)
print("open_pcb", json.dumps(r.get("value"), ensure_ascii=False)[:400])

for act in ("get_pcb_components", "get_pcb_netlist"):
    v = executor.execute_action(act, {}, SID)
    print("==", act, "ok=", v.get("ok"))
    s = json.dumps(v.get("value"), ensure_ascii=False)
    print(s[:1500])

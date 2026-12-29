import json,sys
sys.path.insert(0,".")
from actions import executor
S=sys.argv[1]
ws=json.loads(open("actions/workspace.json",encoding="utf-8").read())
print("proj", executor.execute_action("open_project",{"project_uuid":ws["project_uuid"]},S).get("ok"))
r=executor.execute_action("open_schematic",{"document_uuid":ws["schematic_uuid"]},S)
print("sch", json.dumps(r.get("value"),ensure_ascii=False))

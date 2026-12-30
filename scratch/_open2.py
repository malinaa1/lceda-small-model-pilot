import json,sys
sys.path.insert(0,".")
from actions import executor
sid="1948124a-1ebc-432a-8210-5fd6c73256fe"
ws=json.load(open("actions/workspace.json",encoding="utf-8"))
print("open_project", json.dumps(executor.execute_action("open_project",{"project_uuid":ws["project_uuid"]},sid),ensure_ascii=False)[:300])
print("open_pcb", json.dumps(executor.execute_action("open_pcb",{},sid),ensure_ascii=False)[:300])

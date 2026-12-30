import json, sys
sys.path.insert(0, ".")
from actions import executor
sid = "5ddcfa32-cd18-426c-a4ec-e50bcf46d8a8"
ws = json.load(open("actions/workspace.json", encoding="utf-8"))
r = executor.execute_action("open_project", {"project_uuid": ws["project_uuid"]}, sid)
print("open_project", json.dumps(r, ensure_ascii=False)[:300])
r2 = executor.execute_action("open_pcb", {}, sid)
print("open_pcb", json.dumps(r2, ensure_ascii=False)[:400])

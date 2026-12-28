"""在新会话里把测试工程/原理图/PCB 打开，供评测使用。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "0a0b8064-6aae-4bf9-a969-653627350b05"
WS = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))

print("open_project:", executor.execute_action("open_project", {"project_uuid": WS["project_uuid"]}, SID))
print(
    "open_schematic:",
    executor.execute_action("open_schematic", {"document_uuid": WS["schematic_uuid"]}, SID),
)
print("open_pcb:", executor.execute_action("open_pcb", {"document_uuid": WS["pcb_uuid"]}, SID))
print("doc:", executor.execute_action("get_document_info", {}, SID))

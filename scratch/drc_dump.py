"""打印原理图 DRC 全文，定位 SHOWDANDLING 具体落在哪个器件/网络。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"

res = executor.execute_action("run_sch_drc", {}, SID)
val = res.get("value") or res
print(json.dumps(val, ensure_ascii=False, indent=1)[:6000])

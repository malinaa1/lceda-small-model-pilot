"""H09 v2 短路归因：J1 的 "3" 脚在哪，以及各电源符号的真实图形范围。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "919af797-259b-4d5a-94b2-218b6ebdb446"

r = executor.execute_action("open_schematic", {}, SID)
print("open:", r.get("ok"))

for pin in ("3", "1", "2", "A1B12", "A4B9"):
    p = executor._pin_xy(SID, "J1", pin)
    print("J1." + pin, "->", p.get("value") if p.get("ok") else p.get("error"))

print("\n--- 全部电源符号 ---")
for e in executor._netflags(SID):
    print(json.dumps(e, ensure_ascii=False))

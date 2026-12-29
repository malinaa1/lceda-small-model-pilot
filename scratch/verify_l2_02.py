"""按正式评测口径验收 L2_02 当前画面（网表断言 + 闸门）。"""
import json
import sys

sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
from eval import model_eval as me  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
tasks = json.load(open(r"D:\MOD\LCEDA-PILOT\eval\l2_tasks.json", encoding="utf-8"))
task = [t for t in tasks if t["id"].startswith("L2_02")][0]

print("当前网表:", json.dumps(me._netlist_pins(SID), ensure_ascii=False, sort_keys=True))
res = me.evaluate_assertions(SID, task["assertions"])
fail_key = "passed"
fails = [r for r in res if not r.get(fail_key)]
for r in res:
    print(("PASS " if r.get(fail_key) else "FAIL "), r.get("type"), "" if r.get(fail_key) else r.get("detail"))
print("\nRESULT:", "PASS" if not fails else f"FAIL ({len(fails)})")

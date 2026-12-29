"""验证 add_wire 返回结构、delete_schematic_primitives 能否真正删掉刚画的线。"""
import json
import sys

sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"

w1 = executor.execute_action(
    "add_wire", {"points": [[200, 200], [260, 200]], "net": "PROBE_DEL"}, SID
)
print("add_wire =>", json.dumps(w1, ensure_ascii=False)[:400])

wires_before = executor.execute_action("get_schematic_wires", {}, SID)
print("wires_before count =>", len((wires_before.get("value") or {}).get("items", [])))

wid = (w1.get("value") or {})
if isinstance(wid, dict):
    wid = wid.get("primitiveId") or wid.get("id") or wid.get("uuid")
print("wid =>", repr(wid))

d = executor.execute_action(
    "delete_schematic_primitives", {"type": "wire", "primitiveIds": [str(wid)]}, SID
)
print("delete =>", json.dumps(d, ensure_ascii=False)[:400])

wires_after = executor.execute_action("get_schematic_wires", {}, SID)
print("wires_after count =>", len((wires_after.get("value") or {}).get("items", [])))
print("net =>", json.dumps(executor._pin_nets(SID), ensure_ascii=False)[:300])

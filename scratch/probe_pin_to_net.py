"""验证 connect_pins 的「引脚→网络」降级：模型发 b_designator="GND" 时应自动摆 GND 符号。
不加载模型，只走 executor，避免占用显存与内存。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import model_eval as me  # noqa: E402
from actions import executor  # noqa: E402

sid = sys.argv[1] if len(sys.argv) > 1 else "0a0b8064-6aae-4bf9-a969-653627350b05"

me.prepare(sid, None)
print("place R1:", me._ok(executor.execute_action("place_symbol", {"lcsc": "C5879572", "designator": "R1", "x": 400, "y": 500}, sid)) is not None)

cases = [
    ("R1", "2", "GND", "1", "GND"),
    ("R1", "1", "VIN5V", "1", "VIN5V"),
]
for a_des, a_pin, b_des, b_pin, net in cases:
    res = executor.execute_action(
        "connect_pins",
        {"a_designator": a_des, "a_pin": a_pin, "b_designator": b_des, "b_pin": b_pin, "net": net},
        sid,
    )
    v = res.get("value") or {}
    print(
        f"connect_pins {a_des}.{a_pin} -> {b_des}.{b_pin} net={net} | ok={res.get('ok')} "
        f"mode={v.get('mode')} degraded={v.get('degraded_to')} err={res.get('error')}"
    )

pins = me._netlist_pins(sid)
print("NETLIST:", json.dumps(pins, ensure_ascii=False, sort_keys=True))

"""L2_07 输入反接保护 + 钳位 + 分压 + 滤波（8 器件 12 引脚）。

相对题面的两处工程化调整（不是改需求，是补足题面没画的物理细节）：
  1. D1.2 与 D2.2 都在各自符号右侧（实测 D 器件 rot180 不换引脚位置，只翻图形），
     直连必然横穿 D2 本体。反接保护的标准画法本来就要绕到上方/下方，
     现在由几何内核的本体避障自动选绕行路径。
  2. C2(题面 1050,620) 是 VPROT 滤波电容，题面把它放在整张图最右端、
     离 VPROT 主干（D3.2@500 / R1.1@620）700 单位，是典型飞线。
     移到 (620,620) 贴在 R1 下方，electrically 等价、layout 上合理。

网络：VIN5V / VCLAMP / VPROT / NODE_A / FILT / GND
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
DIODE, R0603, C100N = "C129869", "C5879572", "C183163"

PLACE = [
    ("D1", DIODE, 220, 460, 0),
    ("D2", DIODE, 360, 460, 0),
    ("D3", DIODE, 500, 460, 0),
    ("R1", R0603, 640, 460, 0),
    ("R2", R0603, 780, 460, 0),
    ("R3", R0603, 920, 460, 0),
    ("C1", C100N, 1050, 460, 0),
    ("C2", C100N, 620, 620, 0),
]

STEPS = [
    ("attach_port", {"designator": "D1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("connect_pins", {"a_designator": "D1", "a_pin": "2", "b_designator": "D2", "b_pin": "2", "net": "VCLAMP"}),
    ("attach_port", {"designator": "D2", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "D3", "pin": "1", "net_name": "VCLAMP", "lead": 30, "offset": 0}),
    ("connect_pins", {"a_designator": "D3", "a_pin": "2", "b_designator": "R1", "b_pin": "1", "net": "VPROT"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "NODE_A"}),
    ("attach_port", {"designator": "R2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "R3", "pin": "1", "net_name": "NODE_A", "lead": 30, "offset": 0}),
    ("connect_pins", {"a_designator": "R3", "a_pin": "2", "b_designator": "C1", "b_pin": "1", "net": "FILT"}),
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "C2", "pin": "1", "net_name": "VPROT", "lead": 30, "offset": 0}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
]

RETRY = 3


def main() -> int:
    cleared = clear_schematic(SID)
    print("清板:", json.dumps(cleared, ensure_ascii=False))
    if not cleared.get("confirmed"):
        print("清板未确认干净，中止（不许在脏画布上继续）")
        return 2

    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} ok={r.get('ok')} {json.dumps(r.get('error') or '', ensure_ascii=False)[:70]}")

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        for attempt in range(1, RETRY + 1):
            r = executor.execute_action(name, args, SID)
            val = r.get("value") if isinstance(r.get("value"), dict) else {}
            if r.get("ok"):
                tag = "" if attempt == 1 else f" (重试 {attempt - 1} 次成功)"
                pts = val.get("points")
                extra = f" path={pts}" if pts else ""
                print(f"step {i:02d} {name:13s} ok=True mode={val.get('mode')}{tag}{extra}")
                break
            print(f"step {i:02d} {name:13s} 第 {attempt} 次失败: {json.dumps(r.get('error') or '', ensure_ascii=False)[:150]}")
            time.sleep(0.6)
        else:
            bad.append((i, name))

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    task = next(t for t in json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
                if t["id"].startswith("L2_07"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"),
              "" if r.get("passed") else json.dumps(r.get("detail"), ensure_ascii=False)[:240])
    print("\nRESULT:", "PASS" if (not fails and not bad) else f"FAIL ({len(fails)} assertions, {len(bad)} actions)")
    return 0 if (not fails and not bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())

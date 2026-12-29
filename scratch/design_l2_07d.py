"""L2_07 反接保护链（v4）：独立正交折线 + via="wire" 实体 T 接。

迭代脉络（每版都由截图/枚举数据驱动，不靠猜）：
  v1：D1/D2 并排，D1.2 与 D2.1 的引出线同在 y=460 仅隔 20 → 被 EDA 自动接成一条线，
      VCLAMP 整网被 GND 吞（DRC ONENETNAME），断言 FAIL。
  v2：D1/D2 竖直堆叠 → PASS（score 97），但截图自检发现 D3 靠标签隔空 280、C2 吊半空。
  v3：改用 connect_bus 画干线 → 电 PASS，但 EDA 把跨 create 的共点折线退化成斜线
      （diagonal_wire=3）+ 每段具名导线自动补标签 → ONENETNAME "NODE_A×4"，排版 FAIL。
  v4：回到独立正交折线（每次 create 的顶点序列自带完整拐点），只把「一个节点带支路」
      改成 via="wire" 画实体 T 接，标签全部省掉。

布局（y 越大越靠上）：
  主干 y=460: D1(220) D3(420) R1(560) R3(700) C1(900)
  上支 y=620: D2(220)  R2(700)
  VPROT 电容: C2(490,580)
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
    ("D2", DIODE, 220, 620, 0),
    ("D3", DIODE, 420, 460, 0),
    ("R1", R0603, 560, 460, 0),
    ("R2", R0603, 700, 620, 0),
    ("R3", R0603, 700, 460, 0),
    ("C1", C100N, 900, 460, 0),
    ("C2", C100N, 490, 580, 0),
]

STEPS = [
    ("attach_port", {"designator": "D1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "D2", "pin": "1", "net_name": "GND", "style": "gnd"}),
    # D1.2 -> D2.2 一根竖线（两脚同在右侧）
    ("connect_pins", {"a_designator": "D1", "a_pin": "2", "b_designator": "D2", "b_pin": "2", "net": "VCLAMP"}),
    # D3.1 实体 T 接到上面那根 VCLAMP 竖线
    ("connect_pins", {"a_designator": "D1", "a_pin": "2", "b_designator": "D3", "b_pin": "1",
                      "net": "VCLAMP", "via": "wire"}),
    ("connect_pins", {"a_designator": "D3", "a_pin": "2", "b_designator": "R1", "b_pin": "1", "net": "VPROT"}),
    ("connect_pins", {"a_designator": "C2", "a_pin": "1", "b_designator": "R1", "b_pin": "1",
                      "net": "VPROT", "via": "wire"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "NODE_A"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R3", "b_pin": "1",
                      "net": "NODE_A", "via": "wire"}),
    ("connect_pins", {"a_designator": "R3", "a_pin": "2", "b_designator": "C1", "b_pin": "1", "net": "FILT"}),
    ("attach_port", {"designator": "R2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
]

RETRY = 3


def main() -> int:
    cleared = clear_schematic(SID)
    print("清板:", json.dumps(cleared, ensure_ascii=False))
    if not cleared.get("confirmed"):
        print("清板未确认干净，中止")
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
                extra = ""
                if val.get("points"):
                    extra = " path=" + str(val.get("points"))
                elif val.get("at"):
                    extra = f" at={val.get('at')}"
                print(f"step {i:02d} {name:13s} ok=True mode={val.get('mode')}{tag}{extra}")
                break
            print(f"step {i:02d} {name:13s} 第 {attempt} 次失败: "
                  f"{json.dumps(r.get('error') or '', ensure_ascii=False)[:200]}")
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

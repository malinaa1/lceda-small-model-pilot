"""L2_09 双通道 ADC 采样前端（8 器件 / 16 脚 / 4 网）。

题面拓扑：
  VIN5V = {R1.1, R3.1, C3.1}           3 脚
  CH1   = {R1.2, R2.1, C1.1, D1.1}     4 脚，D1 做指示灯
  CH2   = {R3.2, R4.1, C2.1}           3 脚
  GND   = {R2.2, R4.2, C1.2, C2.2, C3.2, D1.2}   6 脚（全局网，各挂独立地符号）

设计要点（沿用 L2_08 §10.7 沉淀的规则，不是重新试错）：
  1. 同网络 3 个以上引脚共线 → 一次 add_wire 一笔画，禁止分两次 connect_pins 落在同一引脚点
     （L2_08 实测：跨图元端点共点会被 EDA 顶点重排，硬拐点退化成斜线）。
  2. 把两个分压通道上下并排、左右对齐，让 R1.1 与 R3.1 落在同一条竖直线上：
     VIN5V 因此变成 x=140 的一条 400 长竖线，三个引脚全在线上（R1.1 在 560、R3.1 在 280、
     C3.1 在 680），跨度 400 < long_span 阈值 500。
  3. 滤波电容正对自己的通道：C1(320,580) 的 bottom 脚正好落在 CH1 线 y=560 上，
     C2(320,300) 的 bottom 脚落在 CH2 线 y=280 上 —— 电容脚天然压在干线上，无需支路。
  4. GND 有 6 脚，全部用独立地符号（attach_port），不做实体汇聚，跨度不进 net_span。

布局（y 越大越靠上）：
  VIN5V 竖线 x=140 :  (140,280) ------- (140,680)
  上通道 y=560     :  R1(160,560) ---- R2(380,560)      C1(320,580)  D1(270,460,rot180)
  下通道 y=280     :  R3(160,280) ---- R4(380,280)      C2(320,300)
  顶部             :  C3(140,700)

引脚坐标核对：
  R@(x,y) -> 1(x-20,y) 2(x+20,y)          [实测 ±20]
  D@(x,y) -> 1(x-20,y) 2(x+20,y)          [实测 ±20，rot180 不换位置]
  C@(x,y) -> 1(x,y-20) 2(x,y+20)          [1=bottom 2=top]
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
R0603, C100N, LED = "C5879572", "C183163", "C2286"

PLACE = [
    ("R1", R0603, 160, 560, 0),
    ("R2", R0603, 380, 560, 0),
    ("R3", R0603, 160, 280, 0),
    ("R4", R0603, 380, 280, 0),
    ("C1", C100N, 320, 580, 0),
    ("C2", C100N, 320, 300, 0),
    ("C3", C100N, 140, 700, 0),
    ("D1", LED, 270, 460, 180),
]

# 三个多脚网络各一笔画成一条线（同一网络上 3~4 个引脚全部落在同一条直线上）
WIRES = [
    ("VIN5V", [[140, 280], [140, 680]]),   # R3.1 -> R1.1 -> C3.1，三点共线
    ("CH1", [[180, 560], [360, 560]]),     # R1.2 -> C1.1 -> R2.1，三点共线
    ("CH2", [[180, 280], [360, 280]]),     # R3.2 -> C2.1 -> R4.1，三点共线
    ("CH1", [[250, 460], [250, 560]]),     # D1.1 支路：T 接在 CH1 干线中点，不与引脚点共点
]

# 6 个地脚各挂一个独立地符号
PORTS = [
    ("R2", "2"), ("R4", "2"), ("C1", "2"), ("C2", "2"), ("C3", "2"), ("D1", "2"),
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

    ok_w = True
    for net, pts in WIRES:
        for attempt in range(1, RETRY + 1):
            w = executor._add_wire(SID, pts, net)
            if w.get("ok"):
                tag = "" if attempt == 1 else f" (重试 {attempt - 1} 次)"
                print(f"wire {net:6s} {pts} ok=True{tag}")
                break
            print(f"wire {net:6s} 第 {attempt} 次失败: {json.dumps(w.get('error') or '', ensure_ascii=False)[:180]}")
            time.sleep(0.6)
        else:
            ok_w = False

    bad = []
    for des, pin in PORTS:
        for attempt in range(1, RETRY + 1):
            r = executor.execute_action(
                "attach_port", {"designator": des, "pin": pin, "net_name": "GND", "style": "gnd"}, SID
            )
            val = r.get("value") if isinstance(r.get("value"), dict) else {}
            if r.get("ok"):
                print(f"gnd {des}.{pin} ok=True at={val.get('at')}")
                break
            print(f"gnd {des}.{pin} 第 {attempt} 次失败: {json.dumps(r.get('error') or '', ensure_ascii=False)[:180]}")
            time.sleep(0.6)
        else:
            bad.append(f"{des}.{pin}")

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    task = next(t for t in json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
                if t["id"].startswith("L2_09"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"),
              "" if r.get("passed") else json.dumps(r.get("detail"), ensure_ascii=False)[:300])
    good = not fails and not bad and ok_w
    print("\nRESULT:", "PASS" if good else f"FAIL ({len(fails)} assertions, {len(bad)} ports, wires_ok={ok_w})")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())

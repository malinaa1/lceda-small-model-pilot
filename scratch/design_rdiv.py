"""造新模板 resistor_divider_rc：12V 分压到 1.5V + 电容滤波（holdout H02 的目标板）。

分压比：12 × R2/(R1+R2) = 12 × 10/(68+10) = 1.538V（8:1 取整到 E24 的代价，误差 +2.6%）。
*为什么不用精确的 70k*：库里 70k 只有 C4253269（P0603Y7002BNT，±0.1%），
实测放进去后 `attach_port` 报 `R1 没有 1 脚，实际有 []` —— 该料号的原理图符号没有引脚，
落不了图。68k 是 E24 标准值，料号多、符号正常，是工程上的正确取舍。
料号都是库里实搜出来的真编号（不是 C99 伪编号）：
    R1 68kΩ ±1%    C325627   R0603
    R2 10kΩ        C5879572  R0603
    C1 100nF       C183163   C0603

布局理由（不是随手摆的）：
    R1 —— R2 横排在 y=600 组成分压主链，C1 正下方挂在 R2.1 上，
    使 C1.1(620,660) 与 R2.1(620,600) 同一 x 列 —— 引线是纯竖直线，
    不会有折角，也不会竖穿别的器件本体（y=600 以上到 660 之间没有器件）。
    分压节点 TAP15 = R1.2 + R2.1 + C1.1 三点共网，T 形接在 R2.1 上。

用法：python scratch/design_rdiv.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "a923bf52-cbd3-4dc9-a7db-f821b0fb42f9"
R68K, R10K, C100N = "C325627", "C5879572", "C183163"

PLACE = [
    ("R1", R68K, 480, 600, 0),
    ("R2", R10K, 640, 600, 0),
    ("C1", C100N, 620, 500, 0),
]

STEPS = [
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VIN12", "style": "power"}),
    # via="wire" 是必须的：不写的话，第二次连同一网络时 executor 会走 join_net_via_port，
    # 给另一端补一个 power 端口符号 —— 于是同一个 TAP15 出现两个标签，DRC 记 duplicate_label。
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1",
                      "net": "TAP15", "via": "wire"}),
    ("connect_pins", {"a_designator": "C1", "a_pin": "2", "b_designator": "R2", "b_pin": "1",
                      "net": "TAP15", "via": "wire", "label": False}),
    ("attach_port", {"designator": "R2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),
]

EXPECT = {
    "VIN12": ["R1.1"],
    "TAP15": ["C1.2", "R1.2", "R2.1"],
    "GND": ["C1.1", "R2.2"],
}


def main() -> int:
    # 新起的会话是裸编辑器，工程/文档上下文要先激活，否则 place_symbol 报「打开原理图失败」
    op = executor.execute_action("open_schematic", {}, SID)
    print("打开原理图:", op.get("ok"), str(op.get("error") or "")[:120])
    if not op.get("ok"):
        return 1
    print("清板:", json.dumps(clear_schematic(SID), ensure_ascii=False))
    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} {lcsc} ok={r.get('ok')} {str(r.get('error') or '')[:70]}")

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        r = executor.execute_action(name, args, SID)
        val = r.get("value") if isinstance(r.get("value"), dict) else {}
        print(f"step {i:02d} {name:13s} ok={r.get('ok')} mode={val.get('mode')} {str(r.get('error') or '')[:90]}")
        if not r.get("ok"):
            bad.append((i, name, r.get("error")))

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    got = {k: sorted(v) for k, v in by_net.items() if k and k != "None"}
    print("\n网表:", json.dumps(got, ensure_ascii=False, sort_keys=True))
    print("期望:", json.dumps(EXPECT, ensure_ascii=False, sort_keys=True))

    ok_nets = got == EXPECT
    print("\n网表比对:", "PASS" if ok_nets else "FAIL")
    if not ok_nets:
        for k in sorted(set(got) | set(EXPECT)):
            if got.get(k) != EXPECT.get(k):
                print(f"  差异 {k}: got={got.get(k)} want={EXPECT.get(k)}")
    return 0 if (ok_nets and not bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())

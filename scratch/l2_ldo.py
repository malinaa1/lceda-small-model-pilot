"""L2 电路真实验收：5V→3.3V LDO 稳压 + 输入/输出去耦 + LED 指示。

器件全部实测可放置：
  U1  AMS1117-3.3V  C5205141（1 ADJ/VSS 左、2 Vout 左、3 Vin 左、4 Vout 右）
  C1/C2 100nF 0603  C183163（1 脚在上、2 脚在下）
  R1  0603          C5879572（1 左 2 右）
  D1  LED 红        C2286（rot180 后 1 脚 A 在左、2 脚 K 在右）

D1 必须 rot=180：实测 rot=0 时 C2286 的 2 脚(K, 阴极)在左边，会把阳极悬空、把
LED_NET 接到阴极 —— 电气上就是反的。这种"引脚朝向"必须靠回读发现。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor, schematic_verifier  # noqa: E402
from eval.runner import _clear_board  # noqa: E402

sid = sys.argv[1]

PARTS = [
    ("C183163", "C1", 300, 500, 0),
    ("C5205141", "U1", 600, 500, 0),
    ("C183163", "C2", 760, 500, 0),
    ("C5879572", "R1", 900, 500, 0),
    ("C2286", "D1", 1050, 500, 180),
]

STEPS = [
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("connect_pins", {"a_designator": "C1", "a_pin": "2", "b_designator": "U1", "b_pin": "3", "net": "VIN5V"}),
    ("label_pin", {"designator": "U1", "pin": "1", "net_name": "GND", "lead": 60, "offset": 0}),
    ("label_pin", {"designator": "U1", "pin": "2", "net_name": "V3V3", "lead": 40, "offset": 40}),
    ("connect_pins", {"a_designator": "U1", "a_pin": "4", "b_designator": "C2", "b_pin": "1", "net": "V3V3"}),
    ("connect_pins", {"a_designator": "C2", "a_pin": "1", "b_designator": "R1", "b_pin": "1", "net": "V3V3"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "D1", "b_pin": "1", "net": "LED_NET"}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
]

WANT = {
    "C1.2": "VIN5V", "U1.3": "VIN5V",
    "C1.1": "GND", "U1.1": "GND", "C2.2": "GND", "D1.2": "GND",
    "U1.2": "V3V3", "U1.4": "V3V3", "C2.1": "V3V3", "R1.1": "V3V3",
    "R1.2": "LED_NET", "D1.1": "LED_NET",
}


def pin_nets() -> dict[str, str]:
    raw = (executor.execute_action("read_schematic_netlist", {}, sid).get("value") or {}).get("netlist")
    if not raw:
        return {}
    d = json.loads(raw)
    out: dict[str, str] = {}
    for c in (d.get("components") or {}).values():
        des = (c.get("props") or {}).get("Designator")
        for num, info in (c.get("pinInfoMap") or {}).items():
            out[f"{des}.{num}"] = info.get("net") or ""
    return out


def main() -> int:
    _clear_board(sid)
    for lcsc, des, x, y, rot in PARTS:
        res = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, sid
        )
        print(f"place {des:<3} {lcsc} rot={rot} ok={res.get('ok')}")
        if not res.get("ok"):
            print("  err:", res.get("error"))

    ok_all = True
    for i, (act, args) in enumerate(STEPS, 1):
        res = executor.execute_action(act, args, sid)
        v = res.get("value") or {}
        good = res.get("ok") and v.get("ok", True)
        print(f"[{i}/{len(STEPS)}] {'OK ' if good else 'FAIL'} {act} {json.dumps(args, ensure_ascii=False)}")
        if not good:
            ok_all = False
            print("   ->", json.dumps(res, ensure_ascii=False)[:300])

    nets = pin_nets()
    print("\nPINS:", json.dumps(nets, ensure_ascii=False, sort_keys=True))
    bad = {k: {"want": WANT[k], "got": nets.get(k)} for k in WANT if nets.get(k) != WANT[k]}
    print("MISMATCH:", json.dumps(bad, ensure_ascii=False) if bad else "none")

    wires = (executor.execute_action("get_schematic_wires", {}, sid).get("value") or {}).get("items") or []
    for w in wires:
        print("  wire", w.get("net"), w.get("line"))

    gates = schematic_verifier.verify_schematic(sid)
    print("GATES:", json.dumps(gates.get("summary"), ensure_ascii=False))
    for f in gates.get("findings", []):
        print("   ", f["check"], f["status"], "|", str(f["message"])[:120])
    passed = ok_all and not bad and gates.get("ok")
    print("RESULT:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

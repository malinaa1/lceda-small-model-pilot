"""把「信号网用电源箭头旗标画」的模板步骤改成导线连接（connect_pins via=wire）。

规则：
  - 只看当前所有步骤都是 attach_port 的网络；
  - GND 类 / 电源轨类（VCC/VDD/VIN/VBUS/VBAT/V3V3/V5V/V2V5/VREF/USB_5V/3V3/5V/12V…）保持旗标不动；
  - 其余信号网：
      * 1 个脚：保持（外部输入/输出端口，本来就是旗标位）；
      * ≥2 个脚：删掉这些 attach_port，改成一串 connect_pins（引脚按 x 从大到小…不对：从左到右
        即 x 升序相邻配对），第 1 条插在原第一个 attach_port 的位置。
用法:
  python scratch/convert_signal_nets_to_wires.py            # dry-run
  python scratch/convert_signal_nets_to_wires.py --apply
  python scratch/convert_signal_nets_to_wires.py --self-test
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import pin_table  # noqa: E402

LIB = ROOT / "template" / "library"

_RAIL_RE = re.compile(r"^(VCC|VDD|GND|AGND|PGND|DGND|VSS|VIN|VBUS|VBAT|VSYS|V3V3|V5V|V2V5|V1V8|VREF|USB_5V|5V|3V3|12V)")
_RAIL_EXACT = {"V3", "V5"}


def is_rail(net: str, style: str) -> bool:
    if style == "gnd":
        return True
    u = str(net).upper()
    return u in _RAIL_EXACT or bool(_RAIL_RE.match(u))


def _pin_xy(t: dict, pin_ref: str) -> tuple[int, int] | None:
    lcsc_of = {b["designator"]: b["lcsc"] for b in t.get("bom", [])}
    place_of = {p["designator"]: p for p in t.get("place", [])}
    des, _, pn = pin_ref.partition(".")
    p = place_of.get(des)
    if not p:
        return None
    got = pin_table.pin_xy(lcsc_of.get(des, ""), p["x"], p["y"], p.get("rotation", 0), pn)
    if not got:
        return None
    return int(got["x"]), int(got["y"])


def _connect_step(net: str, a: str, b: str) -> dict:
    da, pa = a.split(".", 1)
    db, pb = b.split(".", 1)
    return {"action": "connect_pins", "arguments": {
        "a_designator": da, "a_pin": pa, "b_designator": db, "b_pin": pb, "net": net, "via": "wire"}}


def convert_template(t: dict) -> tuple[list[dict], list[dict]]:
    """返回 (new_steps, changes)。changes 里的每项 {net, removed, added}。"""
    steps = t.get("steps") or []
    by_net: dict[str, list[int]] = {}
    for i, s in enumerate(steps):
        if s.get("action") == "attach_port":
            by_net.setdefault(s["arguments"]["net_name"], []).append(i)
    removed: set[int] = set()
    inserts: dict[int, list[dict]] = {}
    changes: list[dict] = []
    nets = t.get("nets") or {}
    for net, idxs in by_net.items():
        # 该网若还有别的动作（导线/标签/connect）就跳过，不混改
        if any(s.get("action") != "attach_port" and (s.get("arguments") or {}).get("net") == net for s in steps):
            continue
        style = steps[idxs[0]]["arguments"].get("style", "power")
        if is_rail(net, style):
            continue
        pins = [str(p) for p in nets.get(net, [])]
        if len(pins) != 2 or len(idxs) != len(pins):
            # 只转 2 脚信号网（一步 connect_pins 就完）；3 脚以上先留旗标，避免链式连线中途失败
            continue
        pos = {p: _pin_xy(t, p) for p in pins}
        if any(v is None for v in pos.values()):
            continue
        order = sorted(pins, key=lambda p: (pos[p][0], pos[p][1]))
        new_steps = [_connect_step(net, order[k], order[k + 1]) for k in range(len(order) - 1)]
        removed.update(idxs)
        inserts[min(idxs)] = new_steps
        changes.append({"net": net, "removed": len(idxs), "added": len(new_steps),
                        "pairs": [(order[k], order[k + 1]) for k in range(len(order) - 1)]})
    out: list[dict] = []
    for i, s in enumerate(steps):
        if i in inserts:
            out.extend(inserts[i])
        if i not in removed:
            out.append(s)
    return out, changes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    n_files = 0
    for f in sorted(LIB.glob("*.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        if not (t.get("verified") or {}).get("placeable"):
            continue
        new_steps, changes = convert_template(t)
        if changes:
            n_files += 1
            print(f"{f.stem}: " + "; ".join(f"{c['net']}({c['removed']}ports->{c['added']}wires)" for c in changes))
            if args.apply:
                t["steps"] = new_steps
                f.write_text(json.dumps(t, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(("APPLIED " if args.apply else "DRY-RUN ") + f"{n_files} templates")
    return 0


def self_test() -> int:
    t = {
        "bom": [{"designator": "R1", "lcsc": "C5879572"}, {"designator": "R2", "lcsc": "C5879572"},
                {"designator": "C1", "lcsc": "C5879572"}],
        "place": [{"designator": "R1", "x": 200, "y": 400, "rotation": 0},
                  {"designator": "R2", "x": 400, "y": 400, "rotation": 0},
                  {"designator": "C1", "x": 600, "y": 400, "rotation": 0}],
        "nets": {"VCC": ["R1.1"], "SIG": ["R1.2", "R2.1"], "BUS3": ["R1.1", "R2.2", "C1.1"], "GND": ["C1.2"]},
        "steps": [
            {"action": "attach_port", "arguments": {"designator": "R1", "pin": "1", "net_name": "VCC", "style": "power"}},
            {"action": "attach_port", "arguments": {"designator": "R1", "pin": "2", "net_name": "SIG", "style": "power"}},
            {"action": "attach_port", "arguments": {"designator": "R2", "pin": "1", "net_name": "SIG", "style": "power"}},
            {"action": "attach_port", "arguments": {"designator": "R2", "pin": "2", "net_name": "BUS3", "style": "power"}},
            {"action": "attach_port", "arguments": {"designator": "C1", "pin": "1", "net_name": "BUS3", "style": "power"}},
            {"action": "attach_port", "arguments": {"designator": "R1", "pin": "1", "net_name": "BUS3", "style": "power"}},
            {"action": "attach_port", "arguments": {"designator": "C1", "pin": "2", "net_name": "GND", "style": "gnd"}},
        ],
    }
    # 注意 BUS3 与 VCC 共用 R1.1，仅做链生成测试
    new_steps, changes = convert_template(t)
    kinds = [(s["action"], s["arguments"].get("net_name") or s["arguments"].get("net")) for s in new_steps]
    by_net = {c["net"]: c for c in changes}
    assert "SIG" in by_net and by_net["SIG"]["added"] == 1, changes
    assert by_net["SIG"]["pairs"] == [("R1.2", "R2.1")], by_net["SIG"]
    assert "BUS3" not in by_net, by_net.get("BUS3")   # 3 脚网不转
    assert "VCC" not in by_net and "GND" not in by_net, changes
    assert sum(1 for a, _ in kinds if a == "attach_port") == 5, kinds   # VCC/GND + BUS3 的 3 个旗标仍在
    print("self-test ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

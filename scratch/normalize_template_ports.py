"""模板 attach_port 偏移规范化（美化 + 栅格对齐）。

背景：模板最初为“功能优先”，attach_port 用 offset 16/8/6 等非 5 栅格值错开端口，
真机录制时 ERC 报 NETOBJECTONGRID；且旧几何里地口被摆到引脚上方，图面很乱。
规则（配合 actions/geometry.attach_port_geometry 的新语义）：
  - 同器件同侧 30 以内没有别的端口 → offset=0 直出（最干净，也天然在栅格上）；
  - 同侧拥挤 → 保留原方向符号，只把幅值对齐到 5 栅格（最小 5）；方向不乱翻，避免引入新碰撞。
用法:
  python scratch/normalize_template_ports.py            # dry-run 打印改动
  python scratch/normalize_template_ports.py --apply    # 写回 template/library/*.json
  python scratch/normalize_template_ports.py --self-test
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import pin_table  # noqa: E402

LIB = ROOT / "template" / "library"
MIN_CLEAR = 30   # 同侧端口间距小于它算拥挤


def _snap5(v: float) -> int:
    return int(round(v / 5.0)) * 5


def normalize_offsets(t: dict) -> dict[int, int]:
    """返回 {step_index: new_offset}（0=直出）；只处理 attach_port 步骤。"""
    lcsc_of = {b["designator"]: b["lcsc"] for b in t.get("bom", [])}
    place_of = {p["designator"]: p for p in t.get("place", [])}
    ports = []
    for i, s in enumerate(t.get("steps") or []):
        if s.get("action") != "attach_port":
            continue
        a = s.get("arguments", {})
        d, pn = a.get("designator"), str(a.get("pin"))
        p = place_of.get(d)
        if not p:
            continue
        got = pin_table.pin_xy(lcsc_of.get(d, ""), p["x"], p["y"], p.get("rotation", 0), pn)
        if not got:
            continue
        side = got.get("side") or "top"
        coord = got["y"] if side in ("left", "right") else got["x"]
        ports.append({"idx": i, "d": d, "side": side, "coord": coord, "old": a.get("offset")})
    groups: dict[tuple, list[dict]] = {}
    for pt in ports:
        groups.setdefault((pt["d"], pt["side"]), []).append(pt)
    out: dict[int, int] = {}
    for grp in groups.values():
        coords = [g["coord"] for g in grp]
        for g in grp:
            crowded = any(c != g["coord"] and abs(c - g["coord"]) < MIN_CLEAR for c in coords)
            if not crowded:
                out[g["idx"]] = 0
                continue
            old = g["old"]
            if old in (None, 0):
                old = 40
            mag = abs(_snap5(old))
            if mag < 5:
                mag = 5
            out[g["idx"]] = mag if float(old) > 0 else -mag
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    changed_files = 0
    for f in sorted(LIB.glob("*.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        if not (t.get("verified") or {}).get("placeable"):
            continue
        new = normalize_offsets(t)
        diffs = []
        for idx, off in new.items():
            ag = t["steps"][idx]["arguments"]
            old = ag.get("offset")
            if old != off:
                diffs.append((idx, ag.get("designator"), ag.get("pin"), ag.get("net_name"), ag.get("style"), old, off))
                if args.apply:
                    ag["offset"] = off
        if diffs:
            changed_files += 1
            print(f"{f.stem}: {len(diffs)} changes")
            for d in diffs:
                print("   step%-2d %s.%s %s[%s] %s -> %s" % d)
            if args.apply:
                f.write_text(json.dumps(t, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(("APPLIED to " if args.apply else "DRY-RUN changed ") + str(changed_files) + " templates")
    return 0


def self_test() -> int:
    # 各侧单独一个端口 → 直出 0（即使旧 offset 非 0）
    base = {
        "bom": [{"designator": "R1", "lcsc": "C5879572"}, {"designator": "R2", "lcsc": "C5879572"}],
        "place": [{"designator": "R1", "x": 200, "y": 400, "rotation": 0},
                  {"designator": "R2", "x": 400, "y": 400, "rotation": 0}],
        "steps": [
            {"action": "attach_port", "arguments": {"designator": "R1", "pin": "1", "net_name": "VCC", "style": "power", "offset": 16}},
            {"action": "attach_port", "arguments": {"designator": "R1", "pin": "2", "net_name": "GND", "style": "gnd", "offset": 8}},
        ],
    }
    assert normalize_offsets(base) == {0: 0, 1: 0}, normalize_offsets(base)
    # 拥挤组（同侧 3 脚间距 20）：保号对齐 5 栅格
    b2 = {
        "bom": [{"designator": "U1", "lcsc": "C47773"}],
        "place": [{"designator": "U1", "x": 400, "y": 400, "rotation": 0}],
        "steps": [
            {"action": "attach_port", "arguments": {"designator": "U1", "pin": "1", "net_name": "A", "style": "power", "offset": 16}},
            {"action": "attach_port", "arguments": {"designator": "U1", "pin": "2", "net_name": "GND", "style": "gnd", "offset": 16}},
            {"action": "attach_port", "arguments": {"designator": "U1", "pin": "3", "net_name": "B", "style": "power", "offset": -8}},
        ],
    }
    o2 = normalize_offsets(b2)
    assert o2 == {0: 15, 1: 15, 2: -10}, o2
    # 省略 offset 的拥挤端口：按 +40
    b3 = {
        "bom": [{"designator": "U1", "lcsc": "C47773"}],
        "place": [{"designator": "U1", "x": 400, "y": 400, "rotation": 0}],
        "steps": [
            {"action": "attach_port", "arguments": {"designator": "U1", "pin": "1", "net_name": "A", "style": "power"}},
            {"action": "attach_port", "arguments": {"designator": "U1", "pin": "2", "net_name": "B", "style": "power"}},
        ],
    }
    assert normalize_offsets(b3) == {0: 40, 1: 40}, normalize_offsets(b3)
    print("self-test ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

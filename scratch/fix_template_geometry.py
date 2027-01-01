"""修正模板坐标与端口偏移（2027-01-01 真机验证 9 个转换模板后的修复）。

修复项：
  1. typec_16p_cc_5v_sink：撤回 connect_pins 信号线转换，恢复 f778c08 的 attach_port 版本
     （J1 16 脚同列左侧，引出的电源/信号线在 x=125 一列形成"栅栏"，connect_pins 的竖直走廊
      全部被判定相交；原版 offset=5 的端口互不冲突）。
  2. i2c_level_shifter_2n7002 / lm393_low_batt_alarm：器件坐标离格（203/458/713/968、
     233/468/703/938）→ 吸附到 5 栅格（离格导致端口吸附后导线变斜线、DRC NETOBJECTONGRID）。
  3. lm393 U1.3(VSENSE) / U1.6(GND) 的 -10/+10 折线端点落在相邻脚端口上（10 间距密集脚）
     → 改 0 直出；U1.4 -10、U1.2 +10、U1.5 -10 保持（最外/次外脚，端点不冲突）。
  4. dcdc U1.2(GND)、U1.5(VIN12V) 的 -10 落在邻脚行 → 改 0 直出。
  5. usb_uart U1 左侧 2..6 与右侧 14/15 的 -10 互相级联落在上一脚的折线角点 → 改 0 直出；
     最外脚 U1.1(+10)、U1.6(-10)、U1.13(-10)、U1.16(+10) 保持。

用法: python scratch/fix_template_geometry.py [--dry-run]
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "template" / "library"

TYPEC_BASE_COMMIT = "f778c08"
SNAP_TIDS = ("i2c_level_shifter_2n7002", "lm393_low_batt_alarm")
OFFSET_EDITS = {
    "lm393_low_batt_alarm": [("U1", "3", 0), ("U1", "6", 0)],
    "dcdc_buck_mt2492_3v3": [("U1", "2", 0), ("U1", "5", 0)],
    "usb_uart_ch340c_5v": [("U1", p, 0) for p in ("14", "15", "2", "3", "4", "5", "6")],
}


def snap5(v: int) -> int:
    return int(round(v / 5.0)) * 5


def set_offset(t: dict, des: str, pin: str, new_off: int) -> tuple:
    hits = []
    for s in t["steps"]:
        if s.get("action") == "attach_port":
            a = s.get("arguments", {})
            if a.get("designator") == des and str(a.get("pin")) == pin:
                hits.append(a)
    if len(hits) != 1:
        raise AssertionError(f"{des}.{pin} attach_port 命中 {len(hits)} 次（应为 1）")
    old = hits[0].get("offset")
    hits[0]["offset"] = new_off
    return old, new_off


def load(tid: str) -> tuple[Path, dict]:
    p = LIB / f"{tid}.json"
    return p, json.loads(p.read_text(encoding="utf-8"))


def save(p: Path, t: dict) -> None:
    p.write_text(json.dumps(t, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    dry = "--dry-run" in (argv or sys.argv)
    # 1) typec 恢复基线提交版本
    p = LIB / "typec_16p_cc_5v_sink.json"
    raw = subprocess.run(
        ["git", "show", f"{TYPEC_BASE_COMMIT}:template/library/typec_16p_cc_5v_sink.json"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout
    t = json.loads(raw)
    assert any(s.get("action") == "attach_port" and s["arguments"].get("pin") == "A5" for s in t["steps"]), "基线版本缺少 A5 attach_port"
    print(f"typec: 恢复基线 {TYPEC_BASE_COMMIT}（{len(t['steps'])} 步）")
    if not dry:
        save(p, t)

    # 2) 离格坐标吸附
    for tid in SNAP_TIDS:
        p, t = load(tid)
        moved = []
        for pl in t["place"]:
            nx, ny = snap5(pl["x"]), snap5(pl["y"])
            if (nx, ny) != (pl["x"], pl["y"]):
                moved.append((pl["designator"], (pl["x"], pl["y"]), (nx, ny)))
                pl["x"], pl["y"] = nx, ny
        print(f"{tid}: 吸附 {len(moved)} 个器件: {moved}")
        if not dry:
            save(p, t)

    # 3) 端口偏移
    for tid, edits in OFFSET_EDITS.items():
        p, t = load(tid)
        for des, pin, new_off in edits:
            old, new = set_offset(t, des, pin, new_off)
            print(f"{tid}: {des}.{pin} offset {old} -> {new}")
        if not dry:
            save(p, t)

    print("DONE" + (" (dry-run)" if dry else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

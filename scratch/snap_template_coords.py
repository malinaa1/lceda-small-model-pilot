"""liion_charger_3v3_guard 模板显式坐标吸附 5 栅格（2027-01-01 全量真机认证发现）。

该模板由旧脚本手写 add_wire / add_power_port 坐标，4 个点离格（352/366/712 ×2）：
  4 条 NETOBJECTONGRID，drc ok_effective=False。全部吸附到最近 5 栅格（352→350、366→365、712→710）。
会同时检查所有 add_wire 折点与 add_power_port 坐标；其它模板如有离格点也可复用。

用法: python scratch/snap_template_coords.py [tid ...] [--dry-run]   （缺省 liion_charger_3v3_guard）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "template" / "library"
DEFAULT_TIDS = ("liion_charger_3v3_guard",)


def snap5(v):
    return int(round(float(v) / 5.0)) * 5


def snap_template(t: dict) -> list[str]:
    changes = []
    for i, s in enumerate(t.get("steps", [])):
        a = s.get("arguments", {})
        if s.get("action") == "add_wire":
            pts = a.get("points") or []
            for pt in pts:
                nx, ny = snap5(pt[0]), snap5(pt[1])
                if (nx, ny) != (pt[0], pt[1]):
                    changes.append(f"step{i} add_wire {pt} -> [{nx},{ny}]")
                    pt[0], pt[1] = nx, ny
        elif s.get("action") == "add_power_port":
            nx, ny = snap5(a.get("x")), snap5(a.get("y"))
            if (nx, ny) != (a.get("x"), a.get("y")):
                changes.append(f"step{i} add_power_port ({a.get('x')},{a.get('y')}) -> ({nx},{ny})")
                a["x"], a["y"] = nx, ny
    return changes


def main(argv=None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    dry = "--dry-run" in args
    tids = [a for a in args if not a.startswith("--")] or list(DEFAULT_TIDS)
    for tid in tids:
        p = LIB / f"{tid}.json"
        t = json.loads(p.read_text(encoding="utf-8"))
        changes = snap_template(t)
        print(f"{tid}: {len(changes)} 处吸附")
        for c in changes:
            print("  ", c)
        if changes and not dry:
            p.write_text(json.dumps(t, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("DRY-RUN" if dry else "DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

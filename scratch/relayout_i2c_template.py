"""重排 i2c_level_shifter_2n7002 模板布局（2027-01-01 第二次真机验证后）。

原布局：上排 Q1 Q2 R1 R2，下排 R3 R4 C1 C2。Q1.2(SDA_33)→R1.2、Q1.3(SDA_5V)→R2.2
两条长线横穿整板（y=515 / y=615 走廊），把 Q2 到 R4 的 SCL_5V 出路堵死（NO_CLEAN_PATH）。

新布局（全部 rotation 0）：
  上排 y=755: R2(205) R4(460)            ← HV 侧上拉，各在对应 MOS 正上方
  中排 y=565: Q1(205) Q2(460) C1(715) C2(970)
  下排 y=335: R1(205) R3(460)            ← LV 侧上拉，各在对应 MOS 正下方
四条信号线（SDA_33/SDA_5V/SCL_33/SCL_5V）都是贴本体外侧的短正交线；电源/地用端口竖排。
网表不变，只改 place 坐标。

用法: python scratch/relayout_i2c_template.py [--dry-run]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "template" / "library"
TID = "i2c_level_shifter_2n7002"

NEW_PLACES = {
    "Q1": (205, 565),
    "Q2": (460, 565),
    "C1": (715, 565),
    "C2": (970, 565),
    "R1": (205, 335),
    "R3": (460, 335),
    "R2": (205, 755),
    "R4": (460, 755),
}


def main(argv=None) -> int:
    dry = "--dry-run" in (argv or sys.argv)
    p = LIB / f"{TID}.json"
    t = json.loads(p.read_text(encoding="utf-8"))
    seen = set()
    for pl in t["place"]:
        des = pl["designator"]
        if des in NEW_PLACES:
            nx, ny = NEW_PLACES[des]
            print(f"{des}: ({pl['x']},{pl['y']}) -> ({nx},{ny}) rot={pl.get('rotation', 0)}")
            pl["x"], pl["y"] = nx, ny
            seen.add(des)
    missing = set(NEW_PLACES) - seen
    if missing:
        raise SystemExit(f"place 缺失: {sorted(missing)}")
    for nx, ny in NEW_PLACES.values():
        assert nx % 5 == 0 and ny % 5 == 0, (nx, ny)
        assert 0 <= nx <= 1170 and 0 <= ny <= 825, (nx, ny)
    if dry:
        print("DRY-RUN")
        return 0
    p.write_text(json.dumps(t, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SAVED", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

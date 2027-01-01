"""DRAW 图面装饰（虚线分区框 + 标题 + 说明）的几何单测（纯函数 build_draw_traj.decor_spec）。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

import build_draw_traj as bdt  # noqa: E402


def _mk(summary="", name="测试电路"):
    tpl = {
        "id": "t", "name": name, "summary": summary,
        "bom": [{"designator": "R1", "lcsc": "C5879572"}, {"designator": "R2", "lcsc": "C5879572"}],
        "nets": {"VCC": ["R1.1"], "GND": ["R2.2"]},
    }
    plan = {
        "places": [
            {"action": "place_symbol", "arguments": {"lcsc": "C5879572", "designator": "R1", "x": 200, "y": 400, "rotation": 0}},
            {"action": "place_symbol", "arguments": {"lcsc": "C5879572", "designator": "R2", "x": 400, "y": 400, "rotation": 0}},
        ],
        "steps": [], "nets": tpl["nets"],
    }
    return tpl, plan


def test_box_covers_pins_with_margin_and_snapped():
    tpl, plan = _mk(summary="电阻分压说明")
    s = bdt.decor_spec(tpl, plan)
    # pins: R1 180..220, R2 380..420, y=400
    assert s["box"] == [80, 510, 440, 220], s["box"]
    assert s["tx"] == 95 and s["ty"] == 545, (s["tx"], s["ty"])
    assert s["nx"] == 95 and s["ny"] == 245, (s["nx"], s["ny"])
    assert s["title"] == "测试电路"
    assert s["note"] == "电阻分压说明"


def test_provenance_summary_falls_back_to_counts():
    tpl, plan = _mk(summary="由 design_h07.py 反解；2 器件")
    s = bdt.decor_spec(tpl, plan)
    assert s["note"] == "器件 2 · 网络 2 · 引脚 2", s["note"]


def test_empty_summary_falls_back_to_counts():
    tpl, plan = _mk(summary="")
    s = bdt.decor_spec(tpl, plan)
    assert s["note"].startswith("器件 2"), s["note"]


def test_box_clamped_to_sheet_and_snapped():
    tpl, plan = _mk(summary="x")
    plan["places"][0]["arguments"].update({"x": 60, "y": 60})
    plan["places"][1]["arguments"].update({"x": 100, "y": 100})
    s = bdt.decor_spec(tpl, plan)
    assert s["box"][0] >= 0 and s["ny"] >= 0, s
    assert all(v % 5 == 0 for v in (s["nx"], s["ny"], s["tx"], s["ty"])), s
    assert s["box"][0] + s["box"][2] > 100


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = 0
    for t in tests:
        try:
            t()
            print("PASS", t.__name__)
            passed += 1
        except AssertionError as e:
            print("FAIL", t.__name__, e)
        except Exception as e:  # noqa: BLE001
            print("ERROR", t.__name__, type(e).__name__, e)
    print(f"{passed}/{len(tests)} passed")
    return 0 if passed == len(tests) else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""attach_port 端口几何单测（纯函数 geometry.attach_port_geometry）。

规则（2027-01-01 美化 + 栅格对齐）：
  - 省略 offset：power 类端口朝上（+40），gnd 类端口朝下（−40）——「电源朝上、地朝下」。
  - offset == 0：直出——左右脚水平直出，上下脚垂直直出。
  - 显式 offset≠0：符号定方向（正=上/右，负=下/左），幅值对齐 5 栅格（最小 5）。
  - 端口坐标一律对齐 5 栅格（EDA 原理图栅格 0.05 inch，偏离会报 NETOBJECTONGRID）。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import geometry  # noqa: E402


def test_left_power_default_goes_up():
    px, py, pts = geometry.attach_port_geometry(460, 600, "left", "power", None)
    assert (px, py) == (420, 640), (px, py)
    assert pts == [[460, 600], [420, 600], [420, 640]], pts


def test_left_gnd_default_goes_down():
    px, py, pts = geometry.attach_port_geometry(460, 600, "left", "gnd", None)
    assert (px, py) == (420, 560), (px, py)
    assert pts == [[460, 600], [420, 600], [420, 560]], pts


def test_right_power_explicit_16_snaps_to_15_up():
    px, py, pts = geometry.attach_port_geometry(205, 470, "right", "power", 16)
    assert (px, py) == (245, 485), (px, py)
    assert pts == [[205, 470], [245, 470], [245, 485]], pts


def test_right_gnd_explicit_negative_goes_down_snapped():
    px, py, pts = geometry.attach_port_geometry(205, 430, "right", "gnd", -16)
    assert (px, py) == (245, 415), (px, py)
    assert pts == [[205, 430], [245, 430], [245, 415]], pts


def test_offset_zero_is_straight_horizontal():
    for side, px_ in (("left", 420), ("right", 500)):
        px, py, pts = geometry.attach_port_geometry(460, 600, side, "gnd", 0)
        assert (px, py) == (px_, 600), (side, px, py)
        assert pts == [[460, 600], [px_, 600]], (side, pts)


def test_tiny_offset_clamps_to_min_5():
    px, py, pts = geometry.attach_port_geometry(460, 600, "left", "power", 2)
    assert py == 605, py
    px, py, pts = geometry.attach_port_geometry(460, 600, "left", "gnd", -2)
    assert py == 595, py


def test_top_pin_default_straight_up():
    px, py, pts = geometry.attach_port_geometry(620, 520, "top", "power", None)
    assert (px, py) == (620, 560), (px, py)
    assert pts == [[620, 520], [620, 560]], pts


def test_bottom_pin_default_straight_down():
    px, py, pts = geometry.attach_port_geometry(620, 480, "bottom", "gnd", None)
    assert (px, py) == (620, 440), (px, py)
    assert pts == [[620, 480], [620, 440]], pts


def test_bottom_pin_explicit_offset_shifts_sideways_snapped():
    px, py, pts = geometry.attach_port_geometry(620, 480, "bottom", "gnd", 28)
    assert (px, py) == (650, 440), (px, py)
    assert pts == [[620, 480], [620, 440], [650, 440]], pts


def test_outputs_snapped_to_5_grid():
    px, py, pts = geometry.attach_port_geometry(203, 452, "left", "power", None)
    assert px % 5 == 0 and py % 5 == 0, (px, py)
    assert (px, py) == (165, 490), (px, py)


def test_unknown_side_behaves_like_top():
    px, py, pts = geometry.attach_port_geometry(620, 520, "whatever", "power", None)
    assert (px, py) == (620, 560), (px, py)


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

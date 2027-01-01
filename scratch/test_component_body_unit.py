"""器件本体矩形判定单测（geometry.component_body）。

背景（真实事故 2027-01-01 验证 9 个转换模板）：
  - pmos_reverse_protection 的 Q1（C15127，1 脚左、2 脚底、3 脚顶）被旧包围盒启发式
    （sx<sy → 竖直器件）判成「本体横跨引脚列 ±8」，左引脚引线从脚端直接穿本体，
    connect_pins 无路可走。
  - typec 16p 的 J1 全部 16 脚在同一列左侧（x=165），旧规则同样把本体压到引脚列上。
新规则：用引脚朝向（side）推本体边框——左脚的右侧是本体、右脚左侧、顶脚下侧、底脚上侧。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import geometry  # noqa: E402


def test_vertical_cap_between_top_bottom_pins():
    body = geometry.component_body([(710, 540, "bottom"), (710, 580, "top")])
    assert body == (702, 540, 718, 580), body


def test_horizontal_resistor_between_left_right_pins():
    body = geometry.component_body([(440, 560, "left"), (480, 560, "right")])
    assert body == (440, 552, 480, 568), body


def test_sot23_pmos_left_plus_top_bottom_pins_keeps_left_lead_clear():
    # Q1 C15127: 1 脚 (190,560,left)，2 脚 (210,540,bottom)，3 脚 (210,580,top)
    body = geometry.component_body([(190, 560, "left"), (210, 540, "bottom"), (210, 580, "top")])
    assert body == (190, 540, 214, 580), body
    x1, y1, x2, y2 = body
    # 左脚引线 (190,560)->(160,560) 不得穿过本体内部
    assert not geometry._seg_crosses_rect((190, 560), (160, 560), body)
    # 顶脚向上引线、底脚向下引线也不穿
    assert not geometry._seg_crosses_rect((210, 580), (210, 610), body)
    assert not geometry._seg_crosses_rect((210, 540), (210, 510), body)


def test_single_column_connector_body_extends_away_from_left_pins():
    pins = [(165, y, "left") for y in range(500, 651, 10)]
    body = geometry.component_body(pins)
    assert body == (165, 492, 181, 658), body
    for y in range(500, 651, 10):
        assert not geometry._seg_crosses_rect((165, y), (135, y), body), y


def test_opamp_ic_body_between_left_and_right_columns():
    pins = [(165, y, "left") for y in (550, 560, 570, 580)] + [(255, y, "right") for y in (550, 560, 570, 580)]
    body = geometry.component_body(pins)
    assert body == (165, 542, 255, 588), body


def test_npn_sot23_left_pin_and_right_pins():
    body = geometry.component_body([(185, 450, "left"), (205, 430, "right"), (205, 470, "right")])
    assert body == (185, 422, 205, 478), body


def test_unknown_sides_fall_back_to_bbox_heuristic():
    horizontal = geometry.component_body([(0, 0, ""), (40, 10, "")])
    assert horizontal == (6, -8, 34, 18), horizontal
    vertical = geometry.component_body([(0, 0, ""), (10, 40, "")])
    assert vertical == (-8, 6, 18, 34), vertical


def test_fewer_than_two_pins_returns_none():
    assert geometry.component_body([]) is None
    assert geometry.component_body([(10, 10, "left")]) is None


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

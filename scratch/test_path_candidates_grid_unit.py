"""path_candidates / ortho_path 栅格单测。

真实事故（2027-01-01 opamp_lm358_noninv_gain2 真机验证）：
  AMP_OUT/INP 两条 connect_pins 走线选了「中途上下绕开」候选，midy=(la[1]+lb[1])//2 + dy，
  580 与 565 的中点是 572.5，向下取整 572 后 +60 = 632 —— 不在 5 栅格上，
  EDA 官方 DRC 对整条导线报 NETOBJECTONGRID（2 条线各 1 个错）。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import geometry  # noqa: E402


def _on_grid(pt):
    return pt[0] % 5 == 0 and pt[1] % 5 == 0


def _assert_orthogonal(pts):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        assert x1 == x2 or y1 == y2, f"diagonal {x1, y1}->{x2, y2} in {pts}"


def test_candidates_for_opamp_amp_out_all_on_grid():
    a = {"x": 165, "y": 580, "side": "left"}
    b = {"x": 690, "y": 565, "side": "left"}
    cands = geometry.path_candidates(a, b)
    assert len(cands) >= 5, len(cands)
    for c in cands:
        _assert_orthogonal(c)
        for pt in c:
            assert _on_grid(pt), f"off-grid {pt} in candidate {c}"
        assert c[0] == [165, 580] and c[-1] == [690, 565], c


def test_candidates_same_row_no_offgrid():
    a = {"x": 460, "y": 600, "side": "left"}
    b = {"x": 900, "y": 600, "side": "left"}
    for c in geometry.path_candidates(a, b):
        _assert_orthogonal(c)
        for pt in c:
            assert _on_grid(pt), (pt, c)


def test_mid_detour_clears_row_for_adjacent_pins():
    # 650/660 这类和不为偶数的中点也必须落到 5 栅格
    a = {"x": 150, "y": 590, "side": "left"}
    b = {"x": 470, "y": 575, "side": "right"}
    for c in geometry.path_candidates(a, b):
        _assert_orthogonal(c)
        for pt in c:
            assert _on_grid(pt), (pt, c)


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

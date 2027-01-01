"""清板时装饰图元清理的单测（不碰 EDA：monkeypatch executor 调用）。

覆盖：
  - is_clean 必须把残留的 text/rect 装饰图元判为「不干净」（用户截图实锤过残留框）。
  - is_clean 在装饰查询失败时放行（不因一次调用抖动把整板清板判失败）。
  - _clear_board_once 第一件事就是删 decor 图元（在器件/导线批量删除之前）。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

import build_traj_v2 as v2mod  # noqa: E402
from eval import runner  # noqa: E402


def _fake_state(comps_count=1, wires_count=0, decor=None, invoke_ok=True):
    calls = []

    def execute_action(action, arguments, session_id, **kw):
        calls.append((action, arguments))
        if action == "get_schematic_components":
            return {"ok": True, "value": {"count": comps_count, "items": []}}
        if action == "get_schematic_wires":
            return {"ok": True, "value": {"count": wires_count, "items": []}}
        if action == "delete_schematic_primitives":
            return {"ok": True, "value": {}}
        if action in ("get_pcb_components", "get_pcb_tracks", "get_pcb_vias"):
            return {"ok": True, "value": {"items": []}}
        return {"ok": True, "value": {}}

    def invoke(session_id, js, args=None, timeout_ms=15000):
        if not invoke_ok:
            return {"ok": False, "error": {"message": "boom"}}
        if "return {texts" in js:  # decor_counts 合并查询（build_traj_v2._DECOR_COUNT_JS）
            return {"ok": True, "value": {"texts": len((decor or {}).get("texts", [])), "rects": len((decor or {}).get("rects", []))}}
        if "sch_PrimitiveText" in js:
            return {"ok": True, "value": {"ids": list((decor or {}).get("texts", []))}}
        if "sch_PrimitiveRectangle" in js:
            return {"ok": True, "value": {"ids": list((decor or {}).get("rects", []))}}
        return {"ok": True, "value": {}}

    return execute_action, invoke, calls


def _patch(monkeypatch_targets):
    for obj, name, val in monkeypatch_targets:
        setattr(obj, name, val)


def test_is_clean_false_when_decor_remains():
    ex, inv, _ = _fake_state(decor={"texts": ["t1", "t2"], "rects": ["r1"]})
    _patch([
        (v2mod.executor, "execute_action", ex),
        (v2mod.executor, "invoke", inv),
        (v2mod.sv, "snapshot_schematic", lambda sid: {"netlist": {}}),
        (v2mod.sv, "_netlist_pins", lambda nl: []),
    ])
    assert v2mod.is_clean("sid-x") is False


def test_is_clean_true_when_no_decor_and_no_net():
    ex, inv, _ = _fake_state(decor={"texts": [], "rects": []})
    _patch([
        (v2mod.executor, "execute_action", ex),
        (v2mod.executor, "invoke", inv),
        (v2mod.sv, "snapshot_schematic", lambda sid: {"netlist": {}}),
        (v2mod.sv, "_netlist_pins", lambda nl: []),
    ])
    assert v2mod.is_clean("sid-x") is True


def test_is_clean_permissive_when_decor_query_fails():
    ex, inv, _ = _fake_state(invoke_ok=False)
    _patch([
        (v2mod.executor, "execute_action", ex),
        (v2mod.executor, "invoke", inv),
        (v2mod.sv, "snapshot_schematic", lambda sid: {"netlist": {}}),
        (v2mod.sv, "_netlist_pins", lambda nl: []),
    ])
    assert v2mod.is_clean("sid-x") is True


def test_clear_board_once_removes_decor_before_components():
    ex, inv, calls = _fake_state(decor={"texts": ["t1"], "rects": ["r1"]})
    _patch([(runner.executor, "execute_action", ex), (runner.executor, "invoke", inv)])
    removed = runner._clear_board_once("sid-x")
    assert removed["texts"] == ["t1"] and removed["rects"] == ["r1"], removed
    del_types = [args.get("type") for a, args in calls if a == "delete_schematic_primitives"]
    assert "text" in del_types and "rectangle" in del_types, del_types
    # 第一个实际删除动作必须是 decor（text/rectangle），不能排在器件删除之后
    first_delete = next(args.get("type") for a, args in calls if a == "delete_schematic_primitives")
    assert first_delete in ("text", "rectangle"), first_delete


def main():
    import inspect
    # 极简 monkeypatch：setattr 后统一在 finally 还原
    originals = []
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = 0
    for t in tests:
        saved = {}
        for obj in (v2mod.executor, v2mod.sv, runner.executor):
            for name in ("execute_action", "invoke", "snapshot_schematic", "_netlist_pins"):
                if hasattr(obj, name) and (obj, name) not in saved:
                    saved[(obj, name)] = getattr(obj, name)
        try:
            t()
            print("PASS", t.__name__)
            passed += 1
        except AssertionError as e:
            print("FAIL", t.__name__, e)
        except Exception as e:  # noqa: BLE001
            print("ERROR", t.__name__, type(e).__name__, e)
        finally:
            for (obj, name), val in saved.items():
                setattr(obj, name, val)
    print(f"{passed}/{len(tests)} passed")
    return 0 if passed == len(tests) else 1


if __name__ == "__main__":
    raise SystemExit(main())

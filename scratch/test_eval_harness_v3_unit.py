"""eval_harness_v3_4b 单测：JSON 抽取容错 + 分级 max_new 选择（离线，不碰 GPU/EDA）。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scratch"))

from eval_harness_v3_4b import extract_json, max_new_for_level  # noqa: E402


def test_extract_plain():
    assert extract_json('{"id":"W01","netlist":{"A":["R1.1"]}}') == {"id": "W01", "netlist": {"A": ["R1.1"]}}


def test_extract_fenced():
    txt = '好的：\n```json\n{"id":"W02","behavior":"generate","actions":[],"netlist":{}}\n```'
    assert extract_json(txt)["id"] == "W02"


def test_extract_trailing_junk_uses_first_object():
    # 旧版 find('{')..rfind('}') 会跨两个对象导致整段解析失败；新版回退到 raw_decode 第一个完整对象
    txt = '{"id":"W03","behavior":"generate","actions":[],"netlist":{"GND":["R1.1"]}}\n补充说明 {"note":1}'
    got = extract_json(txt)
    assert got is not None and got["id"] == "W03" and got["netlist"] == {"GND": ["R1.1"]}


def test_extract_truncated_returns_none():
    assert extract_json('{"id":"W04","behavior":"generate","actions":[{"tool":"connect"') is None


def test_extract_final_prefix():
    assert extract_json('FINAL: {"netlist_ok": true}') == {"netlist_ok": True}


def test_max_new_by_level():
    assert max_new_for_level("T4") == 1200
    assert max_new_for_level("T5") == 1200
    assert max_new_for_level("t5") == 1200
    for lv in ("T1", "T2", "T3", "EDGE", None, ""):
        assert max_new_for_level(lv) == 800


def test_bug_regression_task_ids():
    # 回归：旧判断 any(x in tid for x in ("T4","T5")) 对 W01..W40 永远为假；新实现只看 level 字段
    import json
    tasks = json.loads((ROOT / "eval/harness_pack_v3/holdout_tasks_v3.json").read_text(encoding="utf-8"))["tasks"]
    lv = {t["id"]: t.get("level") for t in tasks}
    assert sum(1 for t in tasks if max_new_for_level(lv[t["id"]]) == 1200) == 22  # 16 个 T4 + 6 个 T5
    assert not any(("T4" in tid or "T5" in tid) for tid in lv)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print(f"ALL {len(fns)} TESTS PASSED")

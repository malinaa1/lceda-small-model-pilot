"""build_wformat_rows 单测（离线，不碰 GPU/EDA）。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "scratch")):
    if p not in sys.path:
        sys.path.insert(0, p)

import build_wformat_rows as bw  # noqa: E402


def test_pin_defs_passive():
    assert bw.pin_defs_for("C183163") == "1、2（无极性）"
    assert bw.pin_defs_for("C5879572") == "1、2（无极性）"


def test_pin_defs_ic():
    s = bw.pin_defs_for("C504549")
    assert s.startswith("1=GND, 2=TRIG") and "8=VCC" in s


def test_render_md_sections():
    md = bw.render_task_md("WF_x_v0_s0", "需求句", ["| C1 | C183163 | 100nF | 1、2（无极性） | 0603 |"])
    for needle in ("# WF_x_v0_s0", "## 需求（用户原话）", "## 可用器件清单", "| 位号 | LCSC | 型号/值 | 引脚定义 | 封装 |",
                   "## 提交格式", '"netlist": {"网络名"', "名字不参与判分"):
        assert needle in md, needle


def test_build_all_v1_counts_and_contract():
    rows = bw.build_all(max_var=1, styles=(0,))
    assert len(rows) == 19  # 19 个可放置模板
    for r in rows:
        assert r["task_type"] == "WFMT" and r["split"] == "train"
        assert r["messages"][0]["content"] == bw.SYS_W
        ans = json.loads(r["messages"][2]["content"])
        assert ans["behavior"] == "generate" and ans["actions"] == [] and ans["netlist"]
        assert ans["id"] == r["id"]


def test_variant_net_renaming_matches_draw_rule():
    rows = bw.build_all(max_var=2, styles=(0,))
    v1 = [r for r in rows if r["meta"]["vi"] == 1]
    assert len(v1) == 19
    for r in v1:
        nets = json.loads(r["messages"][2]["content"])["netlist"]
        non_gnd = [k for k in nets if k not in ("GND", "AGND", "PGND", "DGND")]
        if r["meta"]["renamed_nets"]:
            assert all(k.endswith("_1") for k in non_gnd), (r["id"], non_gnd)


def test_validate_rejects_bad_rows():
    rows = bw.build_all(max_var=1, styles=(0,))
    r = json.loads(json.dumps(rows[0]))
    exp = json.loads(r["messages"][2]["content"])["netlist"]
    ok, why = bw.validate_row(r, exp)
    assert ok and why == "ok"
    # 篡改答案网表 → mismatch
    bad = json.loads(json.dumps(r))
    ans = json.loads(bad["messages"][2]["content"])
    ans["netlist"] = {"X": ["R1.1"]}
    bad["messages"][2]["content"] = json.dumps(ans, ensure_ascii=False)
    ok, why = bw.validate_row(bad, exp)
    assert not ok and why == "answer_netlist_mismatch"
    # 改系统提示词 → mismatch
    bad2 = json.loads(json.dumps(r))
    bad2["messages"][0]["content"] = "x"
    assert bw.validate_row(bad2, exp) == (False, "system_prompt_mismatch")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print(f"ALL {len(fns)} TESTS PASSED")

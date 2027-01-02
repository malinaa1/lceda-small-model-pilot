"""prep_4b_mix_v5 单测（纯函数；不载 processor、不碰 GPU/EDA）。"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT / "scratch"))

import prep_4b_mix_v5 as mv  # noqa: E402
from test_prep_4b_mix_v4_unit import make_base, make_draw_record  # noqa: E402


def make_wfmt_record(wid="WF_tpl_v0_s0"):
    ans = {"id": wid, "behavior": "generate", "actions": [], "netlist": {"GND": ["R1.2", "C1.1"], "OUT": ["R1.1", "C1.2"]}}
    return {
        "task_type": "WFMT", "id": wid, "split": "train", "loss_mask": "assistant_only",
        "messages": [
            {"role": "system", "content": mv.SYS_W},
            {"role": "user", "content": "# WF_tpl（题面）\n\n## 需求（用户原话）\n\nRC\n\n## 提交格式\n\n```json\n{}\n```"},
            {"role": "assistant", "content": json.dumps(ans, ensure_ascii=False, separators=(",", ":"))},
        ],
        "meta": {"template": "tpl", "tokens": 500},
    }


def mutate(rec, fn):
    r = json.loads(json.dumps(rec))
    fn(r)
    return r


def test_categorize_wfmt():
    assert mv.categorize_row(make_wfmt_record()) == "WFMT"
    assert mv.categorize_row(make_draw_record()) == "DRAW"
    assert mv.categorize_row(make_base("KNOW", 1)) == "KNOW"
    assert mv.categorize_row(make_base("TOOL", 1)) == "TOOL"
    assert mv.categorize_row(make_base("OTHER", 1)) == "OTHER"


def test_validate_wfmt_ok():
    assert mv.validate_wfmt_row(make_wfmt_record()) == (True, "ok")


def test_validate_wfmt_rejections():
    R = make_wfmt_record()
    cases = [
        (mutate(R, lambda r: r.update(task_type="AGENT")), "task_type"),
        (mutate(R, lambda r: r["messages"][0].update(content="别的系统提示")), "system_prompt_mismatch"),
        (mutate(R, lambda r: r["messages"][1].update(content="无提交格式")), "user_prompt_shape"),
        (mutate(R, lambda r: r["messages"][2].update(content="not json")), "answer_not_json"),
        (mutate(R, lambda r: r["messages"][2].update(content=json.dumps({"behavior": "generate", "actions": [], "netlist": {}}))), "answer_netlist_empty"),
        (mutate(R, lambda r: r["messages"][2].update(content=json.dumps({"behavior": "generate", "actions": [], "netlist": {"A": ["R1"]}}))), "answer_netlist_pins"),
        (mutate(R, lambda r: r["meta"].update(tokens=2000)), "tokens_over_budget"),
        (mutate(R, lambda r: r.update(id="")), "missing_id"),
    ]
    for rec, why in cases:
        assert mv.validate_wfmt_row(rec) == (False, why), why


def test_build_mix_keeps_base_full():
    base = [make_base("KNOW", i) for i in range(12)] + [make_base("TOOL", i) for i in range(8)] + \
           [make_base("OTHER", i) for i in range(6)]
    draws = [make_draw_record(f"drawseg#tpl#v0#s{i}", kind="segment", is_final=(i == 1)) for i in range(2)]
    wfmt = [make_wfmt_record(f"WF_tpl_v0_s{s}") for s in range(3)]
    rows, stats = mv.build_mix(base, draws, wfmt, random.Random(1), forbid_uuids=set())
    assert len(rows) == len(base) + 2 + 3  # 一行底料都没砍
    assert stats["result_counts"] == {"KNOW": 12, "TOOL": 8, "OTHER": 6, "DRAW": 2, "WFMT": 3}
    assert stats["draw_valid"] == 2 and stats["wfmt_valid"] == 3
    assert abs(sum(stats["result_ratios"].values()) - 1.0) < 1e-3


def test_bad_draw_does_not_shrink_base():
    base = [make_base("KNOW", i) for i in range(10)]
    bad = make_draw_record("draw#tpl#v0", passed=False)
    rows, stats = mv.build_mix(base, [bad], [], random.Random(2))
    assert len(rows) == 10
    assert stats["draw_valid"] == 0 and stats["draw_rejected"] == 1
    assert stats["draw_rejected_reasons"] == {"meta_not_passed": 1}


def test_forbidden_uuid_blocks_draw_and_wfmt():
    d = make_draw_record("drawseg#tpl#v0#s0", kind="segment", is_final=False)
    d["board_uuid"] = "deadbeef"
    w = make_wfmt_record()
    w["board_uuid"] = "deadbeef"
    rows, stats = mv.build_mix([make_base("KNOW", 0)], [d], [w], random.Random(3), forbid_uuids={"deadbeef"})
    assert stats["draw_valid"] == 0 and stats["wfmt_valid"] == 0
    assert stats["draw_rejected_reasons"] == {"forbidden_uuid": 1}
    assert stats["wfmt_rejected_reasons"] == {"forbidden_uuid": 1}
    assert len(rows) == 1


def test_dup_ids_rejected_across_draw_and_wfmt():
    d = make_draw_record("same#id")
    w = make_wfmt_record("same#id")
    rows, stats = mv.build_mix([], [d], [w], random.Random(4))
    assert stats["draw_valid"] == 1 and stats["wfmt_valid"] == 0
    assert stats["wfmt_rejected_reasons"] == {"dup_id": 1}


def test_wfmt_does_not_contain_draw_marker():
    rows, _ = mv.build_mix([], [], [make_wfmt_record()], random.Random(5))
    assert "[TASK:DRAW]" not in json.dumps(rows[0]["messages"], ensure_ascii=False)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print(f"ALL {len(fns)} TESTS PASSED")

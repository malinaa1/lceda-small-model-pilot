"""Unit tests for scratch/prep_4b_mix_v4.py — pure functions + synthetic plan-only CLI."""
from __future__ import annotations

import json
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT / "scratch"))

import prep_4b_mix_v4 as mv  # noqa: E402


def make_draw_record(rid="draw#tpl#v0", kind="full", is_final=True, passed=True, tokens=900, drc=None):
    meta = {"sub": "draw_test", "kind": kind, "passed": passed, "tokens": tokens, "readback_ok": True,
            "failed_actions": [], "template": rid.split("#")[1] if "#" in rid else "tpl", "variant": rid, "style": 0}
    if kind == "segment":
        meta["is_final"] = is_final
    if drc is not None:
        meta["drc"] = drc
    elif kind == "full" or is_final:
        meta["drc"] = {"ok_effective": True, "ok_strict": True}
    else:
        meta["drc"] = {"skipped": True, "reason": "partial_segment_no_drc"}
    return {
        "task_type": "DRAW", "id": rid, "board_uuid": None, "split": "train", "images": [],
        "messages": [
            {"role": "system", "content": "[TASK:DRAW] 你是绘图助手。"},
            {"role": "user", "content": "需求：RC 滤波点亮 LED"},
            {"role": "assistant", "content": '{"actions":[{"tool":"place_symbol","args":{}}]}'},
            {"role": "tool", "content": '[{"tool":"place_symbol","ok":true}]'},
            {"role": "assistant", "content": 'FINAL: {"netlist_ok":true,"behavior":"generate"}'},
        ],
        "loss_mask": "assistant_only", "meta": meta,
    }


def mutate(rec, fn):
    r = json.loads(json.dumps(rec))
    fn(r)
    return r


def make_base(cat, i):
    if cat == "KNOW":
        return {"_src": "p0_know", "task_type": "KNOW", "uuid": f"k{i}",
                "messages": [{"role": "system", "content": "[TASK:KNOW] 你是"}, {"role": "user", "content": f"q{i}"}]}
    if cat == "TOOL":
        return {"_src": "tool_traj_m0", "task_type": "TOOL", "uuid": f"t{i}",
                "messages": [{"role": "system", "content": "[TASK:TOOL] 你是"}, {"role": "user", "content": f"q{i}"}]}
    return {"_src": "p0_action", "task_type": "AGENT", "uuid": f"o{i}",
            "messages": [{"role": "system", "content": "[TASK:AGENT] 你是"}, {"role": "user", "content": f"q{i}"}]}


def test_categorize_row_buckets():
    assert mv.categorize_row(make_draw_record()) == "DRAW"
    assert mv.categorize_row({"_src": "x", "task_type": "AGENT",
                              "messages": [{"role": "system", "content": "[TASK:DRAW] 你是"}]}) == "DRAW"
    assert mv.categorize_row({"task_type": "KNOW", "_src": "p0_know", "messages": []}) == "KNOW"
    assert mv.categorize_row({"task_type": "BOARD_QA", "_src": "osh_board_qa", "messages": []}) == "KNOW"
    assert mv.categorize_row({"task_type": "TOOL", "_src": "tool_traj_m3", "messages": []}) == "TOOL"
    assert mv.categorize_row({"task_type": "TEMPLATE", "_src": "tpl_v4", "messages": []}) == "OTHER"
    assert mv.categorize_row({"task_type": "AGENT", "_src": "p0_action", "messages": []}) == "OTHER"
    assert mv.categorize_row({"task_type": "EDGE", "_src": "v5_edge_tpl", "messages": []}) == "OTHER"


def test_validate_draw_record_happy_paths():
    assert mv.validate_draw_record(make_draw_record()) == (True, "ok")
    seg_nf = make_draw_record(rid="drawseg#tpl#v0#s0", kind="segment", is_final=False)
    assert mv.validate_draw_record(seg_nf) == (True, "ok")
    seg_f = make_draw_record(rid="drawseg#tpl#v0#s1", kind="segment", is_final=True)
    assert mv.validate_draw_record(seg_f) == (True, "ok")


def test_validate_draw_record_rejections():
    R = make_draw_record()
    cases = [
        (mutate(R, lambda r: r.update(task_type="AGENT")), "task_type"),
        (mutate(R, lambda r: r["messages"][0].update(content="[TASK:AGENT] 你是")), "system_prefix"),
        (mutate(R, lambda r: r["messages"][1].update(content="需[求知] [TASK:KNOW] 混入")), "marker_in_tail:[TASK:KNOW]"),
        (mutate(R, lambda r: r["messages"][2].update(content='{"actions":[],"note":"[TASK:DRAW]"}')), "marker_in_tail:[TASK:DRAW]"),
        (mutate(R, lambda r: r["meta"].update(quarantine_reason="variant_final_netlist_mismatch")), "quarantined"),
        (mutate(R, lambda r: r["meta"].update(passed=False)), "meta_not_passed"),
        (mutate(R, lambda r: r["meta"].update(failed_actions=[{"action": "attach_port", "error": "x"}])), "failed_actions"),
        (mutate(R, lambda r: r["meta"].update(readback_ok=False)), "readback_not_ok"),
        (mutate(R, lambda r: r["meta"].update(tokens=1281)), "tokens_over_budget"),
        (mutate(R, lambda r: r["meta"].pop("tokens")), "tokens_over_budget"),
        (mutate(R, lambda r: r["meta"].update(drc={"ok_effective": False, "ok_strict": False})), "drc_not_effective"),
        (mutate(R, lambda r: r["meta"].update(drc={})), "drc_not_effective"),
        (mutate(make_draw_record(kind="segment", is_final=False),
                lambda r: r["meta"].update(drc={"ok_effective": True})), "partial_segment_drc_unexpected"),
        (mutate(R, lambda r: r["messages"].pop()), "final_line"),
        (mutate(R, lambda r: r["messages"][-1].update(content='FINAL: {"netlist_ok":false,"behavior":"generate"}')),
         "final_netlist_not_ok"),
        (mutate(R, lambda r: r["messages"][-1].update(content="FINAL: not-json")), "final_json"),
        (mutate(R, lambda r: r.update(id="")), "missing_id"),
        (mutate(R, lambda r: r.update(messages=r["messages"][:2])), "messages_shape"),
    ]
    for rec, want in cases:
        ok, why = mv.validate_draw_record(rec)
        assert ok is False and why == want, (want, ok, why)
    ok, why = mv.validate_draw_record(make_draw_record(tokens=1280))
    assert ok is True, (ok, why)


def test_allocate_budget_exact_ratios():
    b = mv.allocate_budget(216, 1014, 600, 561)
    assert b == {"total": 480, "draw": 216, "know": 144, "tool": 48, "other": 72}, b
    assert abs(b["draw"] / b["total"] - 0.45) < 1e-9
    assert abs(b["know"] / b["total"] - 0.30) < 1e-9
    assert abs(b["tool"] / b["total"] - 0.10) < 1e-9


def test_allocate_budget_pool_shortfalls_and_caps():
    b = mv.allocate_budget(216, 50, 600, 561)
    # 总预算 T=480 不变：KNOW 池不够时，没用掉的名额转给 OTHER 补齐（约束只设上限）
    assert b == {"total": 480, "draw": 216, "know": 50, "tool": 48, "other": 166}, b
    assert b["draw"] / b["total"] >= 0.45 and b["know"] / b["total"] <= 0.30 and b["tool"] / b["total"] <= 0.10
    b = mv.allocate_budget(216, 1014, 600, 10)
    assert b == {"total": 418, "draw": 216, "know": 144, "tool": 48, "other": 10}, b
    b = mv.allocate_budget(216, 1014, 600, 561, max_total=300)
    assert b == {"total": 300, "draw": 216, "know": 84, "tool": 0, "other": 0}, b
    assert b["draw"] / b["total"] >= 0.45 and b["know"] / b["total"] <= 0.30
    b = mv.allocate_budget(10, 100, 100, 100)
    assert b == {"total": 22, "draw": 10, "know": 6, "tool": 2, "other": 4}, b
    assert b["draw"] / b["total"] >= 0.45
    assert mv.allocate_budget(0, 100, 100, 100) == {"total": 0, "draw": 0, "know": 0, "tool": 0, "other": 0}
    b1 = mv.allocate_budget(1, 100, 100, 100)
    assert b1["total"] == 2 and b1["draw"] == 1, b1


def test_build_mix_synthetic_ratios_isolation_and_rejects():
    base = [make_base("KNOW", i) for i in range(30)] + [make_base("TOOL", i) for i in range(20)] \
        + [make_base("OTHER", i) for i in range(20)]
    draws = [make_draw_record(rid=f"draw#t{k}#v0") for k in range(5)]
    draws.append(mutate(make_draw_record(rid="draw#bad1#v0"), lambda r: r["meta"].update(passed=False)))
    draws.append(make_draw_record(rid="draw#t0#v0"))  # duplicate id
    rows, stats = mv.build_mix(base, draws, random.Random(1))
    assert stats["budget"] == {"total": 11, "draw": 5, "know": 3, "tool": 1, "other": 2}, stats["budget"]
    assert len(rows) == 11
    assert stats["result_counts"] == {"DRAW": 5, "KNOW": 3, "TOOL": 1, "OTHER": 2}, stats["result_counts"]
    assert stats["draw_rejected"] == 2
    assert stats["rejected_reasons"].get("meta_not_passed") == 1
    assert stats["rejected_reasons"].get("dup_id") == 1
    assert rows and all(r for r in rows)
    for r in rows:
        cat = mv.categorize_row(r)
        if cat == "DRAW":
            assert r["messages"][0]["content"].startswith("[TASK:DRAW]")
        else:
            assert "[TASK:DRAW]" not in str(r["messages"][0].get("content") or "")


def test_build_mix_rejects_forbidden_uuid():
    base = [make_base("KNOW", i) for i in range(10)]
    bad = make_draw_record(rid="draw#leak#v0")
    bad["board_uuid"] = "uuid-in-holdout"
    rows, stats = mv.build_mix(base, [bad], random.Random(2), forbid_uuids={"uuid-in-holdout"})
    assert rows == [] and stats["budget"]["total"] == 0
    assert stats["rejected_reasons"].get("forbidden_uuid") == 1


def test_build_mix_no_draw_returns_empty_with_pools():
    base = [make_base("KNOW", i) for i in range(4)] + [make_base("TOOL", i) for i in range(2)] \
        + [make_base("OTHER", i) for i in range(3)]
    rows, stats = mv.build_mix(base, [], random.Random(3))
    assert rows == []
    assert stats["pools"] == {"know": 4, "tool": 2, "other": 3, "base_draw": 0, "draw_candidates": 0}
    assert stats["budget"]["total"] == 0


def test_plan_only_cli_with_synthetic_base():
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        (tdp / "train.jsonl").write_text(
            "\n".join(json.dumps(make_base(c, i), ensure_ascii=False) for c, n in (("KNOW", 6), ("TOOL", 4), ("OTHER", 4))
                      for i in range(n)) + "\n", encoding="utf-8")
        (tdp / "val.jsonl").write_text("", encoding="utf-8")
        plan_p = tdp / "plan.json"
        rc = mv.main(["--plan-only", "--base-dir", str(tdp), "--draw-files", str(tdp / "absent.jsonl"),
                      "--out", str(tdp / "out"), "--plan-out", str(plan_p)])
        assert rc == 0
        plan = json.loads(plan_p.read_text(encoding="utf-8"))
        assert plan["mode"] == "plan-only"
        assert plan["stats"]["pools"]["know"] == 6 and plan["stats"]["pools"]["tool"] == 4
        assert plan["stats"]["budget"]["total"] == 0
        assert not (tdp / "out").exists()


def test_real_v3_base_pool_counts_and_empty_draw_plan():
    base_train = mv.read_jsonl(ROOT / "data/pcb_mix_4b_v3/train.jsonl")
    if not base_train:
        print("  (skip: v3 base missing)")
        return
    rows, stats = mv.build_mix(base_train, [], random.Random(0))
    assert rows == [] and stats["budget"]["total"] == 0
    assert stats["pools"]["base_draw"] == 0, "v3 底料不应含 [TASK:DRAW] 行"
    assert stats["pools"]["know"] == 1014, stats["pools"]
    assert stats["pools"]["tool"] == 600, stats["pools"]
    assert stats["pools"]["other"] == 561, stats["pools"]


def main():
    fns = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for name, fn in fns:
        try:
            fn()
            print("PASS", name)
        except Exception as e:  # noqa: BLE001
            failed += 1
            import traceback
            print("FAIL", name, "->", type(e).__name__, e)
            traceback.print_exc()
    print(f"{len(fns) - failed}/{len(fns)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

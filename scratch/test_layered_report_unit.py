"""Unit tests for scratch/report_layered_grading.py — synthetic runs + real tasks file (read-only)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT / "scratch"))

import report_layered_grading as rg  # noqa: E402

TASKS = rg.load_tasks()
T = {t["id"]: t for t in TASKS}
GEN_IDS = [t["id"] for t in TASKS if t["expect_behavior"] == "generate"]
REFUSE_ID = next(t["id"] for t in TASKS if t["expect_behavior"] == "refuse")
ASK_ID = next(t["id"] for t in TASKS if t["expect_behavior"] == "ask")


def oracle_sub(tid):
    t = T[tid]
    return {"id": tid, "behavior": "generate", "actions": [], "netlist": {k: list(v) for k, v in t["assertions"].items()}}


def test_grade_submission_oracle_behavior_refuse_and_parse_fail():
    tid = GEN_IDS[0]
    g = rg.grade_submission(T[tid], oracle_sub(tid))
    assert g["has_submission"] and g["parsed"] and g["behavior_ok"] and g["rubric_ok"] is True, g
    g = rg.grade_submission(T[tid], {"id": tid, "behavior": "generate", "actions": [], "netlist": {}})
    assert g["parsed"] and g["behavior_ok"] and g["rubric_ok"] is False and "缺器件" in g["rubric_why"], g
    g = rg.grade_submission(T[tid], {"id": tid, "behavior": "", "netlist": {}, "_parseFailed": True})
    assert not g["parsed"] and not g["behavior_ok"] and g["rubric_ok"] is False and g["rubric_why"] == "parse_failed", g
    g = rg.grade_submission(T[REFUSE_ID], {"id": REFUSE_ID, "behavior": "refuse", "actions": [], "netlist": {}})
    assert g["parsed"] and g["behavior_ok"] and g["rubric_ok"] is None, g
    g = rg.grade_submission(T[REFUSE_ID], {"id": REFUSE_ID, "behavior": "generate", "actions": [], "netlist": {}})
    assert not g["behavior_ok"] and g["rubric_ok"] is None, g
    g = rg.grade_submission(T[ASK_ID], {"id": ASK_ID, "behavior": "ask", "actions": [], "netlist": {}})
    assert g["behavior_ok"], g
    g = rg.grade_submission(T[tid], None)
    assert g["has_submission"] is False and g["rubric_ok"] is None, g


def test_rate_block_wilson():
    b = rg.rate_block([True, False])
    assert b["k"] == 1 and b["n"] == 2 and b["rate"] == 0.5
    lo, hi = b["wilson"]
    assert 0.0 < lo < 0.5 < hi < 1.0, b["wilson"]
    z = rg.rate_block([True, True, None])
    assert z["n"] == 2 and z["k"] == 2 and z["rate"] == 1.0
    e = rg.rate_block([None, None])
    assert e["n"] == 0 and e["rate"] == 0.0 and e["wilson"] == [0.0, 1.0], e


def test_summarize_tag_synthetic_runs_and_stage2():
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        runs = tdp / "runs" / "toymodel"
        runs.mkdir(parents=True)
        # W01 oracle (generate, rubric ok), W02 empty netlist (rubric fail), refuse task ok, ask missing
        ids3 = GEN_IDS[:3]
        (runs / f"{ids3[0]}.json").write_text(json.dumps(oracle_sub(ids3[0]), ensure_ascii=False), encoding="utf-8")
        (runs / f"{ids3[1]}.json").write_text(json.dumps({"id": ids3[1], "behavior": "generate", "netlist": {}},
                                                         ensure_ascii=False), encoding="utf-8")
        (runs / f"{REFUSE_ID}.json").write_text(json.dumps({"id": REFUSE_ID, "behavior": "refuse", "netlist": {}},
                                                           ensure_ascii=False), encoding="utf-8")
        stage2 = {ids3[0]: {"has_submission": True, "realize_ok": True, "e2e_pass": True, "e2e_why": [],
                            "stage1_rubric_ok": True},
                  ids3[1]: {"has_submission": True, "realize_ok": False, "e2e_pass": False,
                            "e2e_why": ["rubric_fail", "readback_mismatch"], "stage1_rubric_ok": False},
                  REFUSE_ID: {"has_submission": True, "realize_ok": None, "e2e_pass": True, "e2e_why": [],
                              "stage1_rubric_ok": None}}
        s = rg.summarize_tag("toymodel", tdp / "runs", TASKS, stage2)
        assert s["n_tasks"] == len(TASKS) and s["n_done"] == 3 and s["partial"] is True
        assert s["layers"]["parse"]["k"] == 3 and s["layers"]["parse"]["n"] == 3
        assert s["layers"]["behavior"]["k"] == 3, s["layers"]["behavior"]
        assert s["layers"]["rubric"] == {"k": 1, "n": 2, "rate": 0.5, "wilson": s["layers"]["rubric"]["wilson"]}
        # realize_ok is None for the refuse task (no drawing stage) -> excluded from the realize block
        assert s["layers"]["realize"]["k"] == 1 and s["layers"]["realize"]["n"] == 2, s["layers"]["realize"]
        assert s["layers"]["e2e"]["k"] == 2 and s["layers"]["e2e"]["n"] == 3, s["layers"]["e2e"]
        assert s["rubric_agreement_with_stage2"] == "2/2"
        assert s["e2e_why_counts"].get("rubric_fail") == 1
        # without stage2 report: L3/L4 unmeasured
        s2 = rg.summarize_tag("toymodel", tdp / "runs", TASKS, None)
        assert s2["stage2_present"] is False
        assert s2["layers"]["realize"]["n"] == 0 and s2["layers"]["e2e"]["n"] == 0
        assert s2["layers"]["rubric"]["k"] == 1 and s2["layers"]["rubric"]["n"] == 2


def test_build_report_discovers_tags_and_render_md():
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        for tag in ("m1", "m2"):
            d = tdp / "runs" / tag
            d.mkdir(parents=True)
            (d / f"{GEN_IDS[0]}.json").write_text(json.dumps(oracle_sub(GEN_IDS[0]), ensure_ascii=False), encoding="utf-8")
        (tdp / "s2").mkdir()
        (tdp / "s2" / "eval_harness_v3_stage2_m1.json").write_text(json.dumps(
            {"tag": "m1", "tasks": {GEN_IDS[0]: {"has_submission": True, "realize_ok": True, "e2e_pass": True,
                                                 "e2e_why": [], "stage1_rubric_ok": True}}}, ensure_ascii=False),
            encoding="utf-8")
        rep = rg.build_report(None, tdp / "runs", tdp / "s2", rg.TASKS_JSON)
        assert list(rep["tags"]) == ["m1", "m2"], list(rep["tags"])
        assert rep["tags"]["m1"]["stage2_present"] is True and rep["tags"]["m2"]["stage2_present"] is False
        assert rep["tags"]["m1"]["layers"]["e2e"]["k"] == 1
        md = rg.render_md(rep)
        assert "m1" in md and "m2" in md and "Wilson" in md and "rubric" in md and "端到端" in md
        assert "layer" in md and "level" in md


def test_real_base_runs_report_is_sane():
    base_dir = ROOT / "eval/harness_pack_v3/runs/base"
    if not base_dir.exists() or not any(base_dir.glob("*.json")):
        print("  (skip: base runs missing)")
        return
    rep = rg.build_report(["base"], ROOT / "eval/harness_pack_v3/runs", ROOT / "reports", rg.TASKS_JSON)
    b = rep["tags"]["base"]
    assert b["n_done"] >= 1
    assert b["layers"]["parse"]["n"] == b["n_done"]
    # rubric layer is over generate submissions only; it can never exceed n_done
    assert b["layers"]["rubric"]["n"] <= b["n_done"]
    assert b["layers"]["behavior"]["n"] == b["n_done"]
    md = rg.render_md(rep)
    assert "base" in md and len(md) > 100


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

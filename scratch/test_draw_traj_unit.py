"""Unit tests for scratch/build_draw_traj.py ([TASK:DRAW] recorder) — plain asserts, no EDA."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT / "scratch"))

import build_draw_traj as bd  # noqa: E402


TPL = {
    "id": "tiny_rc_led",
    "name": "RC 滤波点亮 LED",
    "summary": "5V 经 1k 电阻与 100nF 电容低通滤波后，经 1k 限流点亮红色 LED。",
    "level": "T1",
    "bom": [
        {"designator": "R1", "lcsc": "C5879572", "value": "1k", "role": "限流电阻", "footprint": "0603"},
        {"designator": "C1", "lcsc": "C377778", "value": "100nF", "role": "滤波电容", "footprint": "0805"},
        {"designator": "D1", "lcsc": "C2286", "value": "红色LED", "role": "指示灯", "footprint": "0805"},
    ],
    "nets": {"VIN": ["R1.1"], "RC": ["R1.2", "C1.1"], "LED": ["C1.2", "D1.1"], "GND": ["D1.2"]},
}

PLAN = {
    "places": [
        {"action": "place_symbol", "arguments": {"lcsc": "C5879572", "designator": "R1", "x": 300, "y": 500, "rotation": 0}},
        {"action": "place_symbol", "arguments": {"lcsc": "C377778", "designator": "C1", "x": 600, "y": 500, "rotation": 0}},
        {"action": "place_symbol", "arguments": {"lcsc": "C2286", "designator": "D1", "x": 900, "y": 500, "rotation": 0}},
    ],
    "steps": [
        {"action": "attach_port", "arguments": {"designator": "R1", "pin": "1", "net_name": "VIN", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "R1", "pin": "2", "net_name": "RC", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "C1", "pin": "1", "net_name": "RC", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "C1", "pin": "2", "net_name": "LED", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "D1", "pin": "1", "net_name": "LED", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}},
    ],
    "nets": TPL["nets"],
}

TPL_KB = {
    "id": "tiny_ldo_rc_led",
    "name": "LDO 稳压 + RC 滤波点亮 LED",
    "summary": "5V 经 AMS1117-3.3V 降到 3.3V，再经 RC 低通后点亮红色 LED。",
    "level": "T1",
    "bom": TPL["bom"] + [
        {"designator": "U1", "lcsc": "C5205141", "value": "AMS1117-3.3V", "role": "LDO 稳压器", "footprint": "SOT-223"},
    ],
    "nets": {"VIN": ["U1.3"], "V3V3": ["U1.2", "U1.4", "R1.1"], "RC": ["R1.2", "C1.1"],
             "LED": ["C1.2", "D1.1"], "GND": ["D1.2", "U1.1"]},
}

PLAN_KB = {
    "places": [
        {"action": "place_symbol", "arguments": {"lcsc": "C5205141", "designator": "U1", "x": 450, "y": 500, "rotation": 0}},
    ] + PLAN["places"],
    "steps": [
        {"action": "attach_port", "arguments": {"designator": "U1", "pin": "3", "net_name": "VIN", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "U1", "pin": "2", "net_name": "V3V3", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "U1", "pin": "4", "net_name": "V3V3", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "U1", "pin": "1", "net_name": "GND", "style": "gnd"}},
        {"action": "attach_port", "arguments": {"designator": "R1", "pin": "1", "net_name": "V3V3", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "R1", "pin": "2", "net_name": "RC", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "C1", "pin": "1", "net_name": "RC", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "C1", "pin": "2", "net_name": "LED", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "D1", "pin": "1", "net_name": "LED", "style": "power"}},
        {"action": "attach_port", "arguments": {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}},
    ],
    "nets": {"VIN": ["U1.3"], "V3V3": ["U1.2", "U1.4", "R1.1"], "RC": ["R1.2", "C1.1"],
             "LED": ["C1.2", "D1.1"], "GND": ["D1.2", "U1.1"]},
}


def has_kb_turn(messages):
    """True if any assistant action turn calls get_component_spec (system prompt mentions the tool name too)."""
    return any(m.get("role") == "assistant" and '"tool":"get_component_spec"' in str(m.get("content", ""))
               for m in messages)


def msgs_first_action(messages):
    """tool name of the first action in the first assistant turn after the user message."""
    for msg in messages[2:]:
        if msg["role"] == "assistant":
            obj = json.loads(msg["content"])
            return obj["actions"][0]["tool"]
    return None


def _tok_len(msgs):
    return sum(len(str(m.get("content", ""))) for m in msgs) // 4 + 10


class MockEDA:
    """Minimal executor stand-in: tracks placed comps and pin->net map."""

    def __init__(self, fail_place=(), fail_attach=(), attach_net_override=None, drc=None, drc_fail_on=None):
        self.placed = {}
        self.pins = {}
        self.fail_place = set(fail_place)
        self.fail_attach = set(fail_attach)
        self.attach_net_override = attach_net_override or {}
        self.drc = drc
        self.calls = []

    def __call__(self, action, args):
        self.calls.append((action, dict(args)))
        if action in ("get_component_spec", "search_component"):
            from actions import component_kb
            return component_kb.handle(action, args)
        if action == "place_symbol":
            des = args["designator"]
            if des in self.fail_place:
                return {"ok": False, "error": {"code": "NOT_FOUND", "message": f"未在器件库中找到：{args['lcsc']}"}}
            self.placed[des] = args
            return {"ok": True, "value": {"designator": des}}
        if action == "attach_port":
            key = f"{args['designator']}.{args['pin']}"
            if key in self.fail_attach:
                return {"ok": False, "error": {"code": "PIN_NOT_FOUND", "message": f"找不到引脚 {key}"}}
            self.pins[key] = self.attach_net_override.get(args["net_name"], args["net_name"])
            return {"ok": True, "value": {"pin": key, "net": self.pins[key]}}
        if action == "read_schematic_netlist":
            nets = {}
            for p, n in sorted(self.pins.items()):
                nets.setdefault(n, []).append(p)
            return {"ok": True, "value": {"netCount": len(nets), "pinTotal": 6, "connectedPinCount": len(self.pins), "nets": nets}}
        if action == "run_sch_drc":
            if self.drc is not None:
                return {"ok": True, "value": self.drc}
            return {"ok": True, "value": {"passed": True, "strict": True, "resultType": 0, "details": []}}
        return {"ok": False, "error": {"code": "UNKNOWN", "message": f"unknown action {action}"}}


def test_sys_draw_prefix_and_core_tools():
    assert bd.SYS_DRAW.startswith("[TASK:DRAW]")
    for kw in ["place_symbol", "attach_port", "connect_pins", "add_wire", "read_schematic_netlist",
               "run_sch_drc", "FINAL", "1170", "825"]:
        assert kw in bd.SYS_DRAW, kw
    assert "[TASK:AGENT]" not in bd.SYS_DRAW


def test_format_bom_lines_has_designator_lcsc_value_role():
    lines = bd.format_bom_lines(TPL["bom"])
    assert len(lines) == 3
    joined = "\n".join(lines)
    for kw in ["R1", "C5879572", "1k", "限流电阻", "C377778", "100nF", "D1", "C2286", "红色LED"]:
        assert kw in joined, kw
    # main ICs (U/Q/...) come first, then remaining parts sorted by designator
    assert lines[0].startswith("- C1"), lines
    lines_kb = bd.format_bom_lines(TPL_KB["bom"])
    assert lines_kb[0].startswith("- U1"), lines_kb


def test_build_user_prompt_all_styles_contain_requirement_and_bom():
    for style in range(len(bd.USER_DRAW_TPLS)):
        text = bd.build_draw_user_prompt(TPL, style)
        assert TPL["name"] in text and TPL["summary"] in text, style
        for b in TPL["bom"]:
            assert b["designator"] in text and b["lcsc"] in text, (style, b["designator"])
        assert "FINAL" in text


def test_choose_kb_lcsc_deterministic_and_prob_zero():
    assert bd.choose_kb_lcsc(TPL_KB["bom"], "seed", 0.0) is None
    a = bd.choose_kb_lcsc(TPL_KB["bom"], "seed", 1.0)
    b = bd.choose_kb_lcsc(TPL_KB["bom"], "seed", 1.0)
    assert a == b
    assert a == "C5205141", a  # first non-passive part with a KB card (U1 AMS1117)
    # probability gate: seed whose hash bucket >= prob gets nothing
    seeds = [f"s{i}" for i in range(40)]
    got = [bd.choose_kb_lcsc(TPL_KB["bom"], sd, 0.5) for sd in seeds]
    assert any(g is None for g in got) and any(g == "C5205141" for g in got), got


def test_record_happy_path():
    m = MockEDA()
    res = bd.record_draw_variant(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL, plan=PLAN,
                                 style=0, max_len=1280, kb_prob=0.0)
    assert res["passed"] is True, res["meta"]
    assert res["overlen"] is False
    rec = res["record"]
    assert rec["task_type"] == "DRAW"
    assert rec["loss_mask"] == "assistant_only"
    msgs = rec["messages"]
    assert msgs[0]["role"] == "system" and msgs[0]["content"] == bd.SYS_DRAW
    assert msgs[1]["role"] == "user" and TPL["name"] in msgs[1]["content"]
    # every assistant message is either a JSON action object or the FINAL line
    for msg in msgs[2:-1]:
        if msg["role"] == "assistant":
            obj = json.loads(msg["content"])
            assert isinstance(obj["actions"], list) and obj["actions"]
            for a in obj["actions"]:
                assert set(a) == {"tool", "args"}, a
    last = msgs[-1]
    assert last["role"] == "assistant" and last["content"].startswith("FINAL: ")
    fin = json.loads(last["content"][len("FINAL: "):])
    assert fin["netlist_ok"] is True and fin["behavior"] == "generate"
    # readback + drc turns present in tool observations, taken from real mock values
    tool_txt = "\n".join(m["content"] for m in msgs if m["role"] == "tool")
    assert "read_schematic_netlist" in tool_txt and "run_sch_drc" in tool_txt
    assert '"passed":true' in tool_txt.replace(" ", "")
    # meta
    meta = rec["meta"]
    assert meta["sub"] == "draw_full_v1" and meta["template"] == "tiny_rc_led"
    assert meta["passed"] is True and meta["tokens"] == res["tokens"] > 0
    assert meta["expected_pins_final"] == 6 and meta["readback_pins"] == 6
    assert meta["drc"]["ok_effective"] is True
    # every action really executed against the mock
    assert len(m.placed) == 3 and len(m.pins) == 6


def test_record_readback_mismatch_fails_gate():
    m = MockEDA(attach_net_override={"LED": "LED_X"})
    res = bd.record_draw_variant(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL, plan=PLAN,
                                 style=0, max_len=1280, kb_prob=0.0)
    assert res["passed"] is False
    meta = res["meta"]
    assert meta["readback_ok"] is False
    assert any("LED_X" in x or "LED" in x for x in meta["mismatch"]), meta["mismatch"]
    fin = json.loads(res["record"]["messages"][-1]["content"][len("FINAL: "):])
    assert fin["netlist_ok"] is False


def test_record_attach_failure_fails_gate():
    m = MockEDA(fail_attach={"D1.2"})
    res = bd.record_draw_variant(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL, plan=PLAN,
                                 style=0, max_len=1280, kb_prob=0.0)
    assert res["passed"] is False
    assert res["meta"]["failed_actions"], res["meta"]
    assert res["meta"]["readback_ok"] is False


def test_record_place_failure_fails_gate():
    m = MockEDA(fail_place={"C1"})
    res = bd.record_draw_variant(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL, plan=PLAN,
                                 style=0, max_len=1280, kb_prob=0.0)
    assert res["passed"] is False
    assert any("place_symbol" in json.dumps(f) for f in res["meta"]["failed_actions"])


def test_record_drc_real_error_blocks_pass():
    drc = {"passed": False, "strict": True, "resultType": 1,
           "details": [{"rule": "NETOBJECTONGRID", "primitives": [{"designator": "R1", "name": "1"}]}]}
    m = MockEDA(drc=drc)
    res = bd.record_draw_variant(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL, plan=PLAN,
                                 style=0, max_len=1280, kb_prob=0.0)
    assert res["passed"] is False
    assert res["meta"]["drc"]["ok_effective"] is False
    assert res["meta"]["readback_ok"] is True


def test_record_drc_floating_unclaimed_pin_allowed():
    # permitted n/c pin floating -> CHECKFLOATPIN on a pin not in expected map
    drc = {"passed": False, "strict": True, "resultType": 1,
           "details": [{"rule": "CHECKFLOATPIN", "primitives": [{"designator": "U9", "name": "5"}]}]}
    m = MockEDA(drc=drc)
    res = bd.record_draw_variant(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL, plan=PLAN,
                                 style=0, max_len=1280, kb_prob=0.0)
    assert res["passed"] is True, res["meta"]
    assert res["meta"]["drc"]["ok_effective"] is True and res["meta"]["drc"]["ok_strict"] is False


def test_record_overlen_flagged():
    m = MockEDA()
    res = bd.record_draw_variant(run_action=m, sid="s", tok_len=lambda msgs: 9999, tpl=TPL, plan=PLAN,
                                 style=0, max_len=1280, kb_prob=0.0)
    assert res["passed"] is True and res["overlen"] is True
    assert res["meta"]["tokens"] == 9999


def test_record_kb_turn_added_and_dropped_for_budget():
    from actions import component_kb
    assert component_kb.load_card("C5205141"), "KB card for AMS1117 expected in repo"
    m = MockEDA()
    res = bd.record_draw_variant(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL_KB, plan=PLAN_KB,
                                 style=0, max_len=1280, kb_prob=1.0)
    assert res["passed"] is True, res["meta"]
    assert res["meta"]["kb_queried"] == "C5205141"
    assert has_kb_turn(res["record"]["messages"]), "KB action turn expected"
    # KB turn is the first assistant/tool pair after the user message (appears BEFORE any place_symbol)
    assert msgs_first_action(res["record"]["messages"]) == "get_component_spec"
    # now force budget: tok_len says >max_len unless KB turn is absent
    def tok_no_kb(msgs):
        return 2000 if has_kb_turn(msgs) else 800
    res2 = bd.record_draw_variant(run_action=MockEDA(), sid="s", tok_len=tok_no_kb, tpl=TPL_KB, plan=PLAN_KB,
                                  style=0, max_len=1280, kb_prob=1.0)
    assert res2["meta"]["kb_dropped_for_budget"] is True, res2["meta"]
    assert res2["tokens"] == 800 and res2["overlen"] is False
    assert not has_kb_turn(res2["record"]["messages"])
    assert res2["meta"]["kb_queried"] is None
    assert msgs_first_action(res2["record"]["messages"]) == "place_symbol"


def test_build_variants_rename_and_style_rotation():
    vs = bd.build_variants(templates=[TPL], styles=[0, 1, 2], max_var=3)
    assert [v["style"] for v in vs] == [0, 1, 2]
    assert vs[0]["renamed"] == {} and vs[0]["vid"] == "tiny_rc_led#v0"
    assert vs[1]["renamed"].get("RC") == "RC_1" and "GND" not in vs[1]["renamed"]
    assert vs[2]["renamed"].get("LED") == "LED_2"
    # renamed nets are applied to template nets, not to the original
    assert "RC_1" in vs[1]["t2"]["nets"] and "RC" in TPL["nets"]
    # GND never renamed
    assert "GND" in vs[1]["t2"]["nets"]


def test_build_variants_avoid_name_collision_with_designators():
    t = json.loads(json.dumps(TPL))
    t["bom"].append({"designator": "RC", "lcsc": "C5879572", "value": "0R", "role": "跳线", "footprint": "0603"})
    vs = bd.build_variants(templates=[t], styles=[0], max_var=2)
    assert vs[1]["renamed"] == {}, "net name equal to a designator must skip the rename variant"
    assert vs[1]["vid"] == "tiny_rc_led#v1"


def test_real_templates_prompt_is_sane():
    lib = ROOT / "template" / "library"
    tids = bd.list_placeable_templates(lib)
    if not tids:
        print("  (skip: library missing)")
        return
    assert len(tids) >= 19, len(tids)
    for tid in tids:
        t = json.loads((lib / f"{tid}.json").read_text(encoding="utf-8"))
        for style in range(3):
            text = bd.build_draw_user_prompt(t, style)
            assert t["name"] in text and len(text) > 60, (tid, style)
            for b in t["bom"]:
                assert b["lcsc"] in text and b["designator"] in text, (tid, b)


# ---------------------------------------------------------------- segment mode


def _template_fixture(pl, tpl):
    """把 TPL/PLAN 配对拼成 binder.bind 能吃的模板形状（含 place/steps）。"""
    t = json.loads(json.dumps(tpl))
    t["place"] = [{"designator": a["arguments"]["designator"], "x": a["arguments"]["x"],
                   "y": a["arguments"]["y"]} for a in pl["places"]]
    t["steps"] = json.loads(json.dumps(pl["steps"]))
    return t


def test_touched_pins_and_des_handles_attach_and_connect():
    pins, des = bd.touched_pins_and_des(PLAN["steps"])
    assert pins == {"R1.1", "R1.2", "C1.1", "C1.2", "D1.1", "D1.2"}, pins
    assert des == {"R1", "C1", "D1"}, des
    steps = [
        {"action": "connect_pins", "arguments": {"a_designator": "A1", "a_pin": "1", "b_designator": "B2",
                                                  "b_pin": "3", "net": "X"}},
        {"action": "place_symbol", "arguments": {"designator": "C9", "lcsc": "C1", "x": 0, "y": 0}},
    ]
    pins2, des2 = bd.touched_pins_and_des(steps)
    assert pins2 == {"A1.1", "B2.3"}, pins2
    assert des2 == {"A1", "B2", "C9"}, des2


def test_compact_drc_value_small_kept_large_compressed():
    small = {"passed": True, "strict": True, "resultType": 0, "details": []}
    assert bd.compact_drc_value(small) == small
    big_details = [{"rule": "CHECKFLOATPIN", "primitives": [{"designator": "U1", "name": str(i)}]} for i in range(40)]
    big = {"passed": False, "strict": True, "resultType": 1, "details": big_details}
    out = bd.compact_drc_value(big, max_chars=300)
    assert out["detailsOmittedInTrace"] is True
    assert out["detailCount"] == 40
    assert out["ruleCounts"] == {"CHECKFLOATPIN": 40}
    assert "details" not in out and out["passed"] is False
    assert bd.compact_drc_value("weird")["raw"] == "weird"


def test_segment_bounds():
    assert bd.segment_bounds(9, 4) == [(0, 4), (4, 8), (8, 9)]
    assert bd.segment_bounds(4, 4) == [(0, 4)]
    assert bd.segment_bounds(0, 4) == []
    assert bd.segment_bounds(3, 0) == [(0, 1), (1, 2), (2, 3)]


def test_check_partial_gate_rules():
    exp = {"R1.1": "VIN", "R1.2": "RC", "C1.1": "RC", "C1.2": "LED", "D1.1": "LED", "D1.2": "GND"}
    start = {"R1.1": "VIN"}
    actual = {"R1.1": "VIN", "R1.2": "RC", "C1.1": "RC"}
    ok, mism = bd.check_partial_gate(actual, start, {"R1.2", "C1.1"}, exp, False)
    assert ok and mism == [], mism
    # wrong net on a touched pin
    ok, mism = bd.check_partial_gate({**actual, "C1.1": "RC_X"}, start, {"R1.2", "C1.1"}, exp, False)
    assert not ok and any("C1.1:want RC got RC_X" in x for x in mism), mism
    # wrong net on a connected pin even if not touched this segment
    ok, mism = bd.check_partial_gate({**actual, "R1.1": "VIN_X"}, start, {"R1.2"}, exp, False)
    assert not ok, mism
    # lost previous pin
    ok, mism = bd.check_partial_gate({"R1.2": "RC", "C1.1": "RC"}, start, {"R1.2", "C1.1"}, exp, False)
    assert not ok and any(x.startswith("lost:R1.1") for x in mism), mism
    # touched pin still unconnected
    ok, mism = bd.check_partial_gate({"R1.1": "VIN", "R1.2": "RC"}, start, {"R1.2", "C1.1"}, exp, False)
    assert not ok and any("C1.1:want RC got None" in x for x in mism), mism
    # non-final segment passes with partial netlist
    ok, _ = bd.check_partial_gate(actual, start, {"R1.2", "C1.1"}, exp, False)
    assert ok
    # final segment requires the whole expected netlist
    ok, mism = bd.check_partial_gate(actual, start, {"R1.2", "C1.1"}, exp, True)
    assert not ok and any("C1.2" in x for x in mism), mism
    ok, mism = bd.check_partial_gate(dict(exp), start, {"R1.2"}, exp, True)
    assert ok and not mism, mism


def test_build_segment_prompt_content():
    actions = list(PLAN["places"]) + list(PLAN["steps"])
    seg = actions[5:8]  # C1.1 RC, C1.2 LED, D1.1 LED — R1 not touched
    text_nf = bd.build_segment_prompt(TPL, seg, {"n_placed": 3, "n_connected": 1}, 1, 3, False, style=0)
    assert "2/3" in text_nf and TPL["name"] in text_nf, text_nf
    assert "已放 3 个器件" in text_nf and "已连通 1 个引脚" in text_nf, text_nf
    assert "3 个动作" in text_nf, text_nf
    assert "C1" in text_nf and "D1" in text_nf and "R1" not in text_nf, text_nf
    assert "RC" in text_nf and "LED" in text_nf and "VIN" not in text_nf, text_nf
    assert "run_sch_drc" not in text_nf and "FINAL" in text_nf, text_nf
    text_f = bd.build_segment_prompt(TPL, seg, {"n_placed": 3, "n_connected": 1}, 2, 3, True, style=1)
    assert "3/3" in text_f and "run_sch_drc" in text_f and "FINAL" in text_f, text_f


def test_record_draw_segment_chain_and_final_gate():
    m = MockEDA()
    actions = list(PLAN["places"]) + list(PLAN["steps"])
    bounds = bd.segment_bounds(len(actions), 4)
    assert bounds == [(0, 4), (4, 8), (8, 9)]
    start_map = {}
    out = []
    for si, (c0, c1) in enumerate(bounds):
        res = bd.record_draw_segment(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL, plan=PLAN,
                                     actions=actions, slice_bounds=(c0, c1), start_map=start_map,
                                     seg_idx=si, n_seg=len(bounds), is_final=(si == len(bounds) - 1),
                                     max_len=1280, style=0, kb_prob=0.0)
        out.append(res)
        assert res["passed"] is True, (si, res["meta"])
        start_map = res["actual_map"]
    # non-final segments: no DRC turn; partial state only
    m0 = out[0]["record"]["messages"]
    assert not any(msg["role"] == "tool" and "run_sch_drc" in msg["content"] for msg in m0)
    assert out[0]["meta"]["drc"] == {"skipped": True, "reason": "partial_segment_no_drc"}
    assert out[0]["meta"]["kind"] == "segment" and out[0]["meta"]["seg_idx"] == 0
    assert out[0]["meta"]["n_seg"] == 3 and out[0]["meta"]["is_final"] is False
    assert out[0]["meta"]["action_range"] == [0, 4] and out[0]["meta"]["sub"] == "draw_segment_v1"
    assert len(out[0]["actual_map"]) == 1 and len(out[1]["actual_map"]) == 5
    # final segment carries DRC turn and full 6-pin netlist
    m2 = out[2]["record"]["messages"]
    assert any(msg["role"] == "tool" and "run_sch_drc" in msg["content"] for msg in m2)
    assert out[2]["meta"]["drc"]["ok_effective"] is True
    assert out[2]["meta"]["is_final"] is True and len(out[2]["actual_map"]) == 6
    assert out[2]["record"]["id"] == "drawseg#tiny_rc_led#v0#s2"
    assert out[2]["record"]["task_type"] == "DRAW" and out[2]["record"]["loss_mask"] == "assistant_only"
    fin = json.loads(m2[-1]["content"][len("FINAL: "):])
    assert fin["netlist_ok"] is True and fin["behavior"] == "generate"
    # user prompt of seg 1 mentions 2/3 and start state
    assert "2/3" in out[1]["record"]["messages"][1]["content"]


def test_record_draw_segment_wrong_net_fails_mid_segment():
    m = MockEDA(attach_net_override={"RC": "RC_X"})
    actions = list(PLAN["places"]) + list(PLAN["steps"])
    for a in actions[:4]:
        m(a["action"], a["arguments"])
    res = bd.record_draw_segment(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL, plan=PLAN,
                                 actions=actions, slice_bounds=(4, 8), start_map={"R1.1": "VIN"},
                                 seg_idx=1, n_seg=3, is_final=False, max_len=1280, style=0, kb_prob=0.0)
    assert res["passed"] is False
    meta = res["meta"]
    assert meta["readback_ok"] is False
    assert any("want RC got RC_X" in x for x in meta["mismatch"]), meta["mismatch"]
    assert meta["drc"] == {"skipped": True, "reason": "partial_segment_no_drc"}
    fin = json.loads(res["record"]["messages"][-1]["content"][len("FINAL: "):])
    assert fin["netlist_ok"] is False


def test_record_draw_segment_final_missing_pin_fails():
    # 仿真真实 EDA 行为：attach 失败后 D1.2 悬空，DRC 报 CHECKFLOATPIN(D1.2)
    drc = {"passed": False, "strict": True, "resultType": 1,
           "details": [{"rule": "CHECKFLOATPIN", "primitives": [{"designator": "D1", "name": "2"}]}]}
    m = MockEDA(fail_attach={"D1.2"}, drc=drc)
    actions = list(PLAN["places"]) + list(PLAN["steps"])
    for a in actions[:8]:
        m(a["action"], a["arguments"])
    start_map = {"R1.1": "VIN", "R1.2": "RC", "C1.1": "RC", "C1.2": "LED", "D1.1": "LED"}
    res = bd.record_draw_segment(run_action=m, sid="s", tok_len=_tok_len, tpl=TPL, plan=PLAN,
                                 actions=actions, slice_bounds=(8, 9), start_map=start_map,
                                 seg_idx=2, n_seg=3, is_final=True, max_len=1280, style=0, kb_prob=0.0)
    assert res["passed"] is False
    assert res["meta"]["failed_actions"], res["meta"]
    assert any("D1.2:want GND got None" in x for x in res["meta"]["mismatch"]), res["meta"]["mismatch"]
    assert res["meta"]["drc"]["ok_effective"] is False  # D1.2 is a model pin left floating
    assert res["meta"]["drc"]["floating_errors"] == ["D1.2"], res["meta"]["drc"]
    fin = json.loads(res["record"]["messages"][-1]["content"][len("FINAL: "):])
    assert fin["netlist_ok"] is False


def test_record_draw_segment_overlen_flagged():
    m = MockEDA()
    actions = list(PLAN["places"]) + list(PLAN["steps"])
    res = bd.record_draw_segment(run_action=m, sid="s", tok_len=lambda msgs: 5000, tpl=TPL, plan=PLAN,
                                 actions=actions, slice_bounds=(0, 4), start_map={},
                                 seg_idx=0, n_seg=3, is_final=False, max_len=1280, style=0, kb_prob=0.0)
    assert res["passed"] is True and res["overlen"] is True and res["tokens"] == 5000


def test_plan_work_full_vs_segment_split():
    t_small = _template_fixture(PLAN, TPL)       # 3 places + 6 steps = 9 actions
    t_big = _template_fixture(PLAN_KB, TPL_KB)   # 4 places + 10 steps = 14 actions
    items = bd.plan_work([t_small, t_big], styles=[0, 1, 2], max_var=1, mode="both",
                         full_max_actions=10, seg_max_actions=6)
    kinds = [(it["tid"], it["kind"], it["n_actions"]) for it in items]
    assert kinds == [("tiny_rc_led", "full", 9), ("tiny_ldo_rc_led", "segment", 14)], kinds
    assert items[1]["bounds"] == [(0, 6), (6, 12), (12, 14)], items[1]["bounds"]
    items_full = bd.plan_work([t_small, t_big], styles=[0], max_var=1, mode="full",
                              full_max_actions=10, seg_max_actions=6)
    assert [it["tid"] for it in items_full] == ["tiny_rc_led"]
    items_seg = bd.plan_work([t_small, t_big], styles=[0], max_var=1, mode="segment",
                             full_max_actions=10, seg_max_actions=6)
    assert [it["tid"] for it in items_seg] == ["tiny_ldo_rc_led"]
    # max_var expands with style rotation; renamed nets flow through binder into plan nets
    items3 = bd.plan_work([t_small], styles=[0, 1, 2], max_var=3, mode="full",
                          full_max_actions=10, seg_max_actions=6)
    assert [it["vid"] for it in items3] == ["tiny_rc_led#v0", "tiny_rc_led#v1", "tiny_rc_led#v2"]
    assert [it["style"] for it in items3] == [0, 1, 2]
    assert "RC" in items3[0]["plan"]["nets"] and "RC_1" in items3[1]["plan"]["nets"]
    assert items3[0]["plan"]["nets"]["RC"] == ["R1.2", "C1.1"]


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

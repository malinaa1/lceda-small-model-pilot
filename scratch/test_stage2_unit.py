# -*- coding: utf-8 -*-
"""离线单元测试：scratch/eval_harness_v3_stage2.py（不需要 EDA、不上 GPU、不碰模型）。

运行：D:\\MOD\\text\\.venv\\Scripts\\python.exe scratch\\test_stage2_unit.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))
sys.path.insert(0, str(ROOT / "eval"))
sys.stdout.reconfigure(encoding="utf-8")

import eval_harness_v3_stage2 as s2  # noqa: E402

W01_MD = """# W01_ldo5v_to_3v3_led（题面 v3）

## 需求（用户原话）

5V 输入转 3.3V，输入输出各放一个 10uF 电容，加个电源指示灯。

## 可用器件清单（必须用这套位号、LCSC 编号、引脚号）

| 位号 | LCSC | 型号/值 | 引脚定义 | 封装 |
|---|---|---|---|---|
| C1 | C377778 | 10uF 16V X7R | 1、2（无极性） | 0603 |
| C2 | C377778 | 10uF 16V X7R | 1、2（无极性） | 0603 |
| D1 | C2286 | 红色LED | 1=阳极(A), 2=阴极(K) | 0603 |
| J1 | C2935737 | 5V 电源入口 2P | 1=+5V, 2=GND | 1x2-2.54 |
| R1 | C5879572 | 1k | 1、2（无极性） | 0603 |
| U1 | C5205141 | AMS1117-3.3V | 1=GND, 2=VOUT, 3=VIN, 4=VOUT(tab) | SOT-223 |

说明：上表「引脚定义」是引脚的功能名，不是网络名；连接关系要你自己推。
"""

W15_MD_PART = """| 位号 | LCSC | 型号/值 | 引脚定义 | 封装 |
|---|---|---|---|---|
| MCU | C2049766 | STM32F405 最小系统（简化符号） | 1=VDD, 2=VDD, 3=SWDIO, 4=SWCLK, 5=I2C_SCL, 6=I2C_SDA, 7=PA0, 8=VSS | LQFP |
| J2 | SWD3 | SWD 调试口 3P | 1=SWDIO, 2=SWCLK, 3=GND | 1x3-2.54 |
| BT1 | C6515397 | 18650 电池座 | 1、3=电池正极(+), 2、4=电池负极(-) | 18650 座 |
| J1 | C2997434 | Type-C 16P 母座 | A1=VBUS, B1=GND | Type-C 16P |
| S1 | C22355741 | SS-12D00-G3 | 1=公共端(COM), 2=掷1(NO), 3=掷2(NC) | SS-12D00 |
| U3 | C504553 | LM393 | 1=OUT1, 2=IN1-, 3=IN1+, 4=GND, 5=IN2+, 6=IN2-, 7=OUT2, 8=VCC | SOIC-8 |
| SNS | C364140 | I2C 传感器 | 1=GND, 4=SCL, 5=SDA | SOT-23-5 |
"""


def test_parse_pins_from_def():
    cases = {
        "1、2（无极性）": ["1", "2"],
        "1=阳极(A), 2=阴极(K)": ["1", "2"],
        "1、3=电池正极(+), 2、4=电池负极(-)": ["1", "2", "3", "4"],
        "A1=VBUS, B1=GND": ["A1", "B1"],
        "1=公共端(COM), 2=掷1(NO), 3=掷2(NC)": ["1", "2", "3"],
        "1=GND, 4=SCL, 5=SDA": ["1", "4", "5"],
        "1=GND, 2=VOUT, 3=VIN, 4=VOUT(tab)": ["1", "2", "3", "4"],
        "1=固定端A, 2=滑动端(W), 3=固定端B": ["1", "2", "3"],
    }
    for raw, want in cases.items():
        got = s2.parse_pins_from_def(raw)
        assert got == want, f"parse_pins_from_def({raw!r}) = {got}, want {want}"
    # 空串不得静默通过
    try:
        s2.parse_pins_from_def("")
        raise AssertionError("empty pin_def should raise ValueError")
    except ValueError:
        pass


def test_parse_bom_md():
    bom = s2.parse_bom_md(W01_MD)
    assert len(bom) == 6, len(bom)
    by = {b["ref"]: b for b in bom}
    assert by["C1"]["lcsc"] == "C377778"
    assert by["C1"]["value"] == "10uF 16V X7R"
    assert by["U1"]["footprint"] == "SOT-223"
    assert by["U1"]["pins"] == ["1", "2", "3", "4"], by["U1"]["pins"]

    # 字母位号 MCU、非 C 编号 SWD3、字母数字脚 A1 都要能解析
    bom2 = s2.parse_bom_md(W15_MD_PART)
    by2 = {b["ref"]: b for b in bom2}
    assert "MCU" in by2 and by2["MCU"]["pins"] == ["1", "2", "3", "4", "5", "6", "7", "8"]
    assert by2["J2"]["lcsc"] == "SWD3"
    assert by2["J1"]["pins"] == ["A1", "B1"]
    assert by2["BT1"]["pins"] == ["1", "2", "3", "4"]
    assert by2["SNS"]["pins"] == ["1", "4", "5"]

    # 没有 BOM 表 -> 明确报错，不静默返回空
    try:
        s2.parse_bom_md("# 边界题\n\n题目问能不能做，不给器件清单。\n")
        raise AssertionError("missing BOM table should raise ValueError")
    except ValueError:
        pass


def test_bom_index_and_validate_binding():
    bom = s2.parse_bom_md(W01_MD)
    by_ref = s2.bom_index(bom)
    assert by_ref["U1"]["pins"] == {"1", "2", "3", "4"}
    assert by_ref["C1"]["lcsc"] == "C377778"

    ok, errs = s2.validate_binding({"GND": {"C1.2", "U1.1"}, "VIN": {"U1.3", "J1.1"}}, by_ref)
    assert ok and errs == [], errs

    ok, errs = s2.validate_binding({"X": {"R9.1"}}, by_ref)
    assert not ok and any("unknown_ref" in e for e in errs), errs

    ok, errs = s2.validate_binding({"X": {"U1.9"}}, by_ref)
    assert not ok and any("unknown_pin" in e for e in errs), errs

    ok, errs = s2.validate_binding({"A": {"R1.1"}, "B": {"R1.1"}}, by_ref)
    assert not ok and any("two_nets" in e for e in errs), errs

    # 空网络忽略（不算绑定错误）
    ok, errs = s2.validate_binding({"GND": {"U1.1"}, "EMPTY": set()}, by_ref)
    assert ok, errs

    # 字母位号 MCU / 字母数字脚 J1.A1
    bom2 = s2.parse_bom_md(W15_MD_PART)
    by2 = s2.bom_index(bom2)
    ok, errs = s2.validate_binding({"VDD": {"MCU.1", "MCU.2"}, "VBUS": {"J1.A1"}}, by2)
    assert ok, errs


def test_port_style_and_net_names():
    assert s2.port_style("GND") == "gnd"
    assert s2.port_style("AGND") == "gnd"
    assert s2.port_style("VSS") == "gnd"
    assert s2.port_style("VCC") == "power"
    assert s2.port_style("VOUT_3V3") == "power"

    names = s2.plan_port_names(["A B", "A_B", "GND"])
    assert names["A B"] == "A_B" and names["A_B"] == "A_B_2", names
    assert names["GND"] == "GND"
    # 所有端口名互不相同
    assert len(set(names.values())) == 3


def test_plan_places():
    meta = json.loads((ROOT / "eval/harness_pack_v3/holdout_tasks_v3.json").read_text(encoding="utf-8"))["tasks"]
    maxn = 0
    for t in meta:
        md = (ROOT / "eval/harness_pack_v3/tasks_v3" / f"{t['id']}.md").read_text(encoding="utf-8")
        try:
            bom = s2.parse_bom_md(md)
        except ValueError:
            continue  # 边界题没有 BOM 表
        maxn = max(maxn, len(bom))
        places = s2.plan_places(bom)
        assert len(places) == len(bom)
        seen = set()
        for p in places:
            assert 0 <= p["x"] <= 1170 and 0 <= p["y"] <= 825, p
            assert (p["x"], p["y"]) not in seen, p
            seen.add((p["x"], p["y"]))
        assert [p["designator"] for p in places] == [b["ref"] for b in bom]
    assert maxn == 18, maxn


def test_plan_port_actions():
    by_ref = {"R1": {"pins": {"1", "2"}}, "U1": {"pins": {"1", "2"}}}
    nets = {"GND": {"R1.2", "U1.1"}, "OUT": {"R1.1", "U1.2"}}
    acts = s2.plan_port_actions(nets, by_ref)
    assert len(acts) == 4, acts
    got = {(a["designator"], a["pin"]): (a["net_name"], a["style"]) for a in acts}
    assert got[("R1", "2")][1] == "gnd" and got[("U1", "1")][1] == "gnd"
    assert got[("R1", "1")][1] == "power" and got[("U1", "2")][1] == "power"
    # 同一网络的两个脚共用同一个端口名
    assert got[("R1", "2")][0] == got[("U1", "1")][0]
    # 不同网络端口名不同
    assert got[("R1", "2")][0] != got[("R1", "1")][0]
    # 空网络不产生动作
    assert s2.plan_port_actions({"EMPTY": set()}, by_ref) == []
    # 动作按 (网络, 脚) 排序，确定性
    assert acts == s2.plan_port_actions({"OUT": {"U1.2", "R1.1"}, "GND": {"U1.1", "R1.2"}}, by_ref)


def test_partition_check():
    model = {"GND": {"U1.1", "C1.2"}, "VIN": {"U1.3"}}
    # 同名同划分 -> ok
    ok, errs = s2.partition_check(model, {"GND": {"C1.2", "U1.1"}, "VIN": {"U1.3"}})
    assert ok, errs
    # 网络改名但划分一致 -> ok
    ok, errs = s2.partition_check(model, {"N$1": {"U1.1", "C1.2"}, "N$2": {"U1.3"}})
    assert ok, errs
    # 一条网络被拆散 -> fail
    ok, errs = s2.partition_check(model, {"A": {"U1.1"}, "B": {"C1.2"}, "C": {"U1.3"}})
    assert not ok and any("split" in e for e in errs), errs
    # 两条网络被短接 -> fail
    ok, errs = s2.partition_check(model, {"A": {"U1.1", "C1.2", "U1.3"}})
    assert not ok and any("merged" in e for e in errs), errs
    # 缺脚 -> fail
    ok, errs = s2.partition_check(model, {"GND": {"U1.1", "C1.2"}})
    assert not ok and any("missing" in e for e in errs), errs
    # 多出未声明的连接 -> fail
    ok, errs = s2.partition_check(model, {"GND": {"U1.1", "C1.2"}, "VIN": {"U1.3", "U1.4"}})
    assert not ok and any("extra" in e for e in errs), errs


def test_compact_netlist_parse():
    val = {"netCount": 2, "pinTotal": 5, "connectedPinCount": 3,
           "nets": {"GND": ["C1.2", "u1.1"], "N$1": ["R1.1"]}}
    nets = s2.actual_nets_from_compact(val)
    assert nets == {"GND": {"C1.2", "U1.1"}, "N$1": {"R1.1"}}, nets
    assert s2.actual_nets_from_compact({}) == {}


def test_drc_summary():
    model_pins = {"U1.1", "U1.2"}
    # 干净
    r = s2.drc_summary({"passed": True, "details": []}, model_pins)
    assert r["ok_effective"] and r["ok_strict"], r
    # SHOWDANDLING / ONENETNAME 属于已知工具链告警，忽略
    r = s2.drc_summary({"details": [
        {"rule": "SHOWDANDLING", "primitives": []},
        {"rule": "ONENETNAME", "net": "GND、GND", "primitives": []},
    ]}, model_pins)
    assert r["ok_effective"] and r["ok_strict"] and r["ignored_rules"] == {"SHOWDANDLING": 1, "ONENETNAME": 1}, r
    # CHECKFLOATPIN 挂的脚不在模型网表里（题目允许悬空的 n/c 脚）-> 有效通过、严格不通过
    r = s2.drc_summary({"details": [
        {"rule": "CHECKFLOATPIN", "primitives": [
            {"designator": "U3", "name": "5"}, {"designator": "U3", "name": "6"}]},
    ]}, model_pins)
    assert r["ok_effective"] and not r["ok_strict"], r
    assert r["floating_allowed"] == ["U3.5", "U3.6"], r
    # CHECKFLOATPIN 挂的脚是模型声明要连的脚 -> 有效也不通过
    r = s2.drc_summary({"details": [
        {"rule": "CHECKFLOATPIN", "primitives": [{"designator": "U1", "name": "2"}]},
    ]}, model_pins)
    assert not r["ok_effective"] and r["floating_errors"] == ["U1.2"], r
    # 其它规则（短路等）直接判错
    r = s2.drc_summary({"details": [{"rule": "NETOBJECTONGRID"}]}, model_pins)
    assert not r["ok_effective"] and r["other_rule_counts"] == {"NETOBJECTONGRID": 1}, r
    # details 不是 list（返回结构异常）-> 保守判错
    r = s2.drc_summary({"passed": True, "details": {"weird": 1}}, model_pins)
    assert not r["ok_effective"], r
    # CHECKFLOATPIN 缺 designator/name -> 保守判错
    r = s2.drc_summary({"details": [{"rule": "CHECKFLOATPIN", "primitives": [{"name": "$1N2439"}]}]}, model_pins)
    assert not r["ok_effective"], r


def test_drc_summary_attr_matchcode_ignored():
    # C15127(AO3401A) 系统库记录缺供应商属性（otherProperty 只有 Supplier Footprint 等），
    # 单放器件不接任何线即报 ATTRMATCHCODE (warn) —— 是器件属性元数据告警，与电气连接无关。
    r = s2.drc_summary({"details": [{"rule": "ATTRMATCHCODE", "primitives": [{"name": "Q1($1I4083)"}]}]}, {"Q1.1"})
    assert r["ok_effective"] and r["ok_strict"], r
    assert r["ignored_rules"] == {"ATTRMATCHCODE": 1} and not r["other_rule_counts"], r


def test_wilson():
    lo, hi = s2.wilson(8, 10)
    assert abs(lo - 0.490) < 0.01 and abs(hi - 0.943) < 0.01, (lo, hi)
    lo0, hi0 = s2.wilson(0, 10)
    assert lo0 == 0.0 and 0.2 < hi0 < 0.32, (lo0, hi0)
    assert s2.wilson(0, 0) == (0.0, 1.0)
    lo, hi = s2.wilson(10, 10)
    assert hi == 1.0 and 0.6 < lo < 0.76, (lo, hi)


def test_summarize():
    meta = {
        "A1": {"id": "A1", "layer": 2, "level": "T1"},
        "A2": {"id": "A2", "layer": 2, "level": "T2"},
        "B1": {"id": "B1", "layer": 4, "level": "T3"},
        "E1": {"id": "E1", "layer": 0, "level": "EDGE"},
        "E2": {"id": "E2", "layer": 0, "level": "EDGE"},
    }
    records = {
        "A1": {"id": "A1", "has_submission": True, "e2e_pass": True, "stage1_rubric_ok": True, "realize_ok": True},
        "A2": {"id": "A2", "has_submission": True, "e2e_pass": False, "stage1_rubric_ok": False, "realize_ok": True},
        "B1": {"id": "B1", "has_submission": True, "e2e_pass": False, "stage1_rubric_ok": False, "realize_ok": None},
        "E1": {"id": "E1", "has_submission": True, "e2e_pass": True, "stage1_rubric_ok": None, "realize_ok": None},
        "E2": {"id": "E2", "has_submission": False, "e2e_pass": False},
    }
    s = s2.summarize(records, meta)
    assert s["n_tasks"] == 5 and s["n_with_submission"] == 4
    assert s["missing_ids"] == ["E2"]
    assert s["overall"]["n"] == 4 and s["overall"]["e2e_pass"] == 2
    assert abs(s["overall"]["e2e_rate"] - 0.5) < 1e-9
    lo, hi = s["overall"]["e2e_wilson"]
    assert 0 <= lo < 0.5 < hi <= 1
    assert s["by_layer"]["2"]["n"] == 2 and s["by_layer"]["2"]["e2e_pass"] == 1
    assert s["by_layer"]["4"]["n"] == 1 and s["by_layer"]["4"]["e2e_pass"] == 0
    assert s["by_layer"]["edge"]["n"] == 1 and s["by_layer"]["edge"]["e2e_pass"] == 1
    assert s["by_level"]["T1"]["e2e_pass"] == 1 and s["by_level"]["EDGE"]["n"] == 1


# ---------------- realize_task 编排（注入 mock，不碰真 EDA） ----------------

class MockEDA:
    """最小可用的假 executor + 假板子。"""

    def __init__(self):
        self.comps = {}
        self.pin_net = {}
        self.fail_place = {}       # ref -> code
        self.fail_attach = set()   # "DES.PIN"
        self.attach_aliases = {}   # 模拟端口名被 EDA 归一化/短接
        self.drc = None            # None -> 自动按悬空生成；否则直接返回该 value
        self.calls = []
        self.cleared = 0

    def clear(self):
        self.cleared += 1
        self.comps.clear()
        self.pin_net.clear()
        return True

    def run(self, action, args):
        self.calls.append((action, dict(args)))
        if action == "place_symbol":
            des = args["designator"]
            if des in self.fail_place:
                return {"ok": False, "value": None,
                        "error": {"code": self.fail_place[des], "message": "mock place fail"}}
            self.comps[des] = dict(args)
            return {"ok": True, "value": {"designator": des}, "error": None}
        if action == "attach_port":
            key = f"{args['designator']}.{args['pin']}".upper()
            if key in self.fail_attach:
                return {"ok": False, "value": None,
                        "error": {"code": "NET_SHORT", "message": "mock attach fail"}}
            net = self.attach_aliases.get(args["net_name"], args["net_name"])
            self.pin_net[key] = net
            return {"ok": True, "value": {"designator": args["designator"]}, "error": None}
        if action == "read_schematic_netlist":
            nets = {}
            for k, n in self.pin_net.items():
                nets.setdefault(n, []).append(k)
            return {"ok": True, "value": {"netCount": len(nets), "pinTotal": 0,
                                          "connectedPinCount": len(self.pin_net),
                                          "nets": {k: sorted(v) for k, v in nets.items()}}, "error": None}
        if action == "run_sch_drc":
            if self.drc is not None:
                return {"ok": True, "value": self.drc, "error": None}
            return {"ok": True, "value": {"passed": True, "details": []}, "error": None}
        return {"ok": False, "value": None, "error": {"code": "UNKNOWN_ACTION", "message": action}}


TASK_GEN = {
    "id": "T_GEN", "layer": 2, "level": "T1", "expect_behavior": "generate",
    "assertions": {"GND": ["C1.2", "U1.1"], "VIN": ["U1.3", "J1.1"], "VOUT": ["U1.2", "R1.1"]},
}
SUB_GOOD = {
    "id": "T_GEN", "behavior": "generate", "actions": [],
    "netlist": {"GND": ["C1.2", "U1.1"], "VIN": ["U1.3", "J1.1"], "VOUT": ["U1.2", "R1.1"], "LEDK": ["R1.2"]},
}


def test_realize_task_happy_path():
    m = MockEDA()
    rec = s2.realize_task(TASK_GEN, SUB_GOOD, W01_MD, m.run, m.clear)
    assert rec["stage1_rubric_ok"], rec
    assert rec["binding_ok"] and rec["exec_ok"], rec
    assert rec["readback_ok"], rec
    assert rec["drc"]["ok_effective"], rec
    assert rec["e2e_pass"] is True, rec
    assert m.cleared == 1
    # 6 个器件都放了，7 个网表脚都 attach 了
    assert len(m.comps) == 6
    assert len(m.pin_net) == 7
    # 没有用 connect_pins 之类别的写动作
    acts = {a for a, _ in m.calls}
    assert acts <= {"place_symbol", "attach_port", "read_schematic_netlist", "run_sch_drc"}, acts


def test_realize_task_rubric_fail_still_draws():
    # 连接关系错（J1.1 没接到 VIN，VIN 错接 C1.1）-> 判卷不过；但图还是能画出来、回读与模型网表一致
    sub = json.loads(json.dumps(SUB_GOOD))
    sub["netlist"]["VIN"] = ["U1.3", "C1.1"]
    m = MockEDA()
    rec = s2.realize_task(TASK_GEN, sub, W01_MD, m.run, m.clear)
    assert rec["stage1_rubric_ok"] is False, rec
    assert rec["binding_ok"] and rec["exec_ok"] and rec["readback_ok"], rec
    assert rec["realize_ok"] is True, rec
    assert rec["e2e_pass"] is False, rec
    assert any("rubric" in w for w in rec["e2e_why"]), rec["e2e_why"]


def test_realize_task_binding_invalid_skips_draw():
    sub = json.loads(json.dumps(SUB_GOOD))
    sub["netlist"]["BAD"] = ["R7.1"]  # R7 不在 BOM 里
    m = MockEDA()
    rec = s2.realize_task(TASK_GEN, sub, W01_MD, m.run, m.clear)
    assert rec["binding_ok"] is False, rec
    assert rec["e2e_pass"] is False
    assert m.comps == {} and m.cleared == 0, "绑定不合法时不应动 EDA"


def test_realize_task_attach_failure_fails_readback():
    m = MockEDA()
    m.fail_attach.add("U1.3")  # 这个脚所有 offset 都失败
    rec = s2.realize_task(TASK_GEN, SUB_GOOD, W01_MD, m.run, m.clear)
    assert rec["exec_ok"] is False, rec
    assert rec["readback_ok"] is False, rec
    assert rec["e2e_pass"] is False
    assert any("U1.3" in str(f) for f in rec["failed_actions"]), rec["failed_actions"]
    # 失败脚重试了 4 个 offset
    attach_u13 = [c for c in m.calls if c[0] == "attach_port" and c[1]["designator"] == "U1" and c[1]["pin"] == "3"]
    assert len(attach_u13) == 4, len(attach_u13)


def test_realize_task_place_failure_aborts():
    m = MockEDA()
    m.fail_place["J1"] = "COMPONENT_NOT_FOUND"
    rec = s2.realize_task(TASK_GEN, SUB_GOOD, W01_MD, m.run, m.clear)
    assert rec["exec_ok"] is False and rec["e2e_pass"] is False, rec
    assert rec["failed_actions"] and rec["failed_actions"][0]["action"] == "place_symbol", rec["failed_actions"]
    assert not any(a == "attach_port" for a, _ in m.calls), "放器件失败后不应继续 attach"


def test_realize_task_short_detected():
    # 模拟端口名被 EDA 归一化，把 VIN 和 VOUT 并成同一个网络 -> 回读 partition 不一致
    m = MockEDA()
    vin_name = None
    rec0 = s2.realize_task(TASK_GEN, SUB_GOOD, W01_MD, m.run, m.clear)
    # 找出 VIN 对应端口名（= 模型网络名或净化后的名字）
    for a, args in m.calls:
        pass
    m2 = MockEDA()
    m2.attach_aliases = {}
    # 直接构造短接：把 VIN 网络端口别名成与 GND 同一个名字
    names = s2.plan_port_names(["GND", "VIN", "VOUT", "LEDK"])
    m2.attach_aliases = {names["VIN"]: names["GND"]}
    rec = s2.realize_task(TASK_GEN, SUB_GOOD, W01_MD, m2.run, m2.clear)
    assert rec["readback_ok"] is False, rec
    assert any("merged" in e for e in rec["readback_errors"]), rec["readback_errors"]
    assert rec["e2e_pass"] is False


def test_realize_task_drc_error_blocks_e2e():
    m = MockEDA()
    m.drc = {"passed": False, "details": [{"rule": "NETOBJECTONGRID"}]}
    rec = s2.realize_task(TASK_GEN, SUB_GOOD, W01_MD, m.run, m.clear)
    assert rec["drc"]["ok_effective"] is False and rec["e2e_pass"] is False, rec


def test_realize_task_drc_floating_allowed():
    # 模型故意不连 C2/D1 等脚 -> CHECKFLOATPIN 挂在这些脚上，仍算有效通过
    m = MockEDA()
    m.drc = {"passed": False, "details": [
        {"rule": "CHECKFLOATPIN", "primitives": [{"designator": "D1", "name": "1"}, {"designator": "C2", "name": "2"}]},
        {"rule": "SHOWDANDLING", "primitives": []},
    ]}
    rec = s2.realize_task(TASK_GEN, SUB_GOOD, W01_MD, m.run, m.clear)
    assert rec["drc"]["ok_effective"] is True and rec["drc"]["ok_strict"] is False, rec["drc"]
    assert rec["e2e_pass"] is True, rec


def test_realize_task_behavior_mismatch():
    # generate 题模型却 refuse -> 不画图、直接判失败
    sub = {"id": "T_GEN", "behavior": "refuse", "actions": [], "netlist": {}}
    m = MockEDA()
    rec = s2.realize_task(TASK_GEN, sub, W01_MD, m.run, m.clear)
    assert rec["behavior_match"] is False and rec["e2e_pass"] is False
    assert m.comps == {} and m.cleared == 0

    # refuse 题行为匹配 -> 通过；不匹配 -> 失败
    task_ref = {"id": "T_REF", "layer": 0, "level": "EDGE", "expect_behavior": "refuse", "assertions": {}}
    rec = s2.realize_task(task_ref, {"id": "T_REF", "behavior": "refuse", "netlist": {}}, None, m.run, m.clear)
    assert rec["behavior_match"] is True and rec["e2e_pass"] is True
    rec = s2.realize_task(task_ref, {"id": "T_REF", "behavior": "generate", "netlist": {}}, None, m.run, m.clear)
    assert rec["behavior_match"] is False and rec["e2e_pass"] is False
    # ask 题
    task_ask = {"id": "T_ASK", "layer": 0, "level": "EDGE", "expect_behavior": "ask", "assertions": {}}
    rec = s2.realize_task(task_ask, {"id": "T_ASK", "behavior": "ask"}, None, m.run, m.clear)
    assert rec["e2e_pass"] is True


def test_realize_task_no_submission_and_empty_netlist():
    m = MockEDA()
    rec = s2.realize_task(TASK_GEN, None, W01_MD, m.run, m.clear)
    assert rec["has_submission"] is False and rec["e2e_pass"] is False
    assert m.comps == {}

    sub = {"id": "T_GEN", "behavior": "generate", "actions": [], "netlist": {}}
    rec = s2.realize_task(TASK_GEN, sub, W01_MD, m.run, m.clear)
    assert rec["e2e_pass"] is False and m.comps == {}
    assert any("empty_netlist" in w for w in rec["e2e_why"]) or rec["stage1_rubric_ok"] is False, rec


def test_realize_task_parse_failed_submission():
    sub = {"id": "T_GEN", "behavior": "", "actions": [], "netlist": {}, "_parseFailed": True}
    m = MockEDA()
    rec = s2.realize_task(TASK_GEN, sub, W01_MD, m.run, m.clear)
    assert rec["e2e_pass"] is False and m.comps == {}


def test_all_real_tasks_plan_is_sane():
    """把 40 道真题的 BOM 全都解析一遍：合成网表必须能过绑定校验、能生成合法动作计划。"""
    meta = json.loads((ROOT / "eval/harness_pack_v3/holdout_tasks_v3.json").read_text(encoding="utf-8"))["tasks"]
    n_gen = 0
    for t in meta:
        md = (ROOT / "eval/harness_pack_v3/tasks_v3" / f"{t['id']}.md").read_text(encoding="utf-8")
        if t.get("expect_behavior") != "generate":
            continue
        n_gen += 1
        bom = s2.parse_bom_md(md)
        by_ref = s2.bom_index(bom)
        nets = {}
        for i, b in enumerate(bom):
            for p in b["pins"]:
                nets.setdefault(f"N{i}", set()).add(f"{b['ref']}.{p}")
        ok, errs = s2.validate_binding(nets, by_ref)
        assert ok, (t["id"], errs)
        acts = s2.plan_port_actions(nets, by_ref)
        assert len(acts) == sum(len(v) for v in nets.values())
        for a in acts:
            assert a["designator"] in by_ref and a["pin"] in by_ref[a["designator"]]["pins"], (t["id"], a)
            assert a["style"] in ("power", "gnd")
        assert len(s2.plan_places(bom)) == len(bom)
    assert n_gen == 36, n_gen


def test_report_roundtrip_helpers():
    # 报告文件读写：从磁盘已有报告恢复 tasks，不丢字段
    rec = {"id": "X", "e2e_pass": True}
    txt = s2.dumps_report({"tag": "t", "tasks": {"X": rec}})
    back = json.loads(txt)
    assert back["tasks"]["X"]["e2e_pass"] is True


def main():
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    n_fail = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except Exception as e:
            n_fail += 1
            import traceback
            traceback.print_exc()
            print(f"FAIL {name}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - n_fail}/{len(tests)} passed")
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()

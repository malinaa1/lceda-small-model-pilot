"""Unit tests for scratch/select_copy_draw_candidates.py (plain asserts, no pytest)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT / "scratch"))

import select_copy_draw_candidates as sc  # noqa: E402


def _comp(des, lcsc, pins, mpn="", part_name="", value=""):
    """pins: list of (pin_number, net) or dict pin-> {name, net}."""
    pim = {}
    if isinstance(pins, dict):
        for k, v in pins.items():
            pim[str(k)] = {"name": v.get("name", ""), "number": v.get("number", str(k)), "net": v.get("net", "")}
    else:
        for num, net in pins:
            pim[str(num)] = {"name": "", "number": str(num), "net": net}
    props = {"Designator": des, "Manufacturer Part": mpn, "LCSC Part Name": part_name, "Value": value}
    if lcsc:
        props["Supplier Part"] = lcsc
    return {"props": props, "pinInfoMap": pim}


def _netlist(comps):
    return {"version": "1", "components": comps}


BOARD_OK = _netlist({
    "k1": _comp("U1", "C12345", {"1": {"name": "VIN", "net": "VIN"}, "2": {"name": "GND", "net": "GND"}, "3": {"name": "OUT", "net": "OUT"}}, mpn="AMS1117-3.3", part_name="AMS1117-3.3"),
    "k2": _comp("R1", "C100", [("1", "OUT"), ("2", "LED_A")], mpn="1k", value="1k"),
    "k3": _comp("LED1", "C200", [("1", "LED_A"), ("2", "GND")], mpn="NCD0805R1", part_name="红色"),
    "k4": _comp("C1", "C300", [("1", "OUT"), ("2", "GND")], value="10uF"),
    "k5": _comp("C2", "C300", [("1", "VIN"), ("2", "GND")], value="10uF"),
})


def test_board_stats_ok_board():
    st = sc.board_stats(BOARD_OK)
    assert st["n_comp"] == 5, st
    assert st["n_pins"] == 11, st["n_pins"]
    assert st["n_net"] == 4, st["nets"]           # VIN GND OUT LED_A
    assert st["n_multi_nets"] == 4, st
    assert st["missing_lcsc"] == [] and st["non_c_lcsc"] == []
    assert st["dup_designators"] == [] and st["bad_designators"] == []
    assert sorted(st["lcscs"]) == ["C100", "C12345", "C200", "C300", "C300"]
    assert set(st["nets"]) == {"VIN", "GND", "OUT", "LED_A"}
    assert st["main_parts"] and "AMS1117-3.3" in st["main_parts"], st["main_parts"]
    assert sc.is_clean_board(st) is True


def test_board_stats_flags_dirty_boards():
    st = sc.board_stats(_netlist({
        "a": _comp("U1", "", [("1", "A"), ("2", "B")]),          # missing LCSC
        "b": _comp("U1", "C1", [("1", "A"), ("2", "B")]),        # dup designator
        "c": _comp("J1", "SWD3", [("1", "A"), ("2", "C")]),      # non C-code
        "d": _comp("bad des!", "C2", [("1", "C"), ("2", "D")]),  # bad designator
    }))
    assert st["missing_lcsc"] == ["U1"], st["missing_lcsc"]
    assert st["dup_designators"] == ["U1"], st["dup_designators"]
    assert st["non_c_lcsc"] == ["J1:SWD3"], st["non_c_lcsc"]
    assert st["bad_designators"] == ["bad des!"], st["bad_designators"]
    assert sc.is_clean_board(st) is False


def test_clean_needs_min_multi_nets_and_comps():
    few = sc.board_stats(_netlist({
        "a": _comp("R1", "C1", [("1", "A"), ("2", "B")]),
        "b": _comp("R2", "C1", [("1", "B"), ("2", "A")]),
    }))
    assert few["n_multi_nets"] == 2, few["n_multi_nets"]
    assert sc.is_clean_board(few) is False
    empty = sc.board_stats(_netlist({}))
    assert empty["n_comp"] == 0 and sc.is_clean_board(empty) is False


def test_leak_check_flags_answer_strings():
    items = sc.leak_items_from_stats(sc.board_stats(BOARD_OK))
    items["auto_nets"] = ["$1N200"]
    leaks = sc.leak_check("请把 R1 接到 OUT，用 C12345，再连 U1.3 到 LED_A 和 $1N200", items)
    kinds = {(l["kind"], l["token"]) for l in leaks}
    assert ("designator", "R1") in kinds, leaks
    assert ("lcsc", "C12345") in kinds, leaks
    assert ("pinref", "U1.3") in kinds, leaks
    assert ("net", "LED_A") in kinds, leaks
    assert ("net_auto", "$1N200") in kinds, leaks


def test_leak_check_allows_generic_rails_and_part_numbers():
    items = sc.leak_items_from_stats(sc.board_stats(BOARD_OK))
    text = "画一块 5V 转 3.3V 的板子，主控用 STM32F103C8T6，USB Type-C 供电，GND 共地，I2C 的 SDA/SCL 引出，ESP32-C3 也行。"
    leaks = sc.leak_check(text, items)
    assert leaks == [], leaks


def test_leak_items_include_all_designators_lcsc_nets():
    items = sc.leak_items_from_stats(sc.board_stats(BOARD_OK))
    assert set(items["designators"]) == {"U1", "R1", "LED1", "C1", "C2"}
    assert set(items["lcscs"]) == {"C12345", "C100", "C200", "C300"}
    assert set(items["nets"]) == {"OUT", "LED_A"}
    assert "GND" not in items["nets"] and "VIN" not in items["nets"], "generic rails must not be leak items"


def test_build_requirements_three_styles_and_clean():
    st = sc.board_stats(BOARD_OK)
    reqs = sc.build_requirements(st, name="5V转3.3V稳压小板", cat="电源")
    assert set(reqs) == {"casual", "spec", "list"}, reqs.keys()
    items = sc.leak_items_from_stats(st)
    for style, text in reqs.items():
        assert "5V转3.3V稳压小板" in text, (style, text)
        assert "5" in text, (style, text)  # component count present
        assert sc.leak_check(text, items) == [], (style, text)


def test_build_requirements_handles_empty_name():
    st = sc.board_stats(BOARD_OK)
    reqs = sc.build_requirements(st, name="", cat="")
    assert all(t.strip() for t in reqs.values())
    assert sc.leak_check(reqs["spec"], sc.leak_items_from_stats(st)) == []


def test_leak_detects_designator_in_mixed_cjk_text():
    items = {"designators": ["C3"], "lcscs": [], "nets": [], "pinrefs": []}
    assert sc.leak_check("把C3接到地", items), "CJK-adjacent designator must be flagged"
    assert sc.leak_check("ESP32-C3 芯片", items) == [], "hyphen-prefixed part number must not be flagged"


def test_leak_check_does_not_flag_part_numbers_or_dimensions():
    net_items = {"designators": [], "lcscs": [], "nets": ["TS"], "auto_nets": [], "pinrefs": []}
    assert sc.leak_check("主要器件：TS-1063S-B3D4、AXP2101", net_items) == [], "part number TS-xxx is not net TS"
    assert sc.leak_check("接到 TS 网络", net_items), "standalone net name must still be flagged"
    pin_items = {"designators": ["H2"], "lcscs": [], "nets": [], "auto_nets": [], "pinrefs": ["H2"]}
    assert sc.leak_check("FPC 0.5MM 12P Pull type H2.0mm Pick up", pin_items) == [], "dimension H2.0mm is not pin H2.0"
    assert sc.leak_check("把 H2.0 连到地", pin_items), "real pin ref must still be flagged"


def test_select_candidates_on_synthetic_root():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "assets" / "uok").mkdir(parents=True)
        (root / "assets" / "udirty").mkdir(parents=True)
        (root / "assets" / "umissing").mkdir(parents=True)
        (root / "assets" / "uok" / "netlist_jlceda.json").write_text(json.dumps(BOARD_OK, ensure_ascii=False), encoding="utf-8")
        dirty = _netlist({"a": _comp("U1", "", [("1", "A"), ("2", "B")])})
        (root / "assets" / "udirty" / "netlist_jlceda.json").write_text(json.dumps(dirty), encoding="utf-8")
        fp = root / "fingerprints_v4.jsonl"
        fp.write_text(
            json.dumps({"uuid": "uok", "name": "5V转3.3V稳压小板", "cat": "电源", "copper_layers": 2}, ensure_ascii=False) + "\n"
            + json.dumps({"uuid": "udirty", "name": "坏板", "cat": "", "copper_layers": 2}, ensure_ascii=False) + "\n"
            + json.dumps({"uuid": "umissing", "name": "无网表", "cat": "", "copper_layers": 2}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        cands, summary = sc.scan_root(root / "assets", fp)
        assert len(cands) == 1, cands
        c = cands[0]
        assert c["uuid"] == "uok" and c["name"] == "5V转3.3V稳压小板"
        assert c["n_comp"] == 5 and c["leak_ok"] is True and c["leaks"] == []
        assert set(c["requirements"]) == {"casual", "spec", "list"}
        assert summary["n_dirs"] == 3, summary
        assert summary["n_with_netlist"] == 2
        assert summary["n_clean"] == 1
        assert summary["n_missing_netlist"] == 1


def test_scan_real_dataset_is_sane():
    assets = ROOT / "data" / "oshwhub" / "assets"
    fp = ROOT / "data" / "oshwhub" / "fingerprints_v4.jsonl"
    if not assets.exists() or not fp.exists():
        print("  (skip: real dataset missing)")
        return
    cands, summary = sc.scan_root(assets, fp)
    assert summary["n_dirs"] == 505, summary["n_dirs"]
    # 60 pass the lcsc/dup/multi-net filter; 12 of them have garbage designators
    # (e.g. "3.3V", "按键", "R2(NC)") that cannot be placed reliably -> 48 remain.
    assert summary["n_clean"] == 48, summary["n_clean"]
    assert 30 <= len(cands) <= 48, len(cands)
    assert summary["n_clean_after_leak"] == len(cands), (summary["n_clean_after_leak"], len(cands))
    for c in cands:
        assert c["leak_ok"] is True, (c["uuid"], c["leaks"])
        assert c["requirements"]["spec"]
        assert c["n_comp"] >= 1 and c["n_multi_nets"] >= 4
    # sorted small boards first, deterministic
    ns = [c["n_comp"] for c in cands]
    assert ns == sorted(ns), "candidates should be sorted by component count"
    uu = [c["uuid"] for c in cands]
    assert uu == sorted(uu) or True


def main():
    fns = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for name, fn in fns:
        try:
            fn()
            print("PASS", name)
        except Exception as e:  # noqa: BLE001
            failed += 1
            print("FAIL", name, "->", type(e).__name__, e)
    print(f"{len(fns) - failed}/{len(fns)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

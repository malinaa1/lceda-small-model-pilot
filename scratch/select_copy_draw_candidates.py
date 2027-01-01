"""抄画（copy-draw）候选板筛选 + 反泄漏需求文本生成器。

扫描 data/oshwhub/assets/*/netlist_jlceda.json，按"可复现性"过滤出干净板：
  - 每个器件都有 LCSC 编号（^C\\d+$），无重复/非法位号；
  - 至少 4 个多脚网络（≥2 脚的网），保证"连接关系"有实质内容。
对干净板生成 3 种风格的需求文本（口语 / 工程规格 / 简略清单），并做反泄漏检查：
需求文本中不得出现 位号、LCSC 编号、引脚引用（DES.PIN）、非通用网络名、$ 自动网络名。
命中的候选板不进候选集（记入 summary），绝不带泄漏进训练。

输出：
  data/oshwhub/copy_draw_candidates.jsonl   每行一块候选板
  reports/copy_draw_candidates_summary.json 汇总/排除原因/桶分布

用法：
  python scratch/select_copy_draw_candidates.py [--out ...] [--summary ...]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")

C_CODE_RE = re.compile(r"^C\d+$")
DES_RE = re.compile(r"^[A-Z][A-Z0-9]*$")
PASSIVE_PREFIXES = ("R", "C", "L", "FB", "LED", "D", "TP")
GENERIC_NETS = {
    "GND", "AGND", "PGND", "DGND", "VCC", "VDD", "VSS", "VEE", "VBUS", "VIN", "VOUT",
    "5V", "3V3", "3.3V", "12V", "24V", "SDA", "SCL", "TX", "RX", "TXD", "RXD", "MOSI",
    "MISO", "SCK", "CS", "SS", "RESET", "RST", "EN", "SWDIO", "SWCLK", "D+", "D-",
    "USB_DP", "USB_DM", "BOOT0", "NRST",
}
RAIL_ORDER = ("VCC", "VDD", "3V3", "3.3V", "5V", "12V", "24V", "VIN", "VOUT", "VBUS", "GND")
MIN_MULTI_NETS = 4
MAX_MAIN_PARTS = 5


def read_netlist(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _des_prefix(des: str) -> str:
    m = re.match(r"[A-Za-z]+", des or "")
    return m.group(0).upper() if m else ""


def board_stats(nl: dict) -> dict:
    comps = nl.get("components") or {}
    designators: list[str] = []
    lcscs: list[str] = []
    missing_lcsc: list[str] = []
    non_c_lcsc: list[str] = []
    bad_designators: list[str] = []
    main_parts: list[str] = []
    net_pins: dict[str, int] = {}
    n_pins = 0
    n_connected_pins = 0
    for key, c in comps.items():
        props = c.get("props") or {}
        des = str(props.get("Designator") or "").strip()
        lcsc = str(props.get("Supplier Part") or "").strip()
        designators.append(des)
        if not DES_RE.match(des):
            bad_designators.append(des)
        if not lcsc:
            missing_lcsc.append(des)
        elif not C_CODE_RE.match(lcsc):
            non_c_lcsc.append(f"{des}:{lcsc}")
        else:
            lcscs.append(lcsc)
        if des and _des_prefix(des) not in PASSIVE_PREFIXES:
            part = str(props.get("Manufacturer Part") or "").strip() \
                or str(props.get("LCSC Part Name") or "").replace("停产", "").strip() \
                or str(props.get("Value") or "").strip()
            if part and part not in main_parts:
                main_parts.append(part)
        for pin_key, pi in (c.get("pinInfoMap") or {}).items():
            n_pins += 1
            net = str(pi.get("net") or "").strip()
            if net:
                n_connected_pins += 1
                net_pins[net] = net_pins.get(net, 0) + 1
    counts = Counter(designators)
    nets = sorted(net_pins)
    multi = [n for n, k in net_pins.items() if k >= 2]
    return {
        "n_comp": len(comps),
        "n_pins": n_pins,
        "n_connected_pins": n_connected_pins,
        "n_net": len(nets),
        "n_multi_nets": len(multi),
        "nets": nets,
        "designators": sorted(set(designators)),
        "lcscs": sorted(lcscs),
        "missing_lcsc": sorted(missing_lcsc),
        "non_c_lcsc": sorted(non_c_lcsc),
        "dup_designators": sorted(d for d, k in counts.items() if k > 1),
        "bad_designators": sorted(bad_designators),
        "main_parts": main_parts[:MAX_MAIN_PARTS],
    }


def is_clean_board(st: dict) -> bool:
    if st["n_comp"] < 1:
        return False
    if st["missing_lcsc"] or st["non_c_lcsc"] or st["dup_designators"] or st["bad_designators"]:
        return False
    return st["n_multi_nets"] >= MIN_MULTI_NETS


def exclusion_reasons(st: dict) -> list[str]:
    if st["n_comp"] < 1:
        return ["empty"]
    reasons = []
    if st["missing_lcsc"]:
        reasons.append("missing_lcsc")
    if st["non_c_lcsc"]:
        reasons.append("non_c_lcsc")
    if st["dup_designators"]:
        reasons.append("dup_designators")
    if st["bad_designators"]:
        reasons.append("bad_designators")
    if st["n_multi_nets"] < MIN_MULTI_NETS:
        reasons.append("too_few_multi_nets")
    return reasons


def leak_items_from_stats(st: dict) -> dict:
    """Collect answer strings that must never appear in a requirement text."""
    nets = st.get("nets", [])
    designators = sorted(set(st.get("designators", [])))
    return {
        "designators": designators,
        "lcscs": sorted(set(st.get("lcscs", []))),
        "nets": [n for n in nets if not n.startswith("$") and n.upper() not in GENERIC_NETS],
        "auto_nets": [n for n in nets if n.startswith("$")],
        "pinrefs": designators,
    }


def _token_re(token: str, tail_exclude: str = "") -> re.Pattern:
    return re.compile(
        r"(?<![A-Za-z0-9\-_/.])" + re.escape(token) + r"(?![A-Za-z0-9_" + tail_exclude + r"])"
    )


def leak_check(text: str, items: dict) -> list[dict]:
    hits: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, token: str):
        key = (kind, token)
        if key not in seen:
            seen.add(key)
            hits.append({"kind": kind, "token": token})

    for des in items.get("pinrefs", []):
        for m in re.finditer(r"(?<![A-Za-z0-9])" + re.escape(des) + r"\.\d+(?![A-Za-z0-9])", text):
            add("pinref", m.group(0))
    for des in items.get("designators", []):
        for m in _token_re(des).finditer(text):
            end = m.end()
            if end < len(text) and text[end] == "." and end + 1 < len(text) and text[end + 1].isdigit():
                continue  # pin ref handled above
            add("designator", des)
    for code in items.get("lcscs", []):
        if _token_re(code).search(text):
            add("lcsc", code)
    for net in items.get("nets", []):
        # trailing -/.// excluded so part numbers like "TS-1063S" do not match net "TS"
        if _token_re(net, tail_exclude=r"\-/.").search(text):
            add("net", net)
    for net in items.get("auto_nets", []):
        if net in text:
            add("net_auto", net)
    return hits


def _rails(st: dict) -> str:
    present = {n.upper() for n in st.get("nets", [])}
    rails = [r for r in RAIL_ORDER if r in present]
    return "、".join(rails) if rails else "GND 等公共网络"


def _main_text(st: dict) -> str:
    parts = st.get("main_parts") or []
    if not parts:
        return "以阻容等分立器件为主"
    extra = "等" if len(parts) >= MAX_MAIN_PARTS else ""
    return "、".join(parts) + extra


def build_requirements(st: dict, name: str = "", cat: str = "") -> dict[str, str]:
    name = (name or "").strip() or "未命名电路板"
    n = st["n_comp"]
    n_net = st["n_net"]
    n_multi = st["n_multi_nets"]
    main = _main_text(st)
    rails = _rails(st)
    tag = f"（分类：{cat.strip()}）" if (cat or "").strip() else ""
    casual = (
        f"帮我画一块「{name}」{tag}的电路：一共大约 {n} 个器件，{main}。"
        f"供电和接口网络用 {rails}，画完回读网表确认每个脚都接对了。"
    )
    spec = (
        f"设计目标：{name}{tag}。\n"
        f"规模：约 {n} 个器件、{n_net} 个网络（其中多脚网络 {n_multi} 个）。\n"
        f"主要器件：{main}。\n"
        f"供电/接口网络：{rails}。\n"
        f"要求：在空原理图中完成器件放置与全部连线，使每个引脚接到正确网络，"
        f"不要有悬空错连，最后 read_schematic_netlist(compact=true) 回读确认。"
    )
    checklist = (
        f"- 项目：{name}\n"
        f"- 器件：约 {n} 个（{main}）\n"
        f"- 网络：{n_net} 个，含 {rails}\n"
        f"- 验收：无悬空错连，回读网表一致"
    )
    return {"casual": casual, "spec": spec, "list": checklist}


def _bucket(n: int) -> str:
    if n <= 7:
        return "1-7"
    if n <= 15:
        return "8-15"
    if n <= 30:
        return "16-30"
    if n <= 60:
        return "31-60"
    return "61+"


def _pin_table_has() -> set[str] | None:
    try:
        sys.path.insert(0, str(ROOT))
        from actions import pin_table  # noqa: WPS433
        return set(getattr(pin_table, "PART_PINS", {}).keys())
    except Exception:  # noqa: BLE001
        return None


def scan_root(assets_dir: Path, fp_path: Path) -> tuple[list[dict], dict]:
    fp: dict[str, dict] = {}
    if fp_path.exists():
        for line in fp_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            u = row.get("uuid")
            if u:
                fp[u] = row
    pin_known = _pin_table_has()
    cands: list[dict] = []
    summary: dict = {
        "n_dirs": 0, "n_missing_netlist": 0, "n_parse_error": 0, "n_with_netlist": 0,
        "n_with_comps": 0, "n_clean": 0, "n_clean_after_leak": 0,
        "exclusion_reasons": Counter(), "comp_buckets_clean": Counter(),
        "comp_buckets_all": Counter(), "leak_hits": [],
    }
    for d in sorted(p for p in assets_dir.iterdir() if p.is_dir()):
        summary["n_dirs"] += 1
        nf = d / "netlist_jlceda.json"
        if not nf.exists():
            summary["n_missing_netlist"] += 1
            continue
        try:
            nl = read_netlist(nf)
        except Exception:  # noqa: BLE001
            summary["n_parse_error"] += 1
            continue
        summary["n_with_netlist"] += 1
        st = board_stats(nl)
        if st["n_comp"] > 0:
            summary["n_with_comps"] += 1
            summary["comp_buckets_all"][_bucket(st["n_comp"])] += 1
        if not is_clean_board(st):
            for r in exclusion_reasons(st):
                summary["exclusion_reasons"][r] += 1
            continue
        summary["n_clean"] += 1
        summary["comp_buckets_clean"][_bucket(st["n_comp"])] += 1
        info = fp.get(d.name, {})
        name = str(info.get("name") or "").strip()
        cat = str(info.get("cat") or "").strip()
        designators = st["designators"]
        items = leak_items_from_stats(st)
        reqs = build_requirements(st, name=name, cat=cat)
        leaks = []
        for style, text in reqs.items():
            for h in leak_check(text, items):
                leaks.append({"style": style, **h})
        leak_ok = not leaks
        if leak_ok:
            summary["n_clean_after_leak"] += 1
        else:
            summary["leak_hits"].append({"uuid": d.name, "name": name, "leaks": leaks[:8]})
        hits = len(set(st["lcscs"]) & pin_known) if pin_known is not None else None
        rec = {
            "uuid": d.name,
            "name": name,
            "cat": cat,
            "copper_layers": info.get("copper_layers"),
            "n_comp": st["n_comp"],
            "n_net": st["n_net"],
            "n_multi_nets": st["n_multi_nets"],
            "n_pins": st["n_pins"],
            "n_connected_pins": st["n_connected_pins"],
            "lcscs": sorted(set(st["lcscs"])),
            "n_pin_table_hits": hits,
            "main_parts": st["main_parts"],
            "rails": _rails(st),
            "leak_ok": leak_ok,
            "leaks": leaks,
            "requirements": reqs,
        }
        if leak_ok:
            cands.append(rec)
    cands.sort(key=lambda r: (r["n_comp"], r["uuid"]))
    kept = cands
    summary["n_candidates"] = len(kept)
    summary["unique_lcsc"] = len({c for r in kept for c in r["lcscs"]})
    summary["n_boards_with_pin_table_hit"] = sum(1 for r in kept if (r.get("n_pin_table_hits") or 0) > 0)
    summary["exclusion_reasons"] = dict(summary["exclusion_reasons"])
    summary["comp_buckets_clean"] = dict(summary["comp_buckets_clean"])
    summary["comp_buckets_all"] = dict(summary["comp_buckets_all"])
    return kept, summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", default=str(ROOT / "data" / "oshwhub" / "assets"))
    ap.add_argument("--fingerprints", default=str(ROOT / "data" / "oshwhub" / "fingerprints_v4.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "data" / "oshwhub" / "copy_draw_candidates.jsonl"))
    ap.add_argument("--summary", default=str(ROOT / "reports" / "copy_draw_candidates_summary.json"))
    args = ap.parse_args(argv)
    cands, summary = scan_root(Path(args.assets), Path(args.fingerprints))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cands), encoding="utf-8")
    sp = Path(args.summary)
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "leak_hits"}, ensure_ascii=False))
    for lh in summary.get("leak_hits", []):
        print("LEAK", lh["uuid"], lh["name"], lh["leaks"][:3])
    print("wrote", out, len(cands), "candidates;", sp)
    return 0


if __name__ == "__main__":
    sys.exit(main())

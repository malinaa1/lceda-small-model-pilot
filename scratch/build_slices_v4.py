"""把板级指纹 + 资产网表切成可训练样本（CPU-only，不碰 EDA）。

切片类型：
- board_profile  1/板：板名+层数+器件/焊盘/走线数 -> 线宽/过孔比/45°合规率/段长等指标
- layer_length   每铜层：板名+层ID -> 该层走线长度(mil)
- net_pins       每个非单脚网络：板名+网络名 -> 焊盘列表(位号.脚)
- comp_item      每个器件：板名+位号 -> 封装/型号

输出：data/oshwhub/slices_v4.jsonl  摘要：reports/slices_v4.json
用法：python scratch/build_slices_v4.py [--max-nets 40] [--max-comps 60]
"""
import json, os, re, sys, random, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "oshwhub"
ASSETS = DATA / "assets"
OUT = DATA / "slices_v4.jsonl"
REP = ROOT / "reports" / "slices_v4.json"

MAX_NETS = 40
MAX_COMPS = 60
if "--max-nets" in sys.argv:
    MAX_NETS = int(sys.argv[sys.argv.index("--max-nets") + 1])
if "--max-comps" in sys.argv:
    MAX_COMPS = int(sys.argv[sys.argv.index("--max-comps") + 1])


def parse_protel(path):
    """返回 (comps, nets)：comps=[{designator,footprint,parttype}], nets=[(name,[pin...])]"""
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return [], []
    comps, nets = [], []
    i, n = 0, len(lines)
    while i < n:
        s = lines[i].strip()
        if s == "[":
            j = i + 1
            blk = []
            while j < n and lines[j].strip() != "]":
                blk.append(lines[j].strip())
                j += 1
            d = {}
            k = 0
            while k + 1 < len(blk):
                key = blk[k].strip()
                if key in ("DESIGNATOR", "FOOTPRINT", "PARTTYPE"):
                    d[key.lower()] = blk[k + 1].strip()
                    k += 2
                else:
                    k += 1
            if d.get("designator"):
                comps.append(d)
            i = j + 1
            continue
        if s == "(":
            j = i + 1
            blk = []
            while j < n and lines[j].strip() != ")":
                blk.append(lines[j].strip())
                j += 1
            if blk:
                name = blk[0].split()[0]
                pins = []
                for ln in blk[1:]:
                    parts = ln.split()
                    if parts and "-" in parts[0]:
                        pins.append(parts[0])
                nets.append((name, pins))
            i = j + 1
            continue
        i += 1
    return comps, nets


def main():
    fps = []
    with open(DATA / "fingerprints_v4.jsonl", encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                try:
                    fps.append(json.loads(ln))
                except Exception:
                    pass

    out = open(OUT, "w", encoding="utf-8")
    counts = {"board_profile": 0, "layer_length": 0, "net_pins": 0, "comp_item": 0}
    boards_with_net = 0
    board_ids = set()

    def emit(rec):
        counts[rec["kind"]] += 1
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")

    for b in fps:
        uid = b.get("uuid")
        if not uid or uid in board_ids:
            continue
        board_ids.add(uid)
        ok = b.get("ok")
        if not ok or not b.get("tracks"):
            # 仍出 board_profile（空板/仅原理图也是负样本）
            pass
        prof = {
            "kind": "board_profile",
            "uuid": uid,
            "q": "板「%s」共 %s 个铜层，%s 器件，%s 焊盘。它的下钻布线指标是什么？" % (
                b.get("name"), b.get("copper_layers"), b.get("components"), b.get("pads")),
            "a": {
                "w_p50_mil": b.get("w_p50"), "w_p10_mil": b.get("w_p10"), "w_p90_mil": b.get("w_p90"),
                "via_per_track": round((b.get("vias") or 0) / max(1, (b.get("tracks") or 0)), 3),
                "angle_ok_ratio": b.get("angle_ok_ratio"),
                "seg_p50_mil": b.get("seg_p50"), "total_len_mil": b.get("total_len_mil"),
                "tracks": b.get("tracks"), "vias": b.get("vias"),
                "pours": b.get("pours"), "poured": b.get("poured"),
                "layers": b.get("copper_layers"), "cat": b.get("cat"),
            },
        }
        emit(prof)

        lbl = b.get("len_by_layer")
        if isinstance(lbl, list):
            for pair in lbl:
                try:
                    lid, ln = pair[0], pair[1]
                except Exception:
                    continue
                emit({
                    "kind": "layer_length", "uuid": uid,
                    "q": "板「%s」层 ID %s 的走线总长(mil)？" % (b.get("name"), lid),
                    "a": ln,
                })

        adir = ASSETS / uid
        if adir.is_dir():
            boards_with_net += 1
            protel = adir / "netlist_protel2.txt"
            comps, nets = parse_protel(protel)
            if nets:
                # 确定性采样：优先多脚网络，再按名字排序抽样
                multi = [(nm, pins) for nm, pins in nets if len(pins) >= 2]
                multi.sort(key=lambda t: (-len(t[1]), t[0]))
                pick = multi[:MAX_NETS]
                for nm, pins in pick:
                    emit({
                        "kind": "net_pins", "uuid": uid,
                        "q": "板「%s」网络 %s 连了哪些焊盘？" % (b.get("name"), nm),
                        "a": pins,
                    })
            if comps:
                pickc = comps[:MAX_COMPS]
                for c in pickc:
                    emit({
                        "kind": "comp_item", "uuid": uid,
                        "q": "板「%s」位号 %s 的封装/型号是什么？" % (b.get("name"), c.get("designator")),
                        "a": {"footprint": c.get("footprint"), "parttype": c.get("parttype")},
                    })
    out.close()

    rep = {
        "boards": len(board_ids),
        "boards_with_net_assets": boards_with_net,
        "counts": counts, "total_slices": sum(counts.values()),
        "sampling": {"max_nets_per_board": MAX_NETS, "max_comps_per_board": MAX_COMPS},
    }
    REP.parent.mkdir(parents=True, exist_ok=True)
    REP.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()

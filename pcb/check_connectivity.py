"""连通性自检：焊盘中心 / 走线端点 / 过孔按容差并簇，报每网被拆成几块、哪些焊盘悬空。
不依赖 EDA 的 DRC，用来自研布线器定位断点；后续也可作为小模型的可验证奖励判据。
用法：python pcb\\check_connectivity.py runs\\pcb_state_vXX.json [out.json]
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

TOL = 3.0


def main(state_file: str, out_file: str | None = None) -> None:
    st = json.loads(Path(state_file).read_text(encoding="utf-8"))
    nodes: list[dict] = []
    for c in st["components"]:
        for p in c["pads"]:
            if not p.get("net"):
                continue
            nodes.append({"net": p["net"], "layer": p["layer"], "x": p["x"], "y": p["y"],
                          "kind": "pad", "des": c["designator"], "num": p["num"]})
    for t in st["tracks"]:
        if not t.get("net"):
            continue
        nodes.append({"net": t["net"], "layer": t["layer"], "x": t["x1"], "y": t["y1"], "kind": "line"})
        nodes.append({"net": t["net"], "layer": t["layer"], "x": t["x2"], "y": t["y2"], "kind": "line"})
    for v in st["vias"]:
        if not v.get("net"):
            continue
        nodes.append({"net": v["net"], "layer": 0, "x": v["x"], "y": v["y"], "kind": "via"})

    parent = list(range(len(nodes)))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def join(i: int, j: int) -> None:
        ra, rb = find(i), find(j)
        if ra != rb:
            parent[rb] = ra

    # 同一条线的两个端点必须算连通（它们本来就是同一块铜），不能只靠距离判据
    line_pairs: list[tuple[int, int]] = []
    k = 0
    for t in st["tracks"]:
        if not t.get("net"):
            continue
        line_pairs.append((k, k + 1))
        k += 2
    for i, j in line_pairs:
        join(i, j)

    unions = 0
    by_net: dict[str, list[int]] = defaultdict(list)
    for i, n in enumerate(nodes):
        by_net[n["net"]].append(i)
    for _net, idxs in by_net.items():
        for i in range(len(idxs)):
            A = nodes[idxs[i]]
            for j in range(i + 1, len(idxs)):
                B = nodes[idxs[j]]
                if abs(A["x"] - B["x"]) > TOL or abs(A["y"] - B["y"]) > TOL:
                    continue
                if A["layer"] != B["layer"] and A["kind"] != "via" and B["kind"] != "via":
                    continue
                ra, rb = find(idxs[i]), find(idxs[j])
                if ra != rb:
                    parent[rb] = ra
                    unions += 1

    report = []
    for net, idxs in by_net.items():
        pads = [i for i in idxs if nodes[i]["kind"] == "pad"]
        if not pads:
            continue
        groups: dict[int, list[int]] = defaultdict(list)
        for i in pads:
            groups[find(i)].append(i)
        if len(groups) <= 1:
            continue
        big = max(groups, key=lambda k: len(groups[k]))
        lone = [{"des": nodes[i]["des"], "num": nodes[i]["num"],
                 "x": round(nodes[i]["x"], 1), "y": round(nodes[i]["y"], 1)}
                for k, g in groups.items() if k != big for i in g]
        report.append({"net": net, "groups": len(groups), "pads": len(pads), "lone": lone})

    report.sort(key=lambda r: -len(r["lone"]))
    total = sum(len(r["lone"]) for r in report)
    print(f"网络 {len(by_net)} 个，合并 {unions} 次；被拆开的网络 {len(report)} 个；悬空焊盘 {total} 个")
    for r in report:
        head = ", ".join(f"{p['des']}.{p['num']}" for p in r["lone"][:10])
        print(f"  {r['net']}: {r['groups']}块/{r['pads']}盘 -> 悬空 {len(r['lone'])}: {head}")
    if out_file:
        Path(out_file).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:3])

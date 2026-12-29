"""受控实验：power 样式符号到底为什么报 SHOWDANDLING。

流程：角落放一个电阻 -> attach_port(power) -> 枚举 NetFlag 真实坐标 -> 跑 DRC
     -> 对照 GND 样式重复一遍 -> 实验完删除，不污染已有电路。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
WS = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))
R10K = "C5879572"

IDENT = json.dumps(
    {
        "projectId": WS["project_uuid"],
        "schematicName": WS["schematic_name"],
        "pageName": WS["schematic_page_name"],
    },
    ensure_ascii=False,
)
LIST_FLAGS = """
const opts = Object.assign({}, %s, {types: ["NetFlag"], region: {minX: 0, minY: 0, maxX: 1170, maxY: 825}});
const r = await eda.sch_Document.getElementsInRegion(opts);
const arr = Array.isArray(r) ? r : (r && (r.items || r.value || r.elements)) || [];
return arr.map((e) => ({id: e.primitiveId || e.id, net: e.net || null, x: e.x, y: e.y}));
""" % IDENT


def flags() -> list[dict]:
    r = executor.invoke(SID, LIST_FLAGS, timeout_ms=60000)
    return (r.get("value") or []) if r.get("ok") else []


def drc() -> dict:
    r = executor.execute_action("run_sch_drc", {}, SID)
    return r.get("value") or r


def dangling(res: dict) -> list[str]:
    txt = json.dumps(res, ensure_ascii=False)
    out = []
    for key in ("SHOWDANDLING", "DANGLING", "悬空"):
        if key in txt:
            out.append(key)
    return out


def main() -> int:
    before_ids = {f["id"] for f in flags()}
    print("实验前 NetFlag:", len(before_ids))

    # 实验区：右下空白 (950,250)/(950,150)，避开已有电路
    exp = [
        ("RX1", R10K, 950, 300, 0, "1", "VX_PWR", "power"),
        ("RX2", R10K, 950, 150, 0, "1", "GX_GND", "gnd"),
    ]
    for des, lcsc, x, y, rot, pin, net, style in exp:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des} ok={r.get('ok')} {json.dumps(r.get('error') or '', ensure_ascii=False)[:80]}")
    for des, lcsc, x, y, rot, pin, net, style in exp:
        r = executor.execute_action(
            "attach_port", {"designator": des, "pin": pin, "net_name": net, "style": style}, SID
        )
        val = r.get("value") or {}
        print(f"attach {style:6s} ok={r.get('ok')} portAt={val.get('portAt')} points={val.get('points')} "
              f"{json.dumps(r.get('error') or '', ensure_ascii=False)[:100]}")

    new_flags = [f for f in flags() if f["id"] not in before_ids]
    print("\n新 NetFlag 定位:", json.dumps(new_flags, ensure_ascii=False))

    d = drc()
    txt = json.dumps(d, ensure_ascii=False)
    print("\nDRC 里出现的悬空标记:", dangling(d))
    for kw in ("VX_PWR", "GX_GND"):
        idx = txt.find(kw)
        print(f"  {kw}: {'出现' if idx >= 0 else '未出现'}", txt[max(0, idx - 120): idx + 120] if idx >= 0 else "")

    # 清理实验器件
    ids = []
    comps = (executor.execute_action("get_schematic_components", {}, SID).get("value") or {}).get("items") or []
    for c in comps:
        if (c.get("designator") or "").startswith("RX"):
            ids.append(c["primitiveId"])
    for des in ids:
        pass
    if ids:
        r = executor.execute_action("delete_schematic_primitives", {"type": "component", "primitiveIds": ids}, SID)
        print("\n清理实验器件:", json.dumps(r.get("value") or r.get("error"), ensure_ascii=False)[:200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

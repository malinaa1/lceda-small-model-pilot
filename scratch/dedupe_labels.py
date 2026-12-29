"""清掉同一节点上的冗余同名网络标签（ONENETNAME 噪音）。

背景（L2_07 v4 实测）：每次 `sch_PrimitiveWire.create` 传了 net 名，EDA 就自动在
这条线上补一个 NetLabel。于是「一个节点被两条线接入」时，同一电气节点上会挂 2~4 个
同名标签，官方 DRC 报 ONENETNAME（一个节点上多个网络名）。电气没错，但是纯视觉噪音，
也让人一眼看不出到底哪条线属于哪个网。

做法：按 net 分组，每组只保留第一个标签，其余用官方 removeNetLabel 精确删除。
删标签不改变网络归属（网络名保存在导线自身属性上），所以删完必须回读网表确认
每个引脚的网络名一字不变 —— 不许"看着干净了"就交差。

用法：python scratch/dedupe_labels.py [--dry]
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
WS = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))
DRY = "--dry" in sys.argv

LIST_CODE = """
const opts = {
  schematicName: %s,
  pageName: %s,
  region: {minX: 0, minY: 0, maxX: 1170, maxY: 825}
};
const r = await eda.sch_Document.getElementsInRegion(opts);
const arr = Array.isArray(r) ? r : (r && (r.items || r.value || r.elements)) || [];
const out = [];
for (const e of arr) {
  const t = e.type || '';
  if (t !== 'NetLabel') continue;
  out.push({
    id: e.primitiveId || e.id,
    net: e.net || (e.props && e.props.net) || null,
    text: e.text || (e.props && e.props.text) || null,
    x: e.x !== undefined ? e.x : (e.position && e.position.x),
    y: e.y !== undefined ? e.y : (e.position && e.position.y)
  });
}
return out;
""" % (json.dumps(WS["schematic_name"]), json.dumps(WS["schematic_page_name"]))

DEL_CODE_TPL = """
const args = {projectId: %s, schematicName: %s, pageName: %s, primitiveId: __PID__};
const r = await eda.sch_SourcePrimitiveAttribute.removeNetLabel(args);
return r === undefined ? true : r;
""" % (
    json.dumps(WS["project_uuid"]),
    json.dumps(WS["schematic_name"]),
    json.dumps(WS["schematic_page_name"]),
)


def list_labels() -> list[dict]:
    r = executor.invoke(SID, LIST_CODE, timeout_ms=120000)
    if not r.get("ok"):
        raise SystemExit(f"枚举失败: {json.dumps(r, ensure_ascii=False)[:400]}")
    return r.get("value") or []


def main() -> int:
    before_nets = me._netlist_pins(SID)
    labels = list_labels()
    print(f"共 {len(labels)} 个 NetLabel")

    groups: dict[str, list[dict]] = {}
    for lab in labels:
        groups.setdefault(str(lab.get("net") or ""), []).append(lab)

    # 全局电源网不动：GND/VCC 这类会在图上前后左右各摆一个符号，每个符号配一个同名
    # 标签是正常的画法，它们落在互不相连的独立节点上，不会触发 ONENETNAME。
    # 只有信号网（一个电气节点被多条线接入）才存在"同一节点挂多个同名标签"的问题。
    GLOBAL = {"GND", "AGND", "DGND", "PGND", "VCC", "VDD", "VSS", "VIN", "VBAT"}

    print("\n按网络分组（每组保留第 1 个）：")
    for net, items in sorted(groups.items()):
        keep = items[0]
        extra = items[1:]
        mark = "  [全局网，跳过]" if net.upper() in GLOBAL else ""
        print(f"  {net:8s} 共 {len(items)} 个，保留 @({keep.get('x')},{keep.get('y')}) "
              f"id={keep.get('id')}，待删 {len(extra)}{mark}")
        for e in extra:
            print(f"      - @({e.get('x')},{e.get('y')}) id={e.get('id')}")

    doomed = [
        e
        for net, items in groups.items()
        if net.upper() not in GLOBAL
        for e in items[1:]
    ]
    if not doomed:
        print("\n没有冗余标签，无需改动。")
        return 0
    if DRY:
        print(f"\n[dry] 将删除 {len(doomed)} 个，未执行。")
        return 0

    print(f"\n开始删除 {len(doomed)} 个冗余标签…")
    failed = []
    for e in doomed:
        code = DEL_CODE_TPL.replace("__PID__", json.dumps(e.get("id")))
        r = executor.invoke(SID, code, timeout_ms=60000)
        ok = r.get("ok") and r.get("value") not in (False, None, "false")
        print(f"  del {e.get('net'):8s} @({e.get('x')},{e.get('y')}) -> ok={ok}")
        if not ok:
            failed.append((e, r))

    # 回读：网络归属必须一字不变
    after_nets = me._netlist_pins(SID)
    names_changed = {
        p: (before_nets.get(p), after_nets.get(p))
        for p in set(before_nets) | set(after_nets)
        if before_nets.get(p) != after_nets.get(p)
    }
    left = list_labels()
    print(f"\n删后剩余 NetLabel {len(left)} 个")
    print("网络归属变化:", json.dumps(names_changed, ensure_ascii=False) if names_changed else "无（符合预期）")
    if failed:
        print("失败明细:", json.dumps([str(x[1])[:120] for x in failed], ensure_ascii=False))

    good = not names_changed and not failed
    print("\nRESULT:", "PASS" if good else "FAIL")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())

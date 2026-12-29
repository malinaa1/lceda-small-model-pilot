"""清理图框外孤儿标签，并把重复的 VIN5V 标签收敛成一个。

依据：getElementsInRegion({schematicName, pageName, region}) 可枚举整页元素并拿到 primitiveId；
      sch_SourcePrimitiveAttribute.removeNetLabel({...identity, primitiveId}) 删除。
注意：写入异步生效，删完等待约 1s 再回读确认。
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
WS = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))

IDENT = json.dumps(
    {
        "projectId": WS["project_uuid"],
        "schematicName": WS["schematic_name"],
        "pageName": WS["schematic_page_name"],
    },
    ensure_ascii=False,
)

LIST_CODE = """
const opts = Object.assign({}, %s, {region: {minX: -200, minY: -200, maxX: 1400, maxY: 1200}});
const r = await eda.sch_Document.getElementsInRegion(opts);
const arr = Array.isArray(r) ? r : (r && (r.items || r.value || r.elements)) || [];
return arr.filter((e) => e.type === "NetLabel").map((e) => ({
  id: e.primitiveId || e.id, net: e.net || null, text: e.text || null,
  x: e.x !== undefined ? e.x : (e.position && e.position.x),
  y: e.y !== undefined ? e.y : (e.position && e.position.y)
}));
""" % IDENT

DELETE_TMPL = """
const r = await eda.sch_SourcePrimitiveAttribute.removeNetLabel(
  Object.assign({}, %s, {primitiveId: %s})
);
return r;
"""


def list_labels() -> list[dict]:
    r = executor.invoke(SID, LIST_CODE, timeout_ms=60000)
    return r.get("value") or [] if r.get("ok") else []


def main() -> int:
    before = list_labels()
    print(f"删除前 NetLabel {len(before)} 个")

    doomed: list[dict] = []
    seen_vin = 0
    for lab in sorted(before, key=lambda e: (-(e.get("y") or 0), e.get("x") or 0)):
        net = (lab.get("net") or "").upper()
        x, y = lab.get("x") or 0, lab.get("y") or 0
        if net in {"LED_NET", "LINK"}:
            doomed.append(lab)
            continue
        if net == "VIN5V":
            seen_vin += 1
            if seen_vin > 1:  # 只保留最靠上的一个
                doomed.append(lab)

    print(f"计划删除 {len(doomed)} 个：")
    for lab in doomed:
        print(f"  {lab.get('net'):8s} id={lab.get('id')} at=({lab.get('x')},{lab.get('y')})")

    ok = 0
    for lab in doomed:
        code = DELETE_TMPL % (IDENT, json.dumps(lab["id"]))
        r = executor.invoke(SID, code, timeout_ms=60000)
        val = r.get("value") if r.get("ok") else r.get("error")
        good = bool(isinstance(val, dict) and val.get("ok"))
        print(f"  del {lab.get('net'):8s} -> {json.dumps(val, ensure_ascii=False)[:120]}")
        ok += 1 if good else 0

    time.sleep(1.5)
    after = list_labels()
    left = sorted((e.get("net") or "", e.get("x"), e.get("y")) for e in after)
    print(f"\n删除成功 {ok}/{len(doomed)}；删除后剩余 {len(after)} 个：{left}")
    return 0 if ok == len(doomed) else 1


if __name__ == "__main__":
    raise SystemExit(main())

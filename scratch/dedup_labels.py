"""删除同名网络的多余 NetLabel（同网多笔 create 会各生成一个标签）。

全局网（GND/VCC/VDD/VIN*/VBAT 等）本来就该多处放符号，不处理。
用法：python scratch/dedup_labels.py <sessionId> [--dry]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor, layout_check as L  # noqa: E402

POWER_ISH = {"GND", "AGND", "DGND", "PGND", "VCC", "VDD", "VSS", "VBAT", "VIN"}


def is_global(net: str) -> bool:
    u = net.upper()
    return u in POWER_ISH or u.startswith("V")


def main() -> int:
    sid = sys.argv[1]
    dry = "--dry" in sys.argv
    ws = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))

    els = L.collect(sid)
    labels: dict[str, list[dict]] = {}
    for e in els:
        if e.get("type") == "NetLabel":
            labels.setdefault(str(e.get("net") or ""), []).append(e)

    targets = {n: v for n, v in labels.items() if len(v) > 1 and n and not is_global(n)}
    if not targets:
        print("no duplicate non-global label")
        return 0

    ids: list[str] = []
    for net, items in targets.items():
        keep = items[0]
        print(f"{net}: keep {keep['id']}, drop {[x['id'] for x in items[1:]]}")
        ids.extend(x["id"] for x in items[1:])

    if dry:
        print("dry-run, nothing removed")
        return 0

    code_lines = [
        "const ws = %s;" % json.dumps(ws, ensure_ascii=False),
        "const ids = %s;" % json.dumps(ids),
        "const removed = [];",
        "for (const id of ids) {",
        "  const r = await eda.sch_SourcePrimitiveAttribute.removeNetLabel({",
        "    projectId: ws.project_uuid, schematicName: ws.schematic_name,",
        "    pageName: ws.schematic_page_name, primitiveId: id,",
        "  });",
        "  removed.push({ id, ok: !!r });",
        "}",
        "return removed;",
    ]

    res = executor.invoke(sid, "\n".join(code_lines), timeout_ms=60000)
    print(json.dumps(res, ensure_ascii=False)[:600])
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

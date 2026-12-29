"""L2_06 三个失败动作的受控重试：改参数，逐个验证，再决定是否整体重画。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"


def show(tag):
    code = """
const opts = {schematicName: "Schematic1", pageName: "P1",
  region: {minX: 500, minY: 380, maxX: 640, maxY: 580}};
const r = await eda.sch_Document.getElementsInRegion(opts);
return (Array.isArray(r) ? r : []).map(e => ({
  t: e.type, net: e.net || null,
  x: e.x, y: e.y, line: e.line || null
}));
"""
    r = executor.invoke(SID, code, 60000)
    print(f"--- {tag} C2 周边图元 ---")
    for e in (r.get("value") or []):
        print("   ", json.dumps(e, ensure_ascii=False)[:180])


def try_action(tag, name, args):
    r = executor.execute_action(name, args, SID)
    print(f"{tag:34s} ok={r.get('ok')} {json.dumps(r.get('error') or (r.get('value') or {}).get('at') or '', ensure_ascii=False)[:150]}")
    return r.get("ok")


def main() -> int:
    show("重试前")
    try_action("A1 attach C2.2 GND off=0", "attach_port",
               {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd", "offset": 0})
    try_action("A2 attach C2.2 GND off=40", "attach_port",
               {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd", "offset": 40})
    try_action("A3 attach C2.2 GND off=-40", "attach_port",
               {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd", "offset": -40})
    try_action("B1 label U2.4 V2V5 lead=60", "label_pin",
               {"designator": "U2", "pin": "4", "net_name": "V2V5", "lead": 60, "offset": -40})
    try_action("C1 label R1.1 V2V5 lead=60", "label_pin",
               {"designator": "R1", "pin": "1", "net_name": "V2V5", "lead": 60, "offset": 0})
    show("重试后")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

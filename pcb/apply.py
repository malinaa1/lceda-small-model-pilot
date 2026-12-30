"""把布局结果写回 EDA：一次 invoke 批量移动 23 个器件 + 重设板框。

EDA 侧单步动作要 20~60s（渲染要重排），逐器件调 23 次 move_component 会拖到十几分钟；
打包成一个脚本一次下发，实测 3~5s 完成。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

JS = (ROOT / "pcb" / "apply_place.js").read_text(encoding="utf-8")


def apply(session_id: str, place_file: str | Path, timeout_ms: int = 240000) -> dict:
    data = json.loads(Path(place_file).read_text(encoding="utf-8"))
    args = {
        "box": data["box"],
        # 板框多边形专用参数 [x, 顶边y, 宽, 高]；box 是给布线器/渲染器的两角点，
        # 两者不能混用（混用会让布线器的板高变 0）。
        "box_poly": data.get("box_poly") or data["box"],
        # 每行原样传过去：[designator, x, y, rot] 或 [designator, x, y, rot, layer]
        # 早先在这里截成 4 个元素，导致"器件翻面"永远不生效（BT1 放背面形同虚设）。
        "place": [[k, *v] for k, v in data["place"].items()],
    }
    r = executor.invoke(session_id, JS, args, timeout_ms)
    if not r.get("ok"):
        raise RuntimeError(f"apply_place 失败：{r.get('error')}")
    return r["value"]


def main() -> int:
    sid = sys.argv[1]
    pf = sys.argv[2] if len(sys.argv) > 2 else ROOT / "runs" / "pcb_place.json"
    v = apply(sid, pf)
    print("板框:", v.get("outline"))
    print(f"移动 {len(v['moved'])} 个器件，缺失 {v['missing']}")
    for m in v["moved"][:5]:
        print("  ", m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

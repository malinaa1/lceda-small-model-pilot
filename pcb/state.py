"""把当前 PCB 状态抓成 JSON（器件+焊盘+走线+过孔+板框），供 Python 侧布局/布线/评分用。

EDA 单次 invoke 是最贵的一步（毫秒级 CLI，但渲染侧要遍历文档），
所以一次性抓全，所有几何推理在 Python 里做完，再一次性批量下发。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

JS = (ROOT / "pcb" / "dump_pcb.js").read_text(encoding="utf-8")


def dump(session_id: str, timeout_ms: int = 180000) -> dict:
    r = executor.invoke(session_id, JS, {}, timeout_ms)
    if not r.get("ok"):
        raise RuntimeError(f"dump_pcb 失败：{r.get('error')}")
    return r["value"]


def main() -> int:
    sid = sys.argv[1]
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "runs" / "pcb_state.json"
    st = dump(sid)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    print(f"器件 {len(st['components'])} / 走线 {len(st['tracks'])} / 过孔 {len(st['vias'])} / 板框 {len(st['outline'])} -> {out}")
    # 焊盘尺寸字段是否可用：决定布线能算多准
    sample = next((p for c in st["components"] for p in c["pads"] if p["w"]), None)
    print("pad size sample:", sample)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""导出当前 PCB 为 PNG（俯视整板）。

用法: python pcb/export_png.py <session_id> <out.png> [width]
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402


def export_png(sid: str, out: Path, width: int = 2400) -> Path:
    code = f'''const f = await eda.pcb_ManufactureData.getPngFile({{fileName:'pcb.png',resolution:{{width:{width}}}}});
if(!f) return {{kind:'undefined'}};
const buf = await f.arrayBuffer();
const bytes = new Uint8Array(buf);
let bin=''; const CH=8192;
for(let i=0;i<bytes.length;i+=CH){{ bin += String.fromCharCode.apply(null, bytes.subarray(i,i+CH)); }}
return {{kind:'bytes', name:f.name, size:bytes.length, b64: btoa(bin)}};'''
    r = executor.invoke(sid, code, timeout_ms=300000)
    v = r.get("value") or {}
    if v.get("kind") != "bytes":
        raise RuntimeError(f"导出失败: {json.dumps(r, ensure_ascii=False)[:500]}")
    data = base64.b64decode(v["b64"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"saved {out} ({len(data)} bytes, name={v.get('name')})")
    return out


if __name__ == "__main__":
    sid = sys.argv[1]
    out = Path(sys.argv[2])
    w = int(sys.argv[3]) if len(sys.argv) > 3 else 2400
    export_png(sid, out, w)

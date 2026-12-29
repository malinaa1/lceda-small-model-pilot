"""用 SCH_PrimitiveWire.get 拿权威 line，判断 EDA 写出的段列表到底有没有斜段。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from actions import layout_check as L  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "0bff81bf-8a78-41cc-8754-241a88a36243"


def main() -> int:
    ws = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))
    code = """
const all = await eda.sch_PrimitiveWire.getAll();
const out = [];
for (const w of all) {
  out.push({ id: w.getState_PrimitiveId(), net: w.getState_Net(), line: w.getState_Line() });
}
return out;
"""
    res = executor.invoke(SID, code, timeout_ms=60000)
    if not res.get("ok"):
        print("INVOKE FAIL", json.dumps(res, ensure_ascii=False)[:500])
        return 1
    rows = res.get("value") or []
    print(f"wire groups = {len(rows)}")
    for r in rows:
        line = r.get("line") or []
        flat = []
        for seg in line:
            if isinstance(seg, (list, tuple)):
                flat.extend([float(v) for v in seg])
            else:
                flat.append(float(seg))
        segs = [(flat[i], flat[i + 1], flat[i + 2], flat[i + 3]) for i in range(0, len(flat) - 3, 4)]
        diag = [s for s in segs
                if abs(s[0] - s[2]) > 0.5 and abs(s[1] - s[3]) > 0.5]
        print(f"\nnet={r.get('net')} id={r.get('id')} raw_len={len(flat)} segs={len(segs)} diag={len(diag)}")
        print("  raw:", line)
        for s in diag:
            print("  DIAG:", s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

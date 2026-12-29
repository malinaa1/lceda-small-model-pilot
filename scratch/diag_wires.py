"""打印当前原理图所有 Wire 的原始 line 与每段角度，定位 diagonal_wire 到底哪一段是斜的。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import layout_check as L  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "0bff81bf-8a78-41cc-8754-241a88a36243"


def main() -> int:
    els = L.collect(SID)
    wires = [e for e in els if e.get("type") == "Wire"]
    print(f"wires={len(wires)}")
    for w in wires:
        segs = L._segments(w)
        bad = [s for s in segs if abs(s[0][0] - s[1][0]) > 0.5 and abs(s[0][1] - s[1][1]) > 0.5]
        print(f"\nnet={w.get('net')} id={w.get('id')} segs={len(segs)} diag={len(bad)}")
        print("  raw line:", w.get("line"))
        for s in bad:
            print("  DIAG:", s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

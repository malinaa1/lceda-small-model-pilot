"""pmos_reverse_protection 步骤重排（2027-01-01 第二次真机验证后）。

现象：connect Q1.1↔R1.1(GATE) 绕开 Q1 本体选了 midy=500 通道（Q1 脚 y=560 向下 60），
而 Q1.2(bottom 脚 540) 的 attach_port 直出端点恰好也是 500 → 端口端点落在 GATE 线上 → 短路回滚。

修复：把 Q1.2/Q1.3 的 attach_port 挪到 GATE connect 之前执行；之后 GATE 选路时
y=500/620 两条通道的几何冲突会被路障检查拒掉，自动退到 y=470 通道。网表不变。

用法: python scratch/reorder_pmos_steps.py [--dry-run]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "template" / "library"
TID = "pmos_reverse_protection"


def _is_attach(s, des, pin):
    a = s.get("arguments", {})
    return s.get("action") == "attach_port" and a.get("designator") == des and str(a.get("pin")) == str(pin)


def _is_gate_connect(s):
    a = s.get("arguments", {})
    return (
        s.get("action") == "connect_pins"
        and {a.get("a_designator"), a.get("b_designator")} == {"Q1", "R1"}
        and a.get("net") == "GATE"
    )


def main(argv=None) -> int:
    dry = "--dry-run" in (argv or sys.argv)
    p = LIB / f"{TID}.json"
    t = json.loads(p.read_text(encoding="utf-8"))
    steps = t["steps"]
    gate_idx = next((i for i, s in enumerate(steps) if _is_gate_connect(s)), None)
    if gate_idx is None:
        raise SystemExit("找不到 GATE connect_pins 步骤")
    moved = [s for s in steps if _is_attach(s, "Q1", "2") or _is_attach(s, "Q1", "3")]
    if len(moved) != 2:
        raise SystemExit(f"Q1.2/Q1.3 attach 步骤数={len(moved)}（应为 2）")
    if all(steps.index(m) < gate_idx for m in moved):
        print("已经是目标顺序，无需修改")
        return 0
    rest = [s for s in steps if s not in moved]
    gi = next(i for i, s in enumerate(rest) if _is_gate_connect(s))
    new_steps = rest[:gi] + moved + rest[gi:]
    for i, s in enumerate(new_steps):
        print(i, s.get("action"), json.dumps(s.get("arguments", {}), ensure_ascii=False)[:110])
    if dry:
        print("DRY-RUN")
        return 0
    t["steps"] = new_steps
    p.write_text(json.dumps(t, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SAVED", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

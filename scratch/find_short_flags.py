"""定位电源/地符号层面的短接：旗子落在别的网的线上，或两个不同网的旗子同点。

导线图元层的 net 名不会被改写（find_short 显示 0 处接触），
但网表是按"符号连接点 + 导线"求连通分量的 —— 所以 VBATS 被 GND 吞掉，
只可能是某个 VBATS 旗子压在 GND 线上，或两个旗子同点。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = sys.argv[1]

CODE = """
const out = { flags: [], wires: [] };
const all = await eda.sch_PrimitiveComponent.getAll();
for (const c of all || []) {
  const t = String(c.getState_ComponentType ? c.getState_ComponentType() : '');
  if (/flag|Flag|power|Power|ground|Ground|netport|NetPort/.test(t)) {
    out.flags.push({
      pid: c.getState_PrimitiveId(), type: t,
      net: c.getState_Net ? c.getState_Net() : null,
      x: c.getState_X ? c.getState_X() : null,
      y: c.getState_Y ? c.getState_Y() : null,
      rot: c.getState_Rotation ? c.getState_Rotation() : null,
    });
  }
}
const ws = await eda.sch_PrimitiveWire.getAll();
for (const w of ws || []) out.wires.push({ net: w.getState_Net(), line: w.getState_Line() });
return out;
"""


def main() -> int:
    res = executor.invoke(SID, CODE, timeout_ms=60000)
    v = res.get("value") or {}
    flags, wires = v.get("flags") or [], v.get("wires") or []
    print(f"旗子 {len(flags)} 个，导线 {len(wires)} 个")
    for f in flags:
        print(f"  {str(f.get('net')):>8} @({f.get('x')},{f.get('y')}) type={f.get('type')}")

    segs = []
    for w in wires:
        flat = []
        for seg in w.get("line") or []:
            if isinstance(seg, (list, tuple)):
                flat.extend(float(x) for x in seg)
            else:
                flat.append(float(seg))
        for i in range(0, len(flat) - 3, 4):
            segs.append(((w.get("net") or "").strip(), (flat[i], flat[i + 1]), (flat[i + 2], flat[i + 3])))

    def on_seg(pt, a, b):
        if abs(a[0] - b[0]) <= 0.5:
            if abs(pt[0] - a[0]) > 2:
                return False
            lo, hi = sorted((a[1], b[1]))
            return lo - 2 <= pt[1] <= hi + 2
        if abs(a[1] - b[1]) <= 0.5:
            if abs(pt[1] - a[1]) > 2:
                return False
            lo, hi = sorted((a[0], b[0]))
            return lo - 2 <= pt[0] <= hi + 2
        return False

    print("\n旗子 vs 异网导线：")
    bad = 0
    for f in flags:
        pt = (float(f.get("x")), float(f.get("y")))
        fnet = (f.get("net") or "").strip()
        for net, a, b in segs:
            if net == fnet:
                continue
            if on_seg(pt, a, b):
                bad += 1
                print(f"  !! {fnet} 旗 @{pt} 压在 {net} 导线 {a}->{b}")

    print("\n旗子 vs 旗子（不同网同点/近点）：")
    for i, f1 in enumerate(flags):
        for f2 in flags[i + 1:]:
            if (f1.get("net") or "") == (f2.get("net") or ""):
                continue
            d = max(abs(float(f1["x"]) - float(f2["x"])), abs(float(f1["y"]) - float(f2["y"])))
            if d <= 2:
                bad += 1
                print(f"  !! {f1.get('net')}@({f1.get('x')},{f1.get('y')}) 与 "
                      f"{f2.get('net')}@({f2.get('x')},{f2.get('y')}) 同点")
    print(f"\n合计可疑 {bad} 处")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

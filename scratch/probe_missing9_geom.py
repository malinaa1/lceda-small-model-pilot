"""只读探针：查 v3 题包里 9 个缺 pin_table 的 LCSC 料号在系统库里的真实符号脚位几何。

复用 probe_new_symbols.py 的办法：eda.lib_Device.searchByProperties(supplierId) +
eda.lib_Symbol.getGeometry(symbolUuid, libraryUuid) —— 只查库，不往画布摆器件、不保存任何东西。

用法：
  python scratch/probe_missing9_geom.py [--sid <桌面会话id>]
默认取存活的非 headless（已登录）桌面会话。
产物：data/probed_missing9_pins.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

# (lcsc, 题包里的说明, 题包声明的脚数)
PARTS = [
    ("C2049766", "STM32F405 最小系统（简化符号）", 8),
    ("C22437", "继电器线圈 5V SRD-05", 2),
    ("C25137", "500mA 自恢复保险丝 0805", 2),
    ("C277289", "5V/3.3V 双路电源模块（简化） SOT-23-5", 4),
    ("C291128", "光耦（输入侧） DIP-4", 2),
    ("C2935737", "5V 电源入口 2P 1x2-2.54", 2),
    ("C364140", "I2C 传感器（如 TMP102） SOT-23-5", 3),
    ("C47315", "5V 输入取电/开关 SOT-23", 3),
    ("SWD3", "SWD 调试口 3P 1x3-2.54", 3),
]

JS = r"""
const a = __CLI__.args || {};
const out = {};
for (const item of a.items) {
  const [lcsc] = item;
  try {
    const devs = await eda.lib_Device.searchByProperties({supplierId: lcsc}, undefined, undefined, undefined, 3, 1);
    if (!devs || !devs.length) { out[lcsc] = {err: 'no_device'}; continue; }
    const d = devs[0];
    const symUuid = d.symbol && d.symbol.uuid;
    const sysLib = await eda.lib_LibrariesList.getSystemLibraryUuid();
    const libUuid = (d.symbol && d.symbol.libraryUuid) || sysLib;
    if (!symUuid) { out[lcsc] = {err: 'no_symbol_uuid', devName: d.name}; continue; }
    const p = eda.lib_Symbol.getGeometry(symUuid, libUuid);
    const to = new Promise(res => setTimeout(() => res({__timeout: true}), 8000));
    const g = await Promise.race([Promise.resolve(p), to]);
    if (!g || g.__timeout || !Array.isArray(g.pins)) {
      out[lcsc] = {err: 'geometry_failed_or_timeout', devName: d.name};
      continue;
    }
    const pins = g.pins.map(x => ({pinNumber: String(x.pinNumber), pinName: x.pinName, x: x.x, y: x.y, side: x.side}));
    out[lcsc] = {devName: d.name, symUuid, pins};
  } catch (e) {
    out[lcsc] = {err: String(e).slice(0, 200)};
  }
}
return out;
"""


def pick_sid(override: str | None) -> str:
    if override:
        return override
    sessions = executor.list_sessions().get("value", [])
    for s in sessions:
        if s.get("status") == "alive" and not s.get("headless"):
            return s["sessionId"]
    raise SystemExit("没有存活的桌面会话，请传 --sid")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sid", default=None)
    ap.add_argument("--out", default=str(ROOT / "data/probed_missing9_pins.json"))
    args = ap.parse_args()
    sid = pick_sid(args.sid)
    print(f"probe sid = {sid}", flush=True)
    res = executor.invoke(sid, JS, {"items": [[p[0]] for p in PARTS]}, timeout_ms=90000)
    if not res.get("ok"):
        raise SystemExit(f"invoke failed: {res}")
    raw = res["value"]
    result = {}
    for lcsc, label, exp_n in PARTS:
        r = raw.get(lcsc) or {}
        pins = r.get("pins") or []
        kf = lambda k: (0, int(k)) if k.isdigit() else (1, k)
        offs = {p["pinNumber"]: (int(p["x"]), int(p["y"])) for p in pins}
        offs_s = {k: offs[k] for k in sorted(offs, key=kf)}
        names = {p["pinNumber"]: p.get("pinName") for p in pins}
        sides = {p["pinNumber"]: p.get("side") for p in pins}
        distinct = len(set(offs_s.values())) == len(offs_s) and any(v != (0, 0) for v in offs_s.values())
        result[lcsc] = {
            "label": label, "dev_name": r.get("devName"), "err": r.get("err"),
            "expected_count": exp_n, "found_count": len(offs_s),
            "count_ok": distinct and len(offs_s) == exp_n,
            "pin_names": names, "sides": sides, "offsets": offs_s,
        }
        print(f"{lcsc} ({label}) dev={r.get('devName')} err={r.get('err')} n={len(offs_s)}/{exp_n} count_ok={result[lcsc]['count_ok']}")
        for k in sorted(offs_s, key=kf):
            print(f"   {k}: off={offs_s[k]} side={sides.get(k)} name={names.get(k)}")
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved:", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

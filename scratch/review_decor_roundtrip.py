"""图面目检回路：画一块模板 + decor → 用 EDA 自带 getPngFile 导出 PNG → 清板后确认 decor 归零。

用法: python scratch/review_decor_roundtrip.py [tid] [--sid SID] [--out scratch/_review_decor.png]
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

import build_traj_v2 as v2mod  # noqa: E402
import build_draw_traj as bdt  # noqa: E402
from actions import executor  # noqa: E402
from template import binder  # noqa: E402

SID = "687c8d19-2cb3-4928-b63e-1cf61959ca6c"

_PNG_JS = r"""
const a = __CLI__.args || {};
const f = await eda.sch_ManufactureData.getPngFile(a.name || "review", { width: a.width || 1600 });
const buf = await f.arrayBuffer();
const u8 = new Uint8Array(buf);
let s = "";
const chunk = 0x8000;
for (let i = 0; i < u8.length; i += chunk) {
  s += String.fromCharCode.apply(null, u8.subarray(i, i + chunk));
}
return { b64: btoa(s), bytes: u8.length };
"""


def export_png(sid: str, out_path: Path, width: int = 1600) -> int:
    res = executor.invoke(sid, _PNG_JS, {"width": width}, timeout_ms=60000)
    if not res.get("ok"):
        print("[png] FAIL", str(res.get("error"))[:200])
        return 0
    val = res.get("value") or {}
    raw = base64.b64decode(val.get("b64") or "")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(raw)
    print(f"[png] {out_path} bytes={len(raw)}")
    return len(raw)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tid", nargs="?", default="resistor_divider_rc")
    ap.add_argument("--sid", default=SID)
    ap.add_argument("--out", default=str(ROOT / "scratch" / "_review_decor.png"))
    args = ap.parse_args(argv)
    sid = args.sid
    tid = args.tid
    print("clean1:", v2mod.clean_board(sid))
    t = json.loads((bdt.LIB / f"{tid}.json").read_text(encoding="utf-8"))
    plan = binder.bind(tid, template=t)
    fails = []
    for a in list(plan["places"]) + list(plan["steps"]):
        r = executor.execute_action(a["action"], a.get("arguments", {}), sid)
        if not r.get("ok"):
            fails.append((a["action"], str((r.get("error") or {}).get("message", ""))[:100]))
    print("steps_failed:", fails)
    spec = bdt.decor_spec(t, plan)
    d = executor.invoke(sid, bdt._DECOR_JS, spec, timeout_ms=30000)
    print("decor:", d.get("ok"), json.dumps(d.get("value"), ensure_ascii=False)[:160])
    print("decor_counts after draw:", v2mod.decor_counts(sid))
    export_png(sid, Path(args.out))
    print("clean2:", v2mod.clean_board(sid))
    print("decor_counts after clean:", v2mod.decor_counts(sid))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

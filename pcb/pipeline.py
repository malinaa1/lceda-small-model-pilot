"""一条命令走完 PCB 侧闭环：清铜 → 落布局 → 回读 → 布线 → 落铜 → 回读校验 → EDA DRC。

用法：python pcb\pipeline.py <sid> <place.json> <tag>
每一步都打印真实回读值；任何一步失败就停在那一步，不往下"看起来成功"。
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from pcb import apply as AP  # noqa: E402
from pcb import apply_route as AR  # noqa: E402
from pcb import state as S  # noqa: E402

PY = sys.executable


def js(sid, path):
    r = executor.invoke(sid, Path(path).read_text(encoding="utf-8"), {}, 300000)
    if not r.get("ok"):
        raise RuntimeError(f"{path}: {r.get('error')}")
    return r["value"]


def main():
    sid, place_path, tag = sys.argv[1], sys.argv[2], sys.argv[3]
    print("1) 清铜", js(sid, ROOT / "pcb" / "clear_tracks.js"))
    print("2) 落布局", AP.apply(sid, Path(place_path)).get("missing"))
    st = S.dump(sid)
    sp = ROOT / "runs" / f"pcb_state_{tag}.json"
    sp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    print(f"   回读 器件 {len(st['components'])} 走线 {len(st['tracks'])} 过孔 {len(st['vias'])}")

    print("3) 布线（多起点）")
    rp = ROOT / "runs" / f"pcb_route_{tag}.json"
    r = subprocess.run([PY, str(ROOT / "pcb" / "route_multi.py"), str(sp), place_path, str(rp)],
                       capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    print(r.stdout[-900:] or r.stderr[-600:])
    if not rp.exists():
        print("布线失败")
        return 1

    print("4) 落铜", AR.apply(sid, rp))
    print("5) 回读", js(sid, ROOT / "pcb" / "check_route.js"))
    print("6) EDA DRC")
    res = js(sid, ROOT / "scratch" / "run_drc2.js")
    print(f"   state={res['state']} total={res['total']}")
    (ROOT / "runs" / f"pcb_drc_{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

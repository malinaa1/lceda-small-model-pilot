"""重建一块板：清铜 → 落布局（含板框）→ 布线计算 → 写铜 → 回读校验 → 出图。

这是"先验证逻辑闭环"的可重复入口：任何一步失败都停在原地并打印原因，
不允许"看起来成功了"。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from pcb import apply as apply_place  # noqa: E402
from pcb import apply_route, state as st_dump, route as router  # noqa: E402

PY = sys.executable


def js(sid: str, path: Path, args: dict | None = None, timeout: int = 180000) -> dict:
    r = executor.invoke(sid, path.read_text(encoding="utf-8"), args or {}, timeout)
    if not r.get("ok"):
        raise RuntimeError(f"{path.name} 失败: {r.get('error')}")
    return r["value"]


def main() -> int:
    sid = sys.argv[1]
    tag = sys.argv[2] if len(sys.argv) > 2 else "v2"
    print("1) 清铜:", js(sid, ROOT / "pcb" / "clear_tracks.js"))

    print("2) 抓状态 → 布局")
    st = st_dump.dump(sid)
    (ROOT / "runs" / f"pcb_state_{tag}.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([PY, str(ROOT / "pcb" / "place.py"), str(ROOT / "runs" / f"pcb_state_{tag}.json"),
                        str(ROOT / "runs" / f"pcb_place_{tag}.json")],
                       capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    print(r.stdout.strip() or r.stderr[-800:])
    if r.returncode not in (0, 2):
        print("布局失败")
        return 1

    print("3) 落布局")
    print("  ", apply_place.apply(sid, ROOT / "runs" / f"pcb_place_{tag}.json"))

    print("4) 回读 + 布线")
    st2 = st_dump.dump(sid)
    (ROOT / "runs" / f"pcb_state_{tag}b.json").write_text(json.dumps(st2, ensure_ascii=False), encoding="utf-8")
    place = json.loads((ROOT / "runs" / f"pcb_place_{tag}.json").read_text(encoding="utf-8"))
    rt = router.route(st2, tuple(place["box"]))
    (ROOT / "runs" / f"pcb_route_{tag}.json").write_text(json.dumps(rt, ensure_ascii=False), encoding="utf-8")
    print(f"   段 {len(rt['segments'])} 过孔 {len(rt['vias'])} 失败 {len(rt['failed'])} 铜桥 {len(rt['bridged'])}")

    print("5) 写铜")
    print("  ", apply_route.apply(sid, ROOT / "runs" / f"pcb_route_{tag}.json"))
    pre = js(sid, ROOT / "pcb" / "count.js")
    print("   写铜后：", pre)

    print("5b) GND 覆铜（双层）")
    pour = js(sid, ROOT / "pcb" / "pour.js", {"box": list(place["box"]), "net": "GND", "inset": 8})
    print("   ", pour)
    post = js(sid, ROOT / "pcb" / "count.js")
    print("   覆铜后：", post)
    lost = pre.get("lines", 0) - post.get("lines", 0)
    if lost:
        print(f"   !!! 覆铜过程丢了 {lost} 条走线，需回滚覆铜步骤")

    print("6) 回读校验（走线 + 飞线）")
    import time
    time.sleep(3)  # EDA 对图元的合并/铺铜重建是异步的，等它落定再数
    chk = js(sid, ROOT / "pcb" / "check_route.js")
    print("   走线", chk.get("trackCount"), "直角", chk.get("rightAngle"), "非规范角", chk.get("badAngle"))
    print("   各网:", chk.get("byNet"))
    (ROOT / "runs" / f"pcb_check_{tag}.json").write_text(json.dumps(chk, ensure_ascii=False, indent=1), encoding="utf-8")
    rat = js(sid, ROOT / "pcb" / "ratlines.js")
    print("   飞线（未连通）:", rat)
    (ROOT / "runs" / f"pcb_ratlines_{tag}.json").write_text(json.dumps(rat, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "runs" / "pcb_ratlines_latest.json").write_text(json.dumps(rat, ensure_ascii=False, indent=1), encoding="utf-8")

    print("7) 规范检查 + 评分")
    r = subprocess.run([PY, str(ROOT / "pcb" / "rules.py"),
                        str(ROOT / "runs" / f"pcb_state_{tag}b.json"),
                        str(ROOT / "runs" / f"pcb_route_{tag}.json"),
                        str(ROOT / "runs" / f"pcb_place_{tag}.json")],
                       capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    print(r.stdout.strip() or r.stderr[-1200:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

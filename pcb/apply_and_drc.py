"""把已有的 route json 落到板上 → 保存 → 回读 → 跑 EDA 权威 DRC（不重跑布线/布局）。

用法：python pcb\\apply_and_drc.py <sid> runs\\pcb_route_x.json <tag>

为什么每一步都要 save：不 save 的话文档一重载就回云端旧版，量出来的 DRC 全是别人那版。
为什么先认人：铜量和段数对不上就说明这块板不是我们上一秒看到的那块板，直接停，不硬往下跑。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from pcb import apply_route as AR  # noqa: E402
from pcb import state as S  # noqa: E402


def js(sid, path, timeout=600000):
    r = executor.invoke(sid, Path(path).read_text(encoding="utf-8"), {}, timeout)
    if not r.get("ok"):
        raise RuntimeError(f"{Path(path).name}: {r.get('error')}")
    return r["value"]


def main():
    sid, route_path, tag = sys.argv[1], sys.argv[2], sys.argv[3]
    rt = json.loads(Path(route_path).read_text(encoding="utf-8"))
    print("0) 认人", js(sid, ROOT / "scratch" / "whoami.js")["lines"], "条现铜")
    print("1) 清铜", js(sid, ROOT / "pcb" / "clear_tracks.js"))
    print("2) 落铜", AR.apply(sid, Path(route_path)))
    print("3) 保存", js(sid, ROOT / "pcb" / "save.js"))
    chk = js(sid, ROOT / "pcb" / "check_route.js")
    print("4) 回读", chk)
    if abs(chk["trackCount"] - len(rt["segments"])) > 6:
        print(f"!! 板上 {chk['trackCount']} 条 ≠ route {len(rt['segments'])} 条：可能被别人改了，停止")
        return 1
    st = S.dump(sid)
    (ROOT / "runs" / f"pcb_state_{tag}.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    print("5) EDA DRC")
    res = js(sid, ROOT / "scratch" / "drc_full.js")
    (ROOT / "runs" / f"pcb_drc_{tag}_full.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"   state={res['state']} total={res['total']}")
    for k, n in sorted(res["by"].items(), key=lambda kv: -kv[1]):
        print(f"     {n:>4}  {k}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

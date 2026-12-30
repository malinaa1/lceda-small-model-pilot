"""把已有的 route json 落到板上并跑 EDA 权威 DRC（不重跑布线/布局）。

用法：python pcb\apply_and_drc.py <sid> runs\pcb_route_v11.json <tag>
和 pipeline.py 的区别：pipeline 每次都从头清铜+重布，本脚本只做"落铜 → 回读 → DRC"，
用于对同一条 route 反复校准、或者只想验证一次改动效果。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from pcb import apply_route as AR  # noqa: E402
from pcb import state as S  # noqa: E402


def js(sid, path):
    r = executor.invoke(sid, Path(path).read_text(encoding="utf-8"), {}, 600000)
    if not r.get("ok"):
        raise RuntimeError(f"{path}: {r.get('error')}")
    return r["value"]


def main():
    sid, route_path, tag = sys.argv[1], sys.argv[2], sys.argv[3]
    print("1) 清铜", js(sid, ROOT / "pcb" / "clear_tracks.js"))
    print("2) 落铜", AR.apply(sid, Path(route_path)))
    print("3) 回读", js(sid, ROOT / "pcb" / "check_route.js"))
    st = S.dump(sid)
    (ROOT / "runs" / f"pcb_state_{tag}.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    print("4) EDA DRC")
    res = js(sid, ROOT / "scratch" / "run_drc2.js")
    print(f"   state={res['state']} total={res['total']}")
    (ROOT / "runs" / f"pcb_drc_{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

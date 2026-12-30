"""空闲观测：我们什么都不做，只每 20 秒取一次快照，看板子会不会自己变。

判断"有没有第二个写者"（别的会话/别的自动化/GUI 里的人）唯一可靠的办法就是：
我这边停手，如果内容还在变，那就不是我的 bug。
"""

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402


def snap(sid):
    r = executor.invoke(sid, (ROOT / "scratch" / "snapshot.js").read_text(encoding="utf-8"), {}, 300000)
    v = r.get("value") or {}
    return {
        "lines": v.get("lines"), "vias": v.get("vias"), "byLayer": v.get("byLayer"),
        "outline": v.get("outline"), "drc": v.get("drc"), "refs": v.get("refs"),
    }


def main():
    sid = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    prev = None
    for k in range(n):
        s = snap(sid)
        sig = (s["lines"], s["vias"], str(s["outline"]), str(s["drc"]), hash(str(s["refs"])))
        print(f"[{k}] lines={s['lines']} vias={s['vias']} drc={s['drc']} outline={s['outline']} "
              f"{'CHANGED' if prev is not None and sig != prev else 'same'}")
        if prev is not None and sig != prev:
            (ROOT / "runs" / "pcb_idle_drift.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        prev = sig
        if k + 1 < n:
            time.sleep(20)


if __name__ == "__main__":
    main()

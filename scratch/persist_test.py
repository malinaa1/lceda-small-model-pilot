"""持久化实验：落铜 → 保存 → 立刻回读 → 等 15 秒 → 再回读，看文档会不会被"回滚"。

背景：同一块板连续几次调用之间的铜量在 349 / 375 / 0 之间跳，DRC 总数在 74 / 190 / 69 之间跳。
必须先分清是"我们写失败了"还是"文档被外部重新加载"，否则后面所有结论都是假的。
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402


def js(sid, path, args=None, timeout=600000):
    r = executor.invoke(sid, Path(path).read_text(encoding="utf-8"), args or {}, timeout)
    return r


def counts(sid):
    r = js(sid, ROOT / "pcb" / "probe_counts.js")
    v = r.get("value") or {}
    return {"ok": r.get("ok"), "lines": v.get("lines"), "vias": v.get("vias")}


def main():
    sid = sys.argv[1]
    print("t0          ", counts(sid))
    r = js(sid, ROOT / "pcb" / "save.js")
    print("save ret    ", json.dumps(r.get("value"), ensure_ascii=False)[:300], r.get("error"))
    print("t0+save     ", counts(sid))
    time.sleep(15)
    print("t0+15s      ", counts(sid))
    time.sleep(15)
    print("t0+30s      ", counts(sid))


if __name__ == "__main__":
    main()

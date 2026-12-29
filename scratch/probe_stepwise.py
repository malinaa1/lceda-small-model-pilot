"""逐步执行一条轨迹并每步回读网表，定位「从哪一步开始网络被污染」。
不加载模型，只用 executor，内存占用极低。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import model_eval as me  # noqa: E402
from actions import executor  # noqa: E402

sid = sys.argv[1]
run_json = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("runs/l2_staged_02b.json")
data = json.loads(run_json.read_text(encoding="utf-8"))

stage1 = [t for t in data["stages"][0]["trace"] if t.get("args")]
stage2 = [t for t in data["stages"][1]["trace"] if t.get("args")]

me.prepare(sid, None)


def brief(pins):
    nets = {}
    for p, n in pins.items():
        nets.setdefault(n or "<none>", []).append(p)
    return "; ".join(f"{k}:{len(v)}" for k, v in sorted(nets.items()))


print("STEP 0 清板后:", brief(me._netlist_pins(sid)))
for i, t in enumerate(stage1, 1):
    executor.execute_action(t["action"], t["args"], sid)
print(f"STEP place x{len(stage1)} 后:", brief(me._netlist_pins(sid)))

prev = None
for i, t in enumerate(stage2, 1):
    res = executor.execute_action(t["action"], t["args"], sid)
    pins = me._netlist_pins(sid)
    cur = brief(pins)
    a = t["args"]
    tag = f"{a.get('a_designator')}.{a.get('a_pin')}->{a.get('b_designator')}.{a.get('b_pin')} net={a.get('net')}"
    print(f"STEP {i:02d} ok={res.get('ok')} {tag}")
    if cur != prev:
        print(f"        网表变化 => {cur}")
        prev = cur
print("\nFINAL:", json.dumps(me._netlist_pins(sid), ensure_ascii=False, sort_keys=True))

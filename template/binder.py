"""模板绑定器：把「模板 + 参数」展开成 executor 能直接吃的一串动作。

分工（这就是 PLAN_V3 §4 的 L3 执行层，模型不参与）：
    模型只输出   {"template": "single_ldo_with_indicator", "params": {"vout_net": "V5V0"}}
    本文件负责   → place_symbol × N → attach_port / connect_pins / label_pin × M
    executor 负责 真实落图，回读验收

为什么这么切：4B 在 holdout 上把 40+ 器件展开成动作序列时 schema=0、T5 直接崩
（见 eval/holdout_report.md）。而「从 8 个候选里选一个 + 填两个网络名」是它能学会的。

用法：
    python template/binder.py                 # 自测：把所有可落图模板展开一遍，核对动作数
    python template/binder.py --template single_ldo_with_indicator --params '{"vout_net":"V5V0"}'
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "template" / "library"

# 模板里会出现、但不属于"可被参数替换"的固定网络
FIXED_NETS = {"GND"}


def load_template(tid: str) -> dict:
    p = LIB / f"{tid}.json"
    if not p.exists():
        raise FileNotFoundError(f"模板不存在: {tid}（可选: {[x.stem for x in LIB.glob('*.json')]}）")
    return json.loads(p.read_text(encoding="utf-8"))


def _rename_map(template: dict, params: dict) -> dict[str, str]:
    """根据 slots 建「旧网络名 → 新网络名」映射。只改 net 类槽位，GND 永不动。"""
    m: dict[str, str] = {}
    for slot, spec in (template.get("slots") or {}).items():
        if spec.get("type") != "net":
            continue
        default = spec.get("default")
        new = params.get(slot)
        if not default or not new or new == default:
            continue
        if default in FIXED_NETS:
            continue
        m[str(default)] = str(new)
    return m


def _apply(obj, rmap: dict[str, str]):
    """递归替换字符串。只换完全相等的字符串，不做子串替换（避免 V3V3 误伤 V3V33）。

    注意 dict 的 **key 也要替换**：nets 是 {网络名: [引脚]}，网络名在 key 上。
    首版只换 value，导致 steps 改成了 V5V0 而期望网表的 key 还是 V3V3，
    落图后回读必然对不上（自检抓到）。
    """
    if isinstance(obj, str):
        return rmap.get(obj, obj)
    if isinstance(obj, list):
        return [_apply(x, rmap) for x in obj]
    if isinstance(obj, dict):
        return {
            (rmap.get(k, k) if isinstance(k, str) else k): _apply(v, rmap)
            for k, v in obj.items()
        }
    return obj


def bind(tid: str, params: dict | None = None, template: dict | None = None) -> dict:
    """把模板展开成可执行计划。返回 {places, steps, nets, template_id, renamed}。"""
    params = params or {}
    t = template or load_template(tid)
    rmap = _rename_map(t, params)

    lcsc_of = {b["designator"]: b["lcsc"] for b in t["bom"]}

    places: list[dict] = []
    for p in t["place"]:
        des = p["designator"]
        if des not in lcsc_of:
            raise ValueError(f"place 里的位号 {des} 在 bom 中不存在")
        places.append({
            "action": "place_symbol",
            "arguments": {
                "lcsc": lcsc_of[des],
                "designator": des,
                "x": p["x"],
                "y": p["y"],
                "rotation": p.get("rotation", 0),
            },
        })

    steps = _apply(t["steps"], rmap)
    nets = _apply(t["nets"], rmap)

    return {
        "template_id": t["id"],
        "renamed": rmap,
        "places": places,
        "steps": steps,
        "nets": nets,
        "expected_pins": sum(len(v) for v in nets.values()),
    }


def plan_to_actions(plan: dict) -> list[dict]:
    """展开成 executor 顺序执行的动作数组：[清板由调用方负责] place × N → steps × M。"""
    return [*plan["places"], *plan["steps"]]


def check_selfconsistency(tid: str) -> list[str]:
    """静态自检：网表里的每个 位号.脚 都要在 bom 里，steps 引用的位号也要在 bom 里。"""
    t = load_template(tid)
    issues: list[str] = []
    des = {b["designator"] for b in t["bom"]}

    for net, pins in t["nets"].items():
        for pin in pins:
            d = pin.split(".")[0]
            if d not in des:
                issues.append(f"nets[{net}] 引用不存在的位号 {d}")

    for s in t["steps"]:
        a = s.get("arguments", {})
        for key in ("designator", "a_designator", "b_designator"):
            if key in a and a[key] not in des:
                issues.append(f"steps {s['action']} 引用不存在的位号 {a[key]}")

    place_des = {p["designator"] for p in t["place"]}
    if place_des != des:
        issues.append(f"place 位号 {sorted(place_des)} 与 bom 位号 {sorted(des)} 不一致")

    return issues


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", default=None)
    ap.add_argument("--params", default="{}")
    args = ap.parse_args()

    if args.template:
        plan = bind(args.template, json.loads(args.params))
        print(json.dumps(plan, ensure_ascii=False, indent=2)[:2000])
        return 0

    print("=== 全库自检 + 展开 ===\n", flush=True)
    bad = 0
    for p in sorted(LIB.glob("*.json")):
        tid = p.stem
        issues = check_selfconsistency(tid)
        t = json.loads(p.read_text(encoding="utf-8"))
        placeable = t.get("verified", {}).get("placeable", None)
        if issues:
            bad += 1
            print(f"✗ {tid:<30} 自检失败:", flush=True)
            for i in issues[:4]:
                print(f"     {i}", flush=True)
            continue
        plan = bind(tid)
        acts = plan_to_actions(plan)
        n_place = len(plan["places"])
        n_step = len(plan["steps"])
        mark = "✅" if placeable else "⚠️ "
        print(f"{mark} {tid:<30} place {n_place:>2} + steps {n_step:>2} = {len(acts):>3} 动作  "
              f"{len(plan['nets'])} 网 {plan['expected_pins']} 脚", flush=True)

    # 参数替换验证：故意把 V3V3 改名，看是否只改网络不动结构
    print("\n=== 参数替换验证（single_ldo：vout_net V3V3 → V5V0）===", flush=True)
    try:
        plan = bind("single_ldo_with_indicator", {"vout_net": "V5V0"})
        print(f"renamed: {plan['renamed']}", flush=True)
        print(f"nets keys: {list(plan['nets'])}", flush=True)
        leaked = [s for s in plan["steps"] if "V3V3" in json.dumps(s, ensure_ascii=False)]
        print(f"残留 V3V3 的 step 数: {len(leaked)}（应为 0）", flush=True)
        if leaked:
            bad += 1
            print(f"  残留: {json.dumps(leaked[:2], ensure_ascii=False)}", flush=True)
    except Exception as exc:  # noqa: BLE001
        bad += 1
        print(f"  参数替换失败: {type(exc).__name__}: {exc}", flush=True)

    print(f"\n{'全部通过' if bad == 0 else f'{bad} 个问题'}", flush=True)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

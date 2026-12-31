"""AGENT 轨迹真实闭环采集（v1）：在真实嘉立创EDA会话里执行模板动作 → 回读网表 → verifier 判定。

每条轨迹全部来自真实执行结果（executor 返回 + read_schematic_netlist 回读），不伪造观测。
用法:
    python scratch/build_traj_v1.py --sid <session_id> [--limit N]
输出:
    data/traj_v1.jsonl
    reports/traj_v1_report.md / .json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from actions import executor, schematic_verifier as sv  # noqa: E402
from eval.model_eval import prepare  # noqa: E402
from template import binder  # noqa: E402

LIB = ROOT / "template" / "library"
OUT = ROOT / "data" / "traj_v1.jsonl"
REPORT_MD = ROOT / "reports" / "traj_v1_report.md"
REPORT_JSON = ROOT / "reports" / "traj_v1_report.json"

SYS = (
    "[TASK:AGENT] 你是嘉立创EDA专业版设计助手。只输出 JSON 动作："
    '{"actions":[{"tool":"<动作名>","args":{...}}]}；动作由服务端在隔离工程执行并回读，'
    "你必须根据返回的观测继续或修正，最后用 read_schematic_netlist 回读确认网表。"
    "可用动作：place_symbol(lcsc,designator,x,y[,rotation])、attach_port(designator,pin,net_name,"
    "style=power|gnd[,offset])、connect_pins(a_designator,a_pin,b_designator,b_pin,net)、"
    "add_wire(net,points)、add_power_port(net_name,style,x,y)、search_component(query)、"
    "get_component_spec(lcsc)、read_schematic_netlist()。"
    "不确定器件引脚或外围参数时先 query get_component_spec，按手册典型应用接线。"
    "坐标单位 10mil，A4 图框 x∈[0,1170] y∈[0,825]。"
)


def variants_for(tid: str, max_var: int):
    """模板 → 若干网络改名变体（同结构、不同网络名）。"""
    t = json.loads((LIB / f"{tid}.json").read_text(encoding="utf-8"))
    n_steps = len(t["steps"])
    if n_steps >= 30:
        max_var = 1
    elif n_steps >= 20:
        max_var = min(max_var, 2)
    elif n_steps >= 12:
        max_var = min(max_var, 3)
    out = []
    for i in range(max_var):
        t2 = json.loads(json.dumps(t, ensure_ascii=False))
        renamed = {}
        if i > 0:
            rmap = {}
            for k in t2["nets"]:
                if k == "GND":
                    continue
                rmap[k] = f"{k}_{i}"
            renamed = rmap
            t2 = binder._apply(t2, rmap) if hasattr(binder, "_apply") else t2
        out.append((f"{tid}#v{i}", tid, t2, renamed))
    return out


def _obs_text(tool: str, res: dict) -> str:
    short = {"tool": tool, "ok": bool(res.get("ok"))}
    if not res.get("ok"):
        err = res.get("error") or {}
        short["error"] = str(err.get("message") or err)[:160]
    else:
        v = res.get("value")
        if isinstance(v, dict) and "items" in v:
            short["count"] = v.get("count", len(v["items"]))
        elif isinstance(v, (str, int, float, bool)) or v is None:
            short["value"] = v
    return json.dumps(short, ensure_ascii=False)


def _read_nets(sid: str):
    snap = sv.snapshot_schematic(sid)
    pins = sv._netlist_pins(snap["netlist"])
    return {(p["designator"], str(p["pinNumber"])): p["net"] for p in pins if p.get("net")}


def _clean_state(sid: str):
    comps = executor.execute_action("get_schematic_components", {}, sid).get("value") or {}
    wires = executor.execute_action("get_schematic_wires", {}, sid).get("value") or {}
    pins = sv._netlist_pins(sv.snapshot_schematic(sid)["netlist"])
    pinned = [p for p in pins if p.get("net")]
    return (comps.get("count", 99) <= 1 and wires.get("count", 99) == 0 and len(pinned) == 0,
            {"comps": comps.get("count"), "wires": wires.get("count"), "pins_with_net": len(pinned)})


def run_one(sid: str, tid: str, t: dict, renamed: dict, variant_id: str):
    clean_ok, detail = False, {}
    for _ in range(3):
        prepare(sid, None)
        clean_ok, detail = _clean_state(sid)
        if clean_ok:
            break
    if not clean_ok:
        # 起点不干净宁可不出样本，避免把上一条的残网混进本条造成假短路样本
        raise RuntimeError(f"清板后仍不干净 {detail}")
    plan = binder.bind(tid, template=t)
    places = plan["places"]
    steps = plan["steps"]
    expected = {}
    for net, pins in plan["nets"].items():
        for pin in pins:
            d, p = pin.split(".", 1)
            expected[(d, p)] = net

    msgs = [{"role": "system", "content": SYS}]
    instr = f"在嘉立创EDA专业版里搭建「{t['name']}」电路：{t['summary']}"
    if renamed:
        instr += " 网络名按这个来：" + "、".join(f"{k}→{v}" for k, v in renamed.items()) + "。"
    instr += " 搭完回读网表确认每个引脚都归到正确网络。"
    msgs.append({"role": "user", "content": instr})

    errors = []
    failed_actions = []
    turns = 0
    t0 = time.time()

    def do_turn(actions: list[dict]):
        nonlocal turns
        turns += 1
        msgs.append({"role": "assistant", "content": json.dumps({"actions": actions}, ensure_ascii=False)})
        obs = []
        for a in actions:
            res = executor.execute_action(a["tool"], a.get("args", {}), sid)
            obs.append(_obs_text(a["tool"], res))
            if not res.get("ok"):
                failed_actions.append({"action": a["tool"], "args": a.get("args", {}),
                                       "error": (res.get("error") or {}).get("message")})
        msgs.append({"role": "tool", "content": "[" + ",".join(obs) + "]"})
        return obs

    # 分块执行：每轮最多 5 个动作，单条轨迹 ≤15 步
    CH = 5
    for chunk in (places[i:i + CH] for i in range(0, len(places), CH)):
        do_turn([{"tool": c["action"], "args": c["arguments"]} for c in chunk])
    for chunk in (steps[i:i + CH] for i in range(0, len(steps), CH)):
        do_turn([{"tool": c["action"], "args": c["arguments"]} for c in chunk])

    # 回读
    turns += 1
    msgs.append({"role": "assistant", "content": json.dumps({"actions": [{"tool": "read_schematic_netlist", "args": {}}]})})
    actual = _read_nets(sid)
    desig = {d for d, _ in expected}
    act_known = {k: v for k, v in actual.items() if k[0] in desig}
    missing = [f"{d}.{p}:{n}≠{act_known.get((d, p))}" for (d, p), n in expected.items() if act_known.get((d, p)) != n]
    extra = [f"{d}.{p}:{n}" for (d, p), n in act_known.items() if (d, p) not in expected]
    ok = not missing and not extra and not failed_actions
    if not ok:
        errors += [f"missing:{m}" for m in missing[:5]] + [f"extra:{e}" for e in extra[:5]]
    msgs.append({"role": "tool", "content": json.dumps({"ok": True, "pins": len(act_known), "netlist_units": len(plan["nets"])}, ensure_ascii=False)})
    final = {"netlist_ok": ok, "behavior": "generate"}
    msgs.append({"role": "assistant", "content": "FINAL: " + json.dumps(final, ensure_ascii=False)})

    rec = {
        "task_type": "AGENT", "id": f"traj#{variant_id}", "board_uuid": None,
        "split": "val" if int(hashlib.sha1(variant_id.encode()).hexdigest()[:8], 16) % 10 == 0 else "train",
        "images": [], "messages": msgs, "loss_mask": "assistant_only",
        "meta": {"sub": "eda_closed_loop", "template": tid, "variant": variant_id,
                 "renamed_nets": renamed, "turns": turns, "turns_with_final": turns + 1,
                 "expected_pins": len(expected), "readback_pins": len(act_known),
                 "passed": ok, "errors": errors[:8], "failed_actions": failed_actions[:5],
                 "verifier": "netlist_readback_v1", "seconds": round(time.time() - t0, 1)},
    }
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sid", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-var", type=int, default=6)
    args = ap.parse_args()
    if not args.sid:
        alive = [s for s in executor.list_sessions().get("value", []) if s.get("status") == "alive" and not s.get("headless")]
        if not alive:
            raise SystemExit("没有存活的桌面会话，请传 --sid")
        args.sid = alive[0]["sessionId"]

    tids = []
    for p in sorted(LIB.glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        if (t.get("verified") or {}).get("placeable"):
            tids.append(p.stem)

    tasks = []
    for tid in tids:
        tasks += variants_for(tid, args.max_var)
    # 小模板先跑：快速产出 + 早暴露动作层问题
    tasks.sort(key=lambda x: len(x[2].get("place", [])) + len(x[2].get("steps", [])))
    if args.limit:
        tasks = tasks[: args.limit]

    recs = []
    t0 = time.time()
    with open(OUT, "w", encoding="utf-8") as f:
        for vid, tid, t, renamed in tasks:
            print(f"[{len(recs)+1}/{len(tasks)}] {vid} ...", flush=True)
            try:
                rec = run_one(args.sid, tid, t, renamed, vid)
            except Exception as exc:  # noqa: BLE001
                print(f"  EXC {type(exc).__name__}: {exc}", flush=True)
                continue
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            recs.append(rec)
            print(f"  passed={rec['meta']['passed']} pins={rec['meta']['readback_pins']}/{rec['meta']['expected_pins']} "
                  f"turns={rec['meta']['turns']} {rec['meta']['seconds']}s err={rec['meta']['errors'][:2]}", flush=True)

    passed = sum(1 for r in recs if r["meta"]["passed"])
    stat = {
        "total": len(recs), "passed": passed, "failed": len(recs) - passed,
        "pass_rate": round(passed / len(recs), 3) if recs else 0,
        "train": sum(1 for r in recs if r["split"] == "train"),
        "val": sum(1 for r in recs if r["split"] == "val"),
        "by_template": {}, "turns": {}, "seconds": round(time.time() - t0, 1),
    }
    for r in recs:
        k = r["meta"]["template"]
        d = stat["by_template"].setdefault(k, {"total": 0, "passed": 0})
        d["total"] += 1
        d["passed"] += int(r["meta"]["passed"])
        stat["turns"][str(r["meta"]["turns"])] = stat["turns"].get(str(r["meta"]["turns"]), 0) + 1
    REPORT_JSON.write_text(json.dumps(stat, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# AGENT 轨迹采集报告（traj_v1）", "",
          f"- 总数 {stat['total']}，verifier 通过 {stat['passed']}（{stat['pass_rate']*100:.1f}%），"
          f"train {stat['train']} / val {stat['val']}，总耗时 {stat['seconds']}s",
          f"- 步数分布（动作轮次）：{stat['turns']}", "",
          "| 模板 | 条数 | 通过 |", "|---|---|---|"]
    for k, v in stat["by_template"].items():
        md.append(f"| {k} | {v['total']} | {v['passed']} |")
    fails = [r for r in recs if not r["meta"]["passed"]]
    if fails:
        md += ["", "## 失败明细", ""]
        for r in fails[:15]:
            md.append(f"- {r['id']}: {r['meta']['errors'][:3]} fa={r['meta']['failed_actions'][:2]}")
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(stat, ensure_ascii=False)[:800])


if __name__ == "__main__":
    main()

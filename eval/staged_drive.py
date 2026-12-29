"""分段驱动评测：把一条长链任务拆成「放置 → 连线 → 电源符号」三段，
每段只让模型发这一段的动作，执行后回读状态，把状态摘要喂给下一段。

用途：验证小模型在长链任务上失败的原因是「单次输出过长/后半段丢失」，
还是「根本不会」。若分段后断言通过，说明瓶颈在脚手架而不是模型能力。
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model_eval as me  # noqa: E402

ROOT = me.ROOT

STAGES = [
    (
        "place",
        "【第 1 阶段：只放置器件】本阶段只用 place_symbol 放置器件，不要发任何连接、电源符号或标签动作。",
    ),
    (
        "connect",
        "【第 2 阶段：只连线】本阶段只用 connect_pins 连接引脚（正交路径由服务端计算），"
        "不要再放置器件，也不要发 attach_port / label_pin。",
    ),
    (
        "port",
        "【第 3 阶段：只做电源符号与标签】本阶段用 attach_port 摆电源/地符号、用 label_pin 给引脚打网络标签，"
        "不要再发 place_symbol 或 connect_pins。",
    ),
]


def state_brief(sid: str) -> str:
    comps = me._sch_components(sid)
    pins = me._netlist_pins(sid)
    parts = []
    for c in comps:
        des = c.get("designator") or (c.get("props") or {}).get("Designator") or "?"
        x = c.get("x", c.get("left", "?"))
        y = c.get("y", c.get("top", "?"))
        parts.append(f"{des}@({x},{y})")
    nets: dict[str, list[str]] = {}
    for pin, net in pins.items():
        if net:
            nets.setdefault(net, []).append(pin)
    net_txt = "; ".join(f"{k}:[{','.join(sorted(v))}]" for k, v in sorted(nets.items())) or "无"
    return "已放器件：" + (", ".join(parts) or "无") + "。当前网表：" + net_txt + "。"


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("session_id")
    ap.add_argument("--task", required=True, help="l2_tasks.json 里的任务 id")
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--tasks", default=str(ROOT / "eval" / "l2_tasks.json"))
    ap.add_argument("--max-new-tokens", type=int, default=800)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    me.COMPACT = True
    tasks = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    task = next((t for t in tasks if t["id"] == args.task), None)
    if task is None:
        print(f"task not found: {args.task}")
        return 2

    sid = args.session_id
    model, processor = me.load_model(args.adapter)
    me.prepare(sid, None)

    t0 = time.time()
    stage_rows = []
    for idx, (name, head) in enumerate(STAGES, 1):
        brief = state_brief(sid)
        instruction = (
            f"总目标：{task['instruction']}\n\n"
            f"当前画布状态：{brief}\n\n"
            f"{head}\n"
            "只输出这一阶段的 JSON 动作数组，做完这一阶段就停，不要继续后面的阶段。"
        )
        text = me.generate(model, processor, instruction, args.max_new_tokens)
        actions, parse_err = me.parse_actions(text)
        issues: list[str] = []
        if actions is not None:
            for a in actions:
                issues.extend(me.validate_action(a))
        replay_info = {"trace": [], "executed": 0}
        if actions and not issues:
            replay_info = me.replay(sid, actions)
        emitted = [a.get("action") for a in (actions or []) if isinstance(a, dict)]
        stage_rows.append(
            {
                "stage": name,
                "parse": bool(actions is not None),
                "schema_ok": bool(actions is not None and not issues),
                "issues": issues[:5],
                "emitted": emitted,
                "executed": replay_info.get("executed", 0),
                "trace": replay_info.get("trace", []),
                "parse_err": parse_err,
                "raw_len": len(text),
            }
        )
        print(
            f"[stage {idx}/{len(STAGES)} {name}] parse={stage_rows[-1]['parse']} "
            f"schema_ok={stage_rows[-1]['schema_ok']} executed={stage_rows[-1]['executed']} "
            f"n={len(emitted)} {emitted}"
        )
        for t in stage_rows[-1]["trace"]:
            if t.get("error") or t.get("ok") is False:
                print(f"    !! {t.get('action')} args={json.dumps(t.get('args'), ensure_ascii=False)[:200]}")
                print(f"       error={str(t.get('error'))[:220]}")
        if stage_rows[-1]["issues"]:
            print(f"    !! schema issues: {stage_rows[-1]['issues'][:3]}")

    checks = me.evaluate_assertions(sid, task.get("assertions", []))
    gates = {c.get("status") for c in checks}
    ok = all(c.get("status") in ("pass", "warn", "skip") for c in checks)
    print("\nASSERTIONS:")
    for c in checks:
        print(f"    {c.get('name') or c.get('type')} {c.get('status')} | {str(c.get('detail'))[:140]}")
    print(f"\nOK={ok} elapsed={time.time() - t0:.1f}s")

    if args.out:
        Path(args.out).write_text(
            json.dumps(
                {"task": task["id"], "stages": stage_rows, "assertions": checks, "ok": ok},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

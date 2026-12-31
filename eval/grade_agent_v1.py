"""AGENT 闭环推理评测（真实 EDA 执行，训练/推理同提示词同消息格式）。

与 train_lceda_agent.py / build_traj_v2.py 保持一致：
  - system 用 build_traj_v2.SYS_V2；user 给设计方向 + 当前画布状态；
  - assistant 输出 {"actions":[{"tool":"...","args":{...}}]} 或 FINAL: {...}；
  - 服务端真实执行动作并把真实返回作为 role="tool" 消息回填（tool 返回格式与训练一致）；
  - 最终从 read_schematic_netlist(compact=true) 的真实网表回读 pin->net 逐脚判定。

用法：
  python eval/grade_agent_v1.py --tag base --adapter "" [--templates resistor_divider_rc,two_stage_rc_lowpass]
注意：跑评测会清板并占用桌面 EDA，运行期间不要并行其它画板任务。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from scratch.build_traj_v2 import SYS_V2, clean_board, run_actions_real  # noqa: E402
from template import binder  # noqa: E402


def load_model(base_dir: str, adapter: str | None):
    import torch
    import transformers as tf
    from transformers import AutoProcessor, BitsAndBytesConfig

    mtype = json.loads((Path(base_dir) / "config.json").read_text(encoding="utf-8")).get("model_type", "")
    cls_name = {"qwen3_vl": "Qwen3VLForConditionalGeneration", "qwen2_5_vl": "Qwen2_5_VLForConditionalGeneration"}.get(mtype)
    cls = getattr(tf, cls_name)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                               bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)
    processor = AutoProcessor.from_pretrained(base_dir, trust_remote_code=True)
    model = cls.from_pretrained(base_dir, quantization_config=quant, low_cpu_mem_usage=True,
                                device_map={"": 0}, attn_implementation="sdpa")
    if adapter:
        from peft import get_peft_model, LoraConfig
        from peft.tuners.tuners_utils import BaseTunerLayer  # noqa: F401
        from safetensors.torch import load_file
        from peft import set_peft_model_state_dict
        cfg = json.loads((Path(adapter) / "adapter_config.json").read_text(encoding="utf-8"))
        lcfg = LoraConfig(r=cfg["r"], lora_alpha=cfg["lora_alpha"],
                          target_modules=cfg["target_modules"],
                          lora_dropout=cfg.get("lora_dropout", 0.0), bias="none", task_type="CAUSAL_LM")
        model = get_peft_model(model, lcfg)
        state = load_file(str(Path(adapter) / "adapter_model.safetensors"))
        set_peft_model_state_dict(model, state)
    model.eval()
    return model, processor


def extract_actions(text: str):
    """返回 ('final', obj) 或 ('actions', list) 或 ('bad', raw)。"""
    t = text.strip()
    if t.startswith("FINAL"):
        return "final", t
    if t.startswith("```"):
        t = t.strip("`")
        if t.startswith("json"):
            t = t[4:]
    try:
        obj = json.loads(t)
        if isinstance(obj, dict) and isinstance(obj.get("actions"), list):
            return "actions", obj["actions"]
        if isinstance(obj, dict) and ("netlist_ok" in obj or "template" in obj):
            return "final", t
    except Exception:
        pass
    i, j = t.find('{"actions"'), t.rfind("}")
    if i >= 0 and j > i:
        try:
            obj = json.loads(t[i:j + 1])
            if isinstance(obj.get("actions"), list):
                return "actions", obj["actions"]
        except Exception:
            pass
    return "bad", t


def _pin_map_from_compact(compact_val: dict) -> dict[str, str]:
    out = {}
    for net, pins in (compact_val.get("nets") or {}).items():
        for dp in pins:
            out[str(dp)] = net
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=r"D:\MOD\text\artifacts\base_model_v4")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--tag", default="base")
    ap.add_argument("--sid", default="e5d77ea3-5b96-47a3-99b1-09d025a2ea26")
    ap.add_argument("--templates", default="resistor_divider_rc,two_stage_rc_lowpass")
    ap.add_argument("--max-turns", type=int, default=6)
    ap.add_argument("--max-new-tokens", type=int, default=512)
    args = ap.parse_args()

    import torch
    model, processor = load_model(args.base, args.adapter or None)
    tok = processor.tokenizer

    cases = []
    for tid in [x.strip() for x in args.templates.split(",") if x.strip()]:
        t = json.loads((ROOT / "template" / "library" / f"{tid}.json").read_text(encoding="utf-8"))
        plan = binder.bind(tid, template=t)
        want = {}
        for net, pins in plan["nets"].items():
            for p in pins:
                want[p] = net
        cases.append({"id": f"full#{tid}", "tid": tid, "kind": "full", "plan": plan, "want": want})
        # 再加一个后半板 block 闭环任务（给前半板现场，模型补后半板）
        mid = max(1, len(plan["steps"]) // 2)
        cases.append({"id": f"block#{tid}#{mid}", "tid": tid, "kind": "block", "c0": 0, "c1": mid, "plan": plan, "want": want})

    results = []
    for c in cases:
        if not clean_board(args.sid):
            print(f"[warn] clean failed {c['id']}", flush=True)
        prep_fail = 0
        if c["kind"] == "block":
            obs = run_actions_real(args.sid, c["plan"]["places"])
            prep_fail = sum(1 for x in obs if '"ok":false' in x)
        else:
            prep_fail = 0

        # 期望在该任务结束时已完成的 pin->net：full=整板全部；block 评测“整板连通”太重，
        # block 判“本段期望引脚集”不好直接从 want 推，因此这里把 block 的期望设为整板 too 若 max_turns 允许?
        # 更公平：block 评测判“无错误网络 + 本段执行的 attach_port 网络脚全对”，为可解释起见这里 block 期望
        # 用本段 actions 里显式出现的 (designator.pin, net_name/net) 约束。
        if c["kind"] == "block":
            want_c = {}
            for st in c["plan"]["steps"][c["c0"]:c["c1"]]:
                a = st.get("arguments", {})
                if a.get("net_name") and a.get("designator"):
                    pin = f"{a['designator']}.{a['pin']}" if a.get("pin") is not None else None
                    if pin:
                        want_c[pin] = a["net_name"]
                if a.get("net") and a.get("designator"):
                    pin = f"{a['designator']}.{a['pin']}" if a.get("pin") is not None else None
                    if pin:
                        want_c[pin] = a["net"]
            c["want_eval"] = want_c
        else:
            c["want_eval"] = c["want"]

        instr = (f"在嘉立创EDA专业版里搭建「{c['tid']}」电路。"
                 f"当前画布已放好器件" if c["kind"] == "block" else f"在嘉立创EDA专业版里搭建「{c['tid']}」电路，当前画布已清空。")
        instr += "请输出 JSON 动作数组分批执行，完成后调用 read_schematic_netlist(compact=true) 回读，最后输出 FINAL。"
        msgs = [{"role": "system", "content": SYS_V2}, {"role": "user", "content": instr}]
        turns = 0
        parse_ok_turns = 0
        exec_actions = exec_ok = 0
        saw_compact_read = False
        last_compact = None
        t_start = time.time()
        for turn in range(args.max_turns):
            turns += 1
            prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            enc = tok(prompt, return_tensors="pt", add_special_tokens=False).to("cuda")
            with torch.no_grad():
                gen = model.generate(**enc, max_new_tokens=args.max_new_tokens, do_sample=False)
            out_text = tok.decode(gen[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()
            kind_out, payload = extract_actions(out_text)
            if kind_out == "final":
                msgs.append({"role": "assistant", "content": out_text})
                break
            if kind_out != "actions":
                parse_ok_turns += 0
                msgs.append({"role": "assistant", "content": out_text})
                msgs.append({"role": "user", "content": '格式错误：请只输出 {"actions":[...]} 或 FINAL: {...}。'})
                continue
            parse_ok_turns += 1
            # 转成 executor 格式执行，工具返回与训练时格式一致
            obs_list = []
            for a in payload:
                tool = a.get("tool")
                args_a = a.get("args") or {}
                if tool not in ("place_symbol", "attach_port", "connect_pins", "add_wire",
                                "add_power_port", "search_component", "get_component_spec", "read_schematic_netlist"):
                    obs_list.append(json.dumps({"tool": tool, "ok": False, "error": "unknown tool"}, ensure_ascii=False))
                    exec_actions += 1
                    continue
                exec_actions += 1
                r = executor.execute_action(tool, args_a, args.sid if tool not in ("search_component", "get_component_spec") else None)
                ok_a = bool(r.get("ok"))
                if ok_a:
                    exec_ok += 1
                item = {"tool": tool, "ok": ok_a}
                if not ok_a:
                    item["error"] = str((r.get("error") or {}).get("message", ""))[:100]
                elif tool == "read_schematic_netlist":
                    val = r.get("value") or {}
                    item["value"] = val
                    if args_a.get("compact") or val.get("nets"):
                        saw_compact_read = True
                        last_compact = val
                elif tool in ("search_component", "get_component_spec"):
                    item["value"] = r.get("value")
                obs_list.append(json.dumps(item, ensure_ascii=False, separators=(",", ":")))
            msgs.append({"role": "assistant", "content": json.dumps({"actions": payload}, ensure_ascii=False, separators=(",", ":"))})
            msgs.append({"role": "tool", "content": "[" + ",".join(obs_list) + "]"})

        # 最终独立回读（不依赖模型是否读过）算最终画布 pin 状态
        r_end = executor.execute_action("read_schematic_netlist", {"compact": True}, args.sid)
        end_map = _pin_map_from_compact(r_end.get("value") or {}) if r_end.get("ok") else {}
        want_c = c["want_eval"]
        desigs = {k.split(".", 1)[0] for k in want_c}
        act_rel = {k: v for k, v in end_map.items() if k.split(".", 1)[0] in desigs}
        # 对 full 任务要求完全相等；对 block 任务只检查本段涉及的引脚目标是否全部命中（不罚后续未做网络）
        if c["kind"] == "full":
            net_ok = (act_rel == want_c) and exec_ok == exec_actions and exec_actions > 0
            net_ok = net_ok and (end_map == want_c or all(end_map.get(k) == v for k, v in want_c.items()))
        else:
            net_ok = all(end_map.get(k) == v for k, v in want_c.items()) and prep_fail == 0
        rec = {"id": c["id"], "ok": bool(net_ok), "turns": turns,
               "parse_rate": round(parse_ok_turns / max(1, turns - 1 if msgs[-1]["role"] == "user" else turns), 3),
               "exec_actions": exec_actions, "exec_ok": exec_ok,
               "saw_compact_read": saw_compact_read,
               "want_pins": len(want_c), "hit_pins": sum(1 for k, v in want_c.items() if end_map.get(k) == v),
               "seconds": round(time.time() - t_start, 1)}
        results.append(rec)
        print(f"{c['id']}: ok={rec['ok']} turns={turns} exec={exec_ok}/{exec_actions} pins={rec['hit_pins']}/{rec['want_pins']}", flush=True)

    summary = {"tag": args.tag, "adapter": args.adapter, "n": len(results),
               "pass_rate": round(sum(1 for r in results if r["ok"]) / max(1, len(results)), 4),
               "exec_success_rate": round(sum(r["exec_ok"] for r in results) / max(1, sum(r["exec_actions"] for r in results)), 4),
               "results": results}
    out_p = ROOT / f"reports/agent_eval_{args.tag}.json"
    out_p.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

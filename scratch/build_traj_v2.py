"""AGENT 闭环轨迹采集 v2（单遍流式 + 真实回读 + 整变体事务闸门 + 1280 token 预算闸门）。

相比 v1 / 旧版 v2 的修正（自我对抗后落地）：
1. 不伪造回读：tool 观测全部来自真实 EDA 动作返回与真实 read_schematic_netlist(compact=true)。
2. 不重复放件：full 任务只在轨迹里 place 一次；block 任务只在变体开头 prep 一次器件。
3. 不做三遍整板：同一变体的所有 block 在**同一画布上连续顺序执行** golden 步骤（上一块的 readback
   就是下一块的起点状态），无需另跑快照 pass、也无需每块清板重放前缀。若某块状态漂移则按前缀重同步。
4. 非循环验收 + 整变体事务闸门：
   - 块内局部通过条件：无失败动作；全板每个已连接引脚的网都在 template.nets 期望里（零错网/短路）；
     本块显式操作的目标引脚全部落在期望网络上。
   - 变体收尾总闸：最后一块真实回读的 pin_map 在期望器件位号范围内与 template.nets 100% 相等，
     才把该变体通过且 token<=max_len 的样本写进正样本 out；任何异常整批写 *_failed.jsonl（绝不进训练）。
5. 支持手册查询：按 --kb-prob 对含 KB 卡的 IC 插入真实 get_component_spec 调用；若超 1280 token
   先去掉 KB 轮再实测一次，仍超才进 *_overlen.jsonl。排除 legacy_bench 连通性基准。

用法：
  python scratch/build_traj_v2.py --sid e5d77ea3-5b96-47a3-99b1-09d025a2ea26 [--limit 5] [--templates ...]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from actions import component_kb, executor, schematic_verifier as sv  # noqa: E402
from eval.runner import _clear_board  # noqa: E402
from template import binder  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

LIB = ROOT / "template" / "library"
TOKENIZER_DIR = Path(r"D:\MOD\text\artifacts\base_model_v4")

SYS_V2 = (
    '[TASK:AGENT] 你是嘉立创EDA专业版设计助手。只输出JSON动作：{"actions":[{"tool":"<动作名>","args":{...}}]}。'
    "服务端执行并回读，你根据观测继续或修正，最后 read_schematic_netlist(compact=true) 回读确认。"
    "可用动作：place_symbol(lcsc,designator,x,y[,rotation])、attach_port(designator,pin,net_name,style=power|gnd[,offset])、"
    "connect_pins(a_designator,a_pin,b_designator,b_pin,net)、add_wire(net,points)、"
    "add_power_port(net_name,style,x,y)、search_component(query)、get_component_spec(lcsc)、"
    "read_schematic_netlist(compact=true)。不确定引脚/外围参数先查 get_component_spec。"
    "坐标单位10mil，A4图框 x∈[0,1170] y∈[0,825]。"
)

PASSIVE_PREFIX = ("R", "C", "L", "J", "D", "BT", "S")

USER_FULL_TPLS = [
    "请在嘉立创EDA专业版里搭建「{name}」：{summary}。当前画布已清空，器件还没放。搭完用 read_schematic_netlist(compact=true) 回读确认。",
    "帮我画一个「{name}」电路：{summary}。画布现在是空的，直接开始放置并连接，完成后回读网表确认每个脚都在正确网络上。",
    "设计目标：{name}。要求：{summary}。请在空原理图上完成器件放置与全部接线，最后用 read_schematic_netlist 回读检查。",
]

USER_BLOCK_TPLS = [
    "继续画「{name}」的第 {idx} 段接线。板上器件已放好，当前已连通状态：{state}。这一段要完成 {k} 个接线动作，涉及网络：{nets}。做完回读网表确认。",
    "接下来完成「{name}」这一部分接线（第 {idx} 段）。{state}。重点网络：{nets}。接好后用 read_schematic_netlist 核对。",
    "「{name}」分段搭建第 {idx} 段：{state}。本段需要把这些脚连到正确网络（主要网络：{nets}），完成后 read_schematic_netlist(compact=true) 验证。",
]


def jcompact(o) -> str:
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def _pin_map_from_compact(compact_val: dict) -> dict[str, str]:
    out = {}
    for net, pins in (compact_val.get("nets") or {}).items():
        for dp in pins:
            out[str(dp)] = net
    return out


def read_netlist_compact(sid: str) -> tuple[dict, bool]:
    r = executor.execute_action("read_schematic_netlist", {"compact": True}, sid)
    return (r.get("value") or {}), bool(r.get("ok"))


_DECOR_COUNT_JS = (
    "const t = await eda.sch_PrimitiveText.getAll();"
    "const r = await eda.sch_PrimitiveRectangle.getAll();"
    "return {texts: (t || []).length, rects: (r || []).length};"
)


def decor_counts(sid: str) -> dict:
    """画布上残留的装饰图元数量（标题/注释文字 + 虚线框矩形）。查询失败返回 {}。"""
    res = executor.invoke(sid, _DECOR_COUNT_JS, {}, timeout_ms=15000)
    if not res.get("ok"):
        return {}
    val = res.get("value")
    return val if isinstance(val, dict) else {}


def is_clean(sid: str) -> bool:
    comps = executor.execute_action("get_schematic_components", {}, sid).get("value") or {}
    wires = executor.execute_action("get_schematic_wires", {}, sid).get("value") or {}
    pins = sv._netlist_pins(sv.snapshot_schematic(sid)["netlist"])
    if not (comps.get("count", 99) <= 1 and wires.get("count", 99) == 0 and not any(p.get("net") for p in pins)):
        return False
    # 装饰图元（标题/注释/虚线框）不参与网表，但残留在下一张图上会把画面弄脏（用户截图实锤过）。
    counts = decor_counts(sid)
    return not (counts.get("texts", 0) or counts.get("rects", 0))


def clean_board(sid: str, tries: int = 4) -> bool:
    for _ in range(tries):
        executor.execute_action("open_schematic", {}, sid)  # 显式激活目标原理图，防外部切 tab 导致失活
        _clear_board(sid)
        if is_clean(sid):
            return True
    return False


def run_actions_real(sid: str, actions: list[dict]) -> list[str]:
    """兼容旧调用方（如 grade_agent_v1）：真实执行动作并返回紧凑观测 JSON 字符串列表。"""
    out = []
    for a in actions:
        r = executor.execute_action(a["action"], a.get("arguments", {}), sid)
        item = {"tool": a["action"], "ok": bool(r.get("ok"))}
        if not r.get("ok"):
            item["error"] = str((r.get("error") or {}).get("message", ""))[:120]
        out.append(jcompact(item))
    return out


def run_unrecorded(sid: str, actions: list[dict]) -> bool:
    for a in actions:
        r = executor.execute_action(a["action"], a.get("arguments", {}), sid)
        if not r.get("ok"):
            return False
    return True


def n_tokens(tok, msgs: list[dict]) -> int:
    s = tok.apply_chat_template(msgs, tokenize=False)
    return len(tok(s, add_special_tokens=False)["input_ids"])


def touched_pins_and_des(actions: list[dict]) -> tuple[set[str], set[str]]:
    pins, des = set(), set()
    for a in actions:
        act = a.get("action")
        arg = a.get("arguments", {})
        if act == "attach_port" or act == "label_pin":
            d = str(arg.get("designator"))
            des.add(d)
            if arg.get("pin") is not None:
                pins.add(f"{d}.{arg.get('pin')}")
        elif act == "connect_pins":
            for dk, pk in (("a_designator", "a_pin"), ("b_designator", "b_pin")):
                if arg.get(dk) and arg.get(pk) is not None:
                    des.add(str(arg[dk]))
                    pins.add(f"{arg[dk]}.{arg[pk]}")
        for k in ("designator", "a_designator", "b_designator"):
            if arg.get(k):
                des.add(str(arg[k]))
    return pins, des


def choose_kb_part(bom: list[dict], block_actions: list[dict], seed_str: str, kb_prob: float) -> str | None:
    if int(hashlib.sha1(seed_str.encode()).hexdigest()[:8], 16) % 100 >= int(kb_prob * 100):
        return None
    _, touched_des = touched_pins_and_des(block_actions)
    cands = []
    for b in bom:
        des, lcsc = b["designator"], b["lcsc"]
        if des.startswith(PASSIVE_PREFIX):
            continue
        if component_kb.load_card(lcsc) and (not touched_des or des in touched_des):
            cands.append(lcsc)
    return cands[0] if cands else None


def check_block_pass(actual_map: dict[str, str], start_map: dict[str, str], block_touched_pins: set[str],
                     expected_final: dict[str, str], failed_actions: list, final_block: bool) -> tuple[bool, list[str]]:
    mism = []
    # 1) 全板已连接的引脚不能有任何一脚偏离期望网络
    for p, n in actual_map.items():
        if expected_final.get(p) != n:
            mism.append(f"{p}:want {expected_final.get(p)} got {n}")
    # 2) 本块显式触碰的目标脚必须都连上期望网络（除非该脚本来就不在 nets 期望里）
    for p in block_touched_pins:
        if p in expected_final and actual_map.get(p) != expected_final[p]:
            if f"{p}:want {expected_final[p]} got {actual_map.get(p)}" not in mism:
                mism.append(f"{p}:want {expected_final[p]} got {actual_map.get(p)}")
    # 3) 前序已连上的脚不能丢失或改网
    for p, n in start_map.items():
        if actual_map.get(p) != n:
            mism.append(f"lost:{p}:had {n} now {actual_map.get(p)}")
    if failed_actions:
        mism.append(f"failed_actions={len(failed_actions)}")
    return (len(mism) == 0), mism[:8]


def sync_to_prefix(sid: str, places: list[dict], steps: list[dict], c1: int, tries: int = 2) -> bool:
    for _ in range(tries):
        if not clean_board(sid):
            continue
        if run_unrecorded(sid, places) and run_unrecorded(sid, steps[:c1]):
            return True
    return False


def build_one_block_or_full(sid: str, tok, t2: dict, vid: str, tid: str, kind: str,
                            bidx: int, c0: int, c1: int, start_map: dict, steps: list[dict],
                            places: list[dict], expected_final: dict, renamed: dict,
                            kb_prob: float, max_len: int) -> tuple[dict, dict]:
    """在**当前真实画布**上执行 [c0:c1) 段（或 full 的放置+接线），返回 (res_dict, end_actual_map)。"""
    is_full = kind == "full"
    block_actions = steps[c0:c1] if not is_full else steps
    task_id = f"traj2#{vid}#{kind}{bidx}"

    tpins, _ = touched_pins_and_des(block_actions)
    _, b_des = touched_pins_and_des(block_actions)
    nets_touched = sorted({str(a["arguments"].get("net_name") or a["arguments"].get("net") or "")
                          for a in block_actions} - {""})

    seed_h = int(hashlib.sha1(task_id.encode()).hexdigest()[:8], 16)
    if is_full:
        instr = USER_FULL_TPLS[seed_h % len(USER_FULL_TPLS)].format(
            name=t2["name"], summary=t2.get("summary", "")[:95])
        bom_desc = t2.get("bom", [])
        bom_desc = sorted(bom_desc, key=lambda b: (b["designator"].startswith(PASSIVE_PREFIX), b["designator"]))
        if bom_desc:
            instr += " 器件清单：" + "、".join(f"{b['designator']}={b['lcsc']}" for b in bom_desc[:8]) + "。"
    else:
        nets_s = "、".join(nets_touched[:6]) if nets_touched else "电源/地"
        instr = USER_BLOCK_TPLS[seed_h % len(USER_BLOCK_TPLS)].format(
            name=t2["name"], idx=bidx + 1, k=len(block_actions), state=f"已连通 {len(start_map)} 个引脚",
            nets=nets_s)
        # 涉及器件位号与料号（帮助模型决定查哪个料号的手册）
        lcsc_map = {b["designator"]: b["lcsc"] for b in t2.get("bom", [])}
        rel = [(d, lcsc_map.get(d, "")) for d in sorted(b_des) if d in lcsc_map]
        rel.sort(key=lambda x: (x[0].startswith(PASSIVE_PREFIX), x[0]))
        if rel:
            instr += " 相关器件：" + "、".join(f"{d}={lc}" for d, lc in rel[:5]) + "。"
    if renamed:
        instr += " 注意本工程网络命名：" + "、".join(f"{k}改叫{v}" for k, v in list(renamed.items())[:8]) + "。"
    instr += " 相关器件外围参数与引脚不确定时可先 get_component_spec 查手册。"

    msgs = [{"role": "system", "content": SYS_V2}, {"role": "user", "content": instr}]
    failed_actions = []
    kb_pair = None  # (index_of_assistant, index_of_tool) 便于超预算时摘除

    def push_turn(act_list: list[dict], obs_list: list[str]):
        msgs.append({"role": "assistant", "content": jcompact({"actions": act_list})})
        msgs.append({"role": "tool", "content": "[" + ",".join(obs_list) + "]"})

    # KB 查询轮（真实本地工具）
    kb_lcsc = choose_kb_part(t2.get("bom", []), block_actions, task_id, kb_prob)
    if kb_lcsc:
        ka = {"tool": "get_component_spec", "args": {"lcsc": kb_lcsc}}
        kr = executor.execute_action("get_component_spec", {"lcsc": kb_lcsc}, None)
        kval = kr.get("value") if kr.get("ok") else None
        kobs = jcompact({"tool": ka["tool"], "ok": bool(kr.get("ok")), "value": kval})
        kb_pair = (len(msgs), len(msgs) + 1)
        push_turn([ka], [kobs])
        if not kr.get("ok"):
            failed_actions.append({"action": ka["tool"], "error": "kb not found"})

    # full 任务：轨迹内执行 place（不在 prep 里放件，避免叠放两次）
    if is_full:
        for i in range(0, len(places), 6):
            ch = places[i:i + 6]
            acts = [{"tool": c["action"], "args": c["arguments"]} for c in ch]
            obs = []
            for a in acts:
                r = executor.execute_action(a["tool"], a["args"], sid)
                obs.append(jcompact({"tool": a["tool"], "ok": bool(r.get("ok"))}))
                if not r.get("ok"):
                    failed_actions.append({"action": a["tool"], "error": str((r.get("error") or {}).get("message", ""))[:100]})
            push_turn(acts, obs)

    # 接线动作：每轮最多 4 个
    for i in range(0, len(block_actions), 4):
        ch = block_actions[i:i + 4]
        acts = [{"tool": c["action"], "args": c["arguments"]} for c in ch]
        obs = []
        for a in acts:
            r = executor.execute_action(a["tool"], a["args"], sid)
            item = {"tool": a["tool"], "ok": bool(r.get("ok"))}
            if not r.get("ok"):
                item["error"] = str((r.get("error") or {}).get("message", ""))[:110]
                failed_actions.append({"action": a["tool"], "error": item["error"]})
            obs.append(jcompact(item))
        push_turn(acts, obs)

    # 真实回读（tool 消息直接放真实网表结果）
    ra = {"tool": "read_schematic_netlist", "args": {"compact": True}}
    compact_val, read_ok = read_netlist_compact(sid)
    read_obs = jcompact({"tool": ra["tool"], "ok": read_ok, "value": compact_val})
    push_turn([ra], [read_obs])
    actual_map = _pin_map_from_compact(compact_val)

    final_block = (c1 == len(steps))
    ok, mism = check_block_pass(actual_map, start_map, tpins, expected_final, failed_actions, final_block)
    if not read_ok:
        ok = False
        mism.append("read_schematic_netlist failed")

    final_obj = {"netlist_ok": bool(ok), "behavior": "generate"}
    msgs.append({"role": "assistant", "content": "FINAL: " + jcompact(final_obj)})

    n_tok = n_tokens(tok, msgs)
    kb_dropped = False
    if n_tok > max_len and kb_pair is not None and not is_full:
        # 摘除 KB 轮再测 token（不影响画布）
        a_i, t_i = kb_pair
        trimmed = msgs[:a_i] + msgs[t_i + 1:]
        n_trim = n_tokens(tok, trimmed)
        if n_trim <= max_len:
            msgs = trimmed
            n_tok = n_trim
            kb_dropped = True
            kb_lcsc = None

    meta = {
        "sub": "eda_closed_loop_v2", "kind": kind, "template": tid,
        "variant": vid, "block_idx": bidx, "step_range": [0, len(steps)] if is_full else [c0, c1],
        "renamed_nets": renamed, "verifier": "eda_pinmap_readback_v2",
        "passed": ok, "tokens": n_tok, "max_len": max_len, "kb_queried": kb_lcsc, "kb_dropped_for_budget": kb_dropped,
        "expected_pins_final": len(expected_final), "readback_pins": len(actual_map),
        "failed_actions": failed_actions[:5], "mismatch": mism,
    }
    record = {
        "task_type": "AGENT", "id": task_id, "board_uuid": None,
        "split": "val" if int(hashlib.sha1(task_id.encode()).hexdigest()[:8], 16) % 10 == 0 else "train",
        "images": [], "messages": msgs, "loss_mask": "assistant_only",
        "meta": meta,
    }
    res = {"passed": ok, "overlen": (n_tok > max_len), "tokens": n_tok, "record": record, "meta": meta}
    return res, actual_map


def expected_pin_map_from_nets(plan_nets: dict) -> dict[str, str]:
    m = {}
    for net, pins in plan_nets.items():
        for p in pins:
            m[str(p)] = str(net)
    return m


def make_rename_aug_records(rec: dict, base_t: dict, n_aug: int, tok, max_len: int) -> tuple[list[dict], list[dict]]:
    """对已真实回读验证通过的正样本做离线一致性网络重命名（GND 类保持不动，与 binder._apply 规则一致）。
    同步替换 user/assistant/tool 消息中的完整词边界网络名，返回 (pass_recs, over_recs)。"""
    desigs = {b.get("designator") for b in base_t.get("bom", [])}
    pass_out, over_out = [], []
    for k in range(1, int(n_aug) + 1):
        rmap = {net: f"{net}_{k}" for net in base_t.get("nets", {}) if net not in ("GND", "AGND", "PGND")}
        if not rmap or (set(rmap) & desigs):
            continue  # 防网络名与位号撞车
        pats = [(re.compile(r"(?<![A-Za-z0-9_])" + re.escape(old) + r"(?![A-Za-z0-9_])"), new)
                for old, new in sorted(rmap.items(), key=lambda kv: -len(kv[0]))]
        r2 = json.loads(json.dumps(rec, ensure_ascii=False))
        for m in r2["messages"]:
            if m.get("role") in ("user", "assistant", "tool") and isinstance(m.get("content"), str):
                txt = m["content"]
                for pat, new in pats:
                    txt = pat.sub(new, txt)
                m["content"] = txt
        new_id = f"{rec['id']}#rn{k}"
        r2["id"] = new_id
        r2["split"] = "val" if int(hashlib.sha1(new_id.encode()).hexdigest()[:8], 16) % 10 == 0 else "train"
        nt = n_tokens(tok, r2["messages"])
        r2["meta"]["tokens"] = nt
        r2["meta"]["variant"] = f"{rec['meta']['variant']}#rn{k}"
        r2["meta"]["renamed_nets"] = rmap
        r2["meta"]["augmented_from_real_pass"] = rec["meta"].get("variant")
        if nt <= max_len:
            pass_out.append(r2)
        else:
            r2["meta"]["passed"] = False
            r2["meta"]["quarantine_reason"] = "over_max_len_after_rename_aug"
            r2["messages"][-1]["content"] = "FINAL: " + jcompact({"netlist_ok": False, "behavior": "generate"})
            over_out.append(r2)
    return pass_out, over_out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sid", default="e5d77ea3-5b96-47a3-99b1-09d025a2ea26")
    ap.add_argument("--limit", type=int, default=0, help="最多跑多少个变体（0=不限）")
    ap.add_argument("--block-steps", type=int, default=5, help="block 子任务平均步数")
    ap.add_argument("--max-var", type=int, default=3, help="每块最多变体数（v0 原名，v1/v2 改非地网络名）")
    ap.add_argument("--rename-aug", type=int, default=0, help="对每个 vi=0 真实通过样本离线重命名扩 n 份（无需重复 EDA 实画）")
    ap.add_argument("--kb-prob", type=float, default=0.65)
    ap.add_argument("--max-len", type=int, default=1280)
    ap.add_argument("--templates", default="", help="逗号分隔模板白名单")
    ap.add_argument("--full-max-steps", type=int, default=12, help="步数 <= 此值的模板额外生成整板 full 样本")
    ap.add_argument("--out", default="data/traj_v2.jsonl")
    ap.add_argument("--append", action="store_true", help="追加写入且跳过 out 里已存在的 variant，不备份不覆盖")
    args = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(str(TOKENIZER_DIR))
    allow = {x.strip() for x in args.templates.split(",") if x.strip()}
    tids = []
    for p in sorted(LIB.glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        ver = t.get("verified") or {}
        if not ver.get("placeable") or ver.get("legacy_bench"):
            continue
        if allow and p.stem not in allow:
            continue
        tids.append(p.stem)
    # 小模板先跑，快速出首批样本
    tids.sort(key=lambda tid: len(json.loads((LIB / f"{tid}.json").read_text(encoding="utf-8"))["steps"]))

    # 展开变体列表
    variants = []
    for tid in tids:
        base_t = json.loads((LIB / f"{tid}.json").read_text(encoding="utf-8"))
        n_steps = len(base_t["steps"])
        for vi in range(args.max_var):
            if vi > 0 and n_steps > 28 and vi > 1:
                continue  # 超大板只做 v0 与 v1
            renamed = {}
            t2 = json.loads(json.dumps(base_t, ensure_ascii=False))
            if vi > 0:
                rmap = {k: f"{k}_{vi}" for k in t2["nets"] if k not in ("GND", "AGND", "PGND")}
                t2 = binder._apply(t2, rmap)
                renamed = rmap
            vid = f"{tid}#v{vi}"
            plans_items = []
            if n_steps <= args.full_max_steps:
                plans_items.append(("full", 0, 0, n_steps))
            bs = max(3, int(args.block_steps))
            cut_pts = sorted(set(list(range(bs, n_steps, bs)) + [n_steps]))
            if len(cut_pts) >= 2 and cut_pts[-1] - cut_pts[-2] < 3:
                cut_pts.pop(-2)
            bounds = [0] + cut_pts
            for bi in range(len(bounds) - 1):
                plans_items.append(("block", bi, bounds[bi], bounds[bi + 1]))
            variants.append((tid, vi, vid, t2, renamed, plans_items))

    out_p = ROOT / args.out
    fail_p = out_p.with_name(out_p.stem + "_failed.jsonl")
    over_p = out_p.with_name(out_p.stem + "_overlen.jsonl")
    done_vids = set()
    if args.append:
        if out_p.exists():
            for ln in out_p.read_text(encoding="utf-8").splitlines():
                try:
                    v = (json.loads(ln).get("meta") or {}).get("variant")
                    if v:
                        done_vids.add(v)
                except Exception:
                    pass
            print(f"[append] 已存在正样本 variant 数={len(done_vids)}，将跳过这些 variant 并追加写入", flush=True)
    else:
        for p in (out_p, fail_p, over_p):
            if p.exists():
                bak = p.with_suffix(p.suffix + f".bak_{time.strftime('%Y%m%d_%H%M%S')}")
                p.rename(bak)
                print(f"备份旧文件 {p.name} -> {bak.name}", flush=True)

    prog_p = ROOT / "reports" / "traj_v2_progress.json"
    n_pass = n_fail = n_over = n_skip_var = 0
    t0 = time.time()

    def write_pass_with_aug(rec_obj: dict, base_tpl: dict):
        nonlocal n_pass, n_over
        line0 = json.dumps(rec_obj, ensure_ascii=False) + "\n"
        fo.write(line0); n_pass += 1
        if args.rename_aug > 0:
            p_aug, o_aug = make_rename_aug_records(rec_obj, base_tpl, args.rename_aug, tok, args.max_len)
            for ra in p_aug:
                fo.write(json.dumps(ra, ensure_ascii=False) + "\n"); n_pass += 1
            for ro in o_aug:
                fv.write(json.dumps(ro, ensure_ascii=False) + "\n"); n_over += 1

    open_mode = "a" if args.append else "w"
    with out_p.open(open_mode, encoding="utf-8") as fo, fail_p.open(open_mode, encoding="utf-8") as ff, over_p.open(open_mode, encoding="utf-8") as fv:
        for v_idx, (tid, vi, vid, t2, renamed, plans_items) in enumerate(variants):
            if vid in done_vids:
                print(f"[append-skip] {vid} 已在正样本文件中，跳过", flush=True)
                continue
            if args.limit and v_idx >= args.limit:
                break
            base_t = json.loads((LIB / f"{tid}.json").read_text(encoding="utf-8"))
            plan = binder.bind(tid, template=t2)
            places, steps = plan["places"], plan["steps"]
            expected_final = expected_pin_map_from_nets(plan["nets"])
            print(f"\n=== [variant {v_idx+1}/{min(len(variants), args.limit or len(variants))}] {vid} places={len(places)} steps={len(steps)} blocks+full={len(plans_items)} ===", flush=True)
            tv = time.time()

            block_buf = []  # (tag, line, meta) 仅 block 记录进变体事务缓存
            full_recs = []  # (tag, line, meta) full 样本独立用自己的整板验收闸
            can_chain_blocks = False
            last_c1 = None
            prev_end_map: dict[str, str] = {}
            last_block_map: dict[str, str] = {}
            blocks_reached_end = False
            full_board_match_blocks = False

            block_items = sorted([it for it in plans_items if it[0] == "block"], key=lambda x: x[2])
            full_items = [it for it in plans_items if it[0] == "full"]

            for (kind, bidx, c0, c1) in block_items:
                # 状态机：能否直接沿用上一块的真实画布？
                chained = can_chain_blocks and last_c1 == c0
                if not chained:
                    ok_sync = False
                    for _ in range(2):
                        if clean_board(args.sid) and run_unrecorded(args.sid, places) and run_unrecorded(args.sid, steps[:c0]):
                            ok_sync = True
                            break
                    if not ok_sync:
                        print(f"  [prep-fail] 无法同步到 steps[:{c0}]，跳过该变体剩余 block", flush=True)
                        can_chain_blocks = False
                        break
                    cv, rok = read_netlist_compact(args.sid)
                    start_map = _pin_map_from_compact(cv) if rok else {}
                    # 起点一致性：start_map 中每脚网络必须与 expected_final 相符
                    if any(expected_final.get(p) != n for p, n in start_map.items()):
                        print(f"  [prep-mismatch] steps[:{c0}] 起点网表与期望不符，跳过剩余 block", flush=True)
                        can_chain_blocks = False
                        break
                else:
                    start_map = prev_end_map

                print(f"[run] {vid} block{bidx} steps[{c0}:{c1}]{' (续画衔接)' if chained else ' (重同步起点)'}", flush=True)
                tr = time.time()
                res, end_map = build_one_block_or_full(
                    args.sid, tok, t2, vid, tid, kind, bidx, c0, c1, start_map,
                    steps, places, expected_final, renamed, args.kb_prob, args.max_len)

                rec = res["record"]
                rec["meta"]["seconds"] = round(time.time() - tr, 1)
                line = json.dumps(rec, ensure_ascii=False) + "\n"
                tag = "pass" if (res["passed"] and not res["overlen"]) else ("over" if res["passed"] else "fail")
                block_buf.append((tag, line, res["meta"]))

                can_chain_blocks = res["passed"]
                last_c1 = c1 if res["passed"] else None
                prev_end_map = end_map
                last_block_map = end_map
                if c1 == len(steps):
                    blocks_reached_end = True
                print(f"  -> local_pass={res['passed']} over={res['overlen']} tok={res['tokens']} "
                      f"pins={len(end_map)}/{len(expected_final)} ({time.time()-tr:.0f}s)", flush=True)

            # block 变体事务闸：最后一块达到整板末尾，且当前整板 pin_map 与 expected_final 完全一致
            if blocks_reached_end:
                fin_map = last_block_map
                desigs = {p.split(".", 1)[0] for p in expected_final}
                fin_rel = {p: n for p, n in fin_map.items() if p.split(".", 1)[0] in desigs}
                full_board_match_blocks = (fin_rel == expected_final)

            if block_buf:
                if full_board_match_blocks:
                    for tag, line, m in block_buf:
                        if tag == "pass":
                            write_pass_with_aug(json.loads(line), base_t)
                        elif tag == "over":
                            fv.write(line); n_over += 1
                        else:
                            ff.write(line); n_fail += 1
                else:
                    n_skip_var += 1
                    for tag, line, m in block_buf:
                        r = json.loads(line)
                        r["meta"]["passed"] = False
                        r["meta"]["quarantine_reason"] = "variant_final_netlist_mismatch"
                        r["messages"][-1]["content"] = "FINAL: " + jcompact({"netlist_ok": False, "behavior": "generate"})
                        ff.write(json.dumps(r, ensure_ascii=False) + "\n")
                        n_fail += 1
                fo.flush(); ff.flush(); fv.flush()

            # full 样本独立跑（自带整板验收，不依赖 block 的结果）
            full_board_match_full = True
            for (kind, bidx, c0, c1) in full_items:
                if not clean_board(args.sid):
                    full_board_match_full = False
                    continue
                print(f"[run] {vid} full0 steps[0:{c1}]", flush=True)
                tr = time.time()
                res, end_map = build_one_block_or_full(
                    args.sid, tok, t2, vid, tid, kind, bidx, c0, c1, {},
                    steps, places, expected_final, renamed, args.kb_prob, args.max_len)
                rec = res["record"]
                rec["meta"]["seconds"] = round(time.time() - tr, 1)
                desigs = {p.split(".", 1)[0] for p in expected_final}
                fin_rel = {p: n for p, n in end_map.items() if p.split(".", 1)[0] in desigs}
                full_ok = (fin_rel == expected_final) and res["passed"]
                rec["meta"]["passed"] = bool(full_ok)
                rec["messages"][-1]["content"] = "FINAL: " + jcompact({"netlist_ok": bool(full_ok), "behavior": "generate"})
                line = json.dumps(rec, ensure_ascii=False) + "\n"
                if full_ok and not res["overlen"]:
                    write_pass_with_aug(rec, base_t); tag = "pass"
                elif full_ok and res["overlen"]:
                    fv.write(line); n_over += 1; tag = "over"
                else:
                    ff.write(line); n_fail += 1; tag = "fail"
                fo.flush(); fv.flush(); ff.flush()
                print(f"  -> full_ok={full_ok} over={res['overlen']} tok={res['tokens']} ({time.time()-tr:.0f}s)", flush=True)

            full_board_match = full_board_match_blocks or (not block_items and full_board_match_full)
            el = time.time() - t0
            prog = {
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "variants_done": v_idx + 1, "variants_total": len(variants),
                "last_vid": vid, "last_variant_full_match": full_board_match,
                "passed_in_train": n_pass, "failed_isolated": n_fail, "overlen_isolated": n_over,
                "elapsed_min": round(el / 60, 1),
                "avg_variant_min": round(el / max(1, v_idx + 1) / 60, 2),
            }
            prog_p.write_text(json.dumps(prog, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[variant done] {vid} full_board_match={full_board_match} ({time.time()-tv:.0f}s) | "
                  f"累计 train_pass={n_pass} over={n_over} fail={n_fail} | 均耗 {prog['avg_variant_min']} min/变体", flush=True)

    stat = {"passed_in_train_file": n_pass, "failed_isolated": n_fail, "overlen_isolated": n_over,
            "seconds": round(time.time() - t0, 1), "out": str(out_p)}
    (ROOT / "reports" / "traj_v2_stat.json").write_text(json.dumps(stat, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stat, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

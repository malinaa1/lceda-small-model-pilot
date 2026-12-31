"""离线生成「主动查本地器件手册库」多轮 SFT 数据（不碰 EDA、不用 GPU）。

用真实 executor.execute_action('search_component' / 'get_component_spec', ..., None)
调用本地 KB 工具获取 tool 观测；FINAL 结论严格由本地卡片字段组装。
每条样本在写入前必须通过 train_lceda_agent.encode_multiturn 实测（<=1280 且掩码非空），
并按 lcsc 做组级 train/val 切分，避免同一块芯片的不同问法跨 train/val 泄漏。
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")

from actions import component_kb, executor  # noqa: E402
from train_lceda_agent import encode_multiturn  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

TOK_DIR = r"D:\MOD\text\artifacts\base_model_v4"
OUT = ROOT / "data" / "kb_tool_traj.jsonl"

SYS_KB = (
    '[TASK:AGENT_KB] 你是离线电路设计知识助手。通过 search_component(query,limit) 在本地器件库按功能选型，'
    '通过 get_component_spec(lcsc) 查器件手册引脚与外围参数。只输出 JSON 动作：{"actions":[{"tool":"...","args":{...}}]}。'
    "只依据本地工具返回的手册卡作答，不编造引脚号或外围参数；拿到资料后用 FINAL: 开头简明中文回答。"
)


def jc(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def push_turn(msgs, acts, obs):
    msgs.append({"role": "assistant", "content": jc({"actions": acts})})
    msgs.append({"role": "tool", "content": "[" + ",".join(obs) + "]"})


def run_tool(tool, args):
    r = executor.execute_action(tool, args, None)
    item = {"tool": tool, "ok": bool(r.get("ok"))}
    if r.get("ok"):
        item["value"] = r.get("value")
    else:
        item["error"] = str((r.get("error") or {}).get("message", ""))[:100]
    return [{"tool": tool, "args": args}], [jc(item)]


def summarize_card(c: dict, max_pins: int = 8) -> str:
    name = c.get("name") or c.get("lcsc")
    pkg = c.get("package") or c.get("footprint") or ""
    parts = [f"{name}({c.get('lcsc')}, {pkg})：{str(c.get('description',''))[:36]}"]
    pins = c.get("pins") or {}
    if pins:
        pstrs = []
        keys = sorted(pins, key=lambda k: (0, int(k)) if str(k).isdigit() else (1, str(k)))
        for pn in keys[:max_pins]:
            info = pins[pn]
            if isinstance(info, dict):
                nm = info.get("name", pn)
                note = str(info.get("note", ""))[:20]
                pstrs.append(f"{pn}脚{nm}" + (f"({note})" if note else ""))
            else:
                pstrs.append(f"{pn}脚{info}")
        s = "引脚：" + "；".join(pstrs)
        if len(keys) > max_pins:
            s += f"（共{len(keys)}脚）"
        parts.append(s)
    ext = c.get("external_components") or []
    if ext:
        estrs = []
        for e in ext[:4]:
            if isinstance(e, dict):
                s = f"{e.get('role','')}={e.get('value','')}"
                if e.get("note"):
                    s += f"({str(e['note'])[:18]})"
                estrs.append(s)
        parts.append("外围：" + "；".join(estrs))
    rules = c.get("design_rules") or []
    if rules:
        parts.append("规则：" + "；".join(str(x)[:42] for x in rules[:3]))
    return "。".join(parts) + "。"


def summarize_mistakes(c: dict) -> str:
    name = c.get("name") or c.get("lcsc")
    ms = [str(x) for x in (c.get("common_mistakes") or [])[:4]]
    rs = [str(x) for x in (c.get("design_rules") or [])[:4]]
    s = f"{name}（{c.get('lcsc')}）最容易踩的坑：" + ("；".join(ms) if ms else "见手册典型接法")
    if rs:
        s += "。正确做法：" + "；".join(rs)
    return s + "。"


def summarize_pins(c: dict, pin_nums: list[str]) -> str:
    name = c.get("name") or c.get("lcsc")
    pins = c.get("pins") or {}
    lines = []
    for pn in pin_nums:
        info = pins.get(pn)
        if isinstance(info, dict):
            s = f"{pn}脚（{info.get('name','')}）"
            if info.get("note"):
                s += f"：{info['note']}"
        else:
            s = f"{pn}脚（{info}）"
        lines.append(s)
    return f"{name}（{c.get('lcsc')}）引脚说明：" + "；".join(lines) + "。接线时请以手册外围要求为准，别凭经验把电源脚直接短接。"


def query_terms_for(c: dict) -> list[str]:
    cat = str(c.get("category") or "")
    name = str(c.get("name") or "")
    out = []
    if cat and cat not in ("电阻", "电容", "电感"):
        out.append(cat)
    # 用型号主体（去掉括号/后缀封装修饰）
    base_name = name.split()[0].split("(")[0]
    if len(base_name) >= 2:
        out.append(base_name)
    if cat:
        out.append(cat)
    # 去重保序
    seen, res = set(), []
    for q in out:
        if q and q not in seen:
            seen.add(q)
            res.append(q)
    return res[:3] or [name]


def main():
    tok = AutoTokenizer.from_pretrained(TOK_DIR)
    cards = []
    for p in sorted((ROOT / "data" / "comp_kb").glob("*.json")):
        if p.name in ("families.json",):
            continue
        try:
            c = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if c.get("lcsc") and c.get("name") and p.stem.upper().startswith("C"):
            cards.append(c)
    print(f"加载 KB 卡 {len(cards)} 张")

    records = []
    seen_final = set()

    def emit(suffix: str, lcsc: str, kind: str, user_txt: str, turns: list[tuple], final_txt: str):
        norm = final_txt  # 仅去掉完全逐字重复的回答，保留不同中文问法的多样性
        if norm in seen_final:
            return
        seen_final.add(norm)
        rid = f"kbtraj#{lcsc}#{suffix}"
        split = "val" if int(hashlib.sha1(lcsc.encode()).hexdigest()[:8], 16) % 10 == 0 else "train"
        msgs = [{"role": "system", "content": SYS_KB}, {"role": "user", "content": user_txt}]
        for acts, obs_list in turns:
            push_turn(msgs, acts, obs_list)
        msgs.append({"role": "assistant", "content": "FINAL: " + final_txt})
        enc = encode_multiturn(tok, msgs, 1280)
        if enc is None:
            return
        records.append({
            "task_type": "AGENT_KB", "id": rid, "board_uuid": None, "split": split,
            "images": [], "messages": msgs, "loss_mask": "assistant_only",
            "meta": {"lcsc": lcsc, "kind": kind, "tokens": len(enc["input_ids"]), "verifier": "local_kb_card_fields"},
        })

    for c in cards:
        lc = c["lcsc"]
        nm = c.get("name") or lc
        # 1) 直接查规格（用户给了料号）
        u1_opts = [
            f"{lc} 这颗料的外围电路怎么配？引脚和必须接的电容电阻说下。",
            f"帮我核对 {lc} 的原理图接法：有哪些关键引脚和外围参数要求？",
            f"准备画包含 {lc} 的原理图，先告诉我它的引脚定义和手册外围要求。",
        ]
        turns1 = []
        t1, o1 = run_tool("get_component_spec", {"lcsc": lc})
        turns1.append((t1, o1))
        s_full = summarize_card(c)
        for i, u1 in enumerate(u1_opts):
            emit(f"direct_{i}", lc, "lcsc_direct_spec", u1, turns1, s_full)

        # 2) 按功能搜索再查规格（用户只给功能描述）
        qs = query_terms_for(c)
        if qs:
            q = qs[0]
            u2_opts = [f"我想做「{q}」相关电路，本地库里有合适的器件吗？选一个说明接法。",
                       f"帮我找个能做 {q} 的芯片/器件型号，并给出它的典型外围配置。"]
            ts, os_ = run_tool("search_component", {"query": q, "limit": 3})
            turns2 = [([{"tool": "search_component", "args": {"query": q, "limit": 3}}], os_)]
            turns2.append(([{"tool": "get_component_spec", "args": {"lcsc": lc}}], o1))
            for i, u2 in enumerate(u2_opts):
                emit(f"search_{i}", lc, "search_then_spec", u2, turns2, s_full)

        # 3) 踩坑问答
        if c.get("common_mistakes") or c.get("design_rules"):
            u3_opts = [f"{nm} 画原理图最容易接错哪些脚？有什么手册硬性要求？",
                       f"设计 {lc} 的外围时有哪些常见错误要避免？"]
            for i, u3 in enumerate(u3_opts):
                emit(f"mistake_{i}", lc, "pitfall_rules", u3, turns1, summarize_mistakes(c))

        # 4) 具体引脚查询
        pins = c.get("pins") or {}
        pkeys = sorted(pins, key=lambda k: (0, int(k)) if str(k).isdigit() else (1, str(k)))
        note_keys = [k for k in pkeys if isinstance(pins[k], dict) and pins[k].get("note")]
        pick = (note_keys[:3] if len(note_keys) >= 2 else pkeys[:3])
        if pick:
            u4 = f"{lc} 的 {'、'.join(pick)} 脚分别是干什么的，应该怎么接？"
            emit("pins_0", lc, "pin_lookup", u4, turns1, summarize_pins(c, pick))

    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    n_train = sum(1 for r in records if r["split"] == "train")
    toks = [r["meta"]["tokens"] for r in records]
    print(f"已写入 {OUT}: total={len(records)} train={n_train} val={len(records)-n_train} "
          f"tokens min/avg/max={min(toks) if toks else 0}/{sum(toks)//max(1,len(toks))}/{max(toks) if toks else 0}")


if __name__ == "__main__":
    main()

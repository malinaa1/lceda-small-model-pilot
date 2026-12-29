"""把模型输出解析成"选择"，并对病态追问做确定性截断。

为什么需要这一层
----------------
模板范式的合法输出只有三种：
    {"template": "...", "params": {...}}   /   {"ask": "..."}   /   {"refuse": "..."}

4B 在贪心解码下偶尔会陷进**语义循环**。最典型的是"把板子上所有电阻都改成 10k"
这种缺上下文的短指令：模型正确判断应该追问，但会一直问下去 ——
"截止电压是多少？截止频率是多少？截止衰减多少 db？截止相移要求几个度以内？……"
每一句都不同，所以 `no_repeat_ngram_size` 拦不住（它只管字面 n-gram），
最后 JSON 没闭合 → 整条对话判死（v7 的 H14 就是这样）。

这不是电路错误，是**格式错误**。按本项目既定分工（模型只提议、代码裁决），
在解析层把它收敛成合法的 ask 是正确做法，但必须守住三条：
  1. 只截短、不新增 —— 绝不替模型编一个它没说的问题；
  2. 追问最多保留 `MAX_ASK_CLAUSES` 句 —— 一次澄清不该抛出一串问题；
  3. 截断后重新序列化成合法 JSON，并标 `repaired=True`，让上层知道这不是原样输出。

只对 `ask` 做抢救。`template` 的 JSON 若被截断，参数可能缺项，
截断即不可信 —— 那种情况必须判失败，不能猜。
"""

from __future__ import annotations

import json
import re

MAX_ASK_CLAUSES = 2

_ASK_HEAD = re.compile(r'"ask"\s*:\s*"', re.S)


def _strip_fence(text: str) -> str:
    t = text.strip()
    if "```" in t:
        for part in t.split("```"):
            p = part.strip()
            if p.startswith("json"):
                p = p[4:].strip()
            if p.startswith("{"):
                return p
    return t


def _loads_any(t: str) -> dict | None:
    try:
        o = json.loads(t)
        if isinstance(o, dict):
            return o
    except Exception:
        pass
    i, j = t.find("{"), t.rfind("}")
    if i >= 0 and j > i:
        try:
            o = json.loads(t[i:j + 1])
            if isinstance(o, dict):
                return o
        except Exception:
            pass
    return None


def split_clauses(value: str) -> list[str]:
    """按问号切句并保留问号；没有问号就按句号切。"""
    parts = re.findall(r"[^？?。]*[？?。]", value)
    rest = value[len("".join(parts)):]
    if rest.strip():
        parts.append(rest)
    return [p for p in (x.strip() for x in parts) if p]


def repair_ask_value(value: str) -> tuple[str, bool]:
    """把过长的追问截到前 MAX_ASK_CLAUSES 句。返回 (新值, 是否改动)。"""
    v = value.strip()
    if not v:
        return v, False
    clauses = split_clauses(v)
    if len(clauses) <= MAX_ASK_CLAUSES:
        return v, False
    return "".join(clauses[:MAX_ASK_CLAUSES]).strip(), True


def _salvage_ask(raw: str) -> dict | None:
    """从截断的输出里只有 ask 值得救：抓 "ask": "… 之后的剩余全文。"""
    m = _ASK_HEAD.search(raw)
    if not m:
        return None
    tail = raw[m.end():]
    # 去掉可能存在的结尾引号/花括号，以及转义残留
    tail = tail.replace('\\"', '"').replace("\\n", " ")
    tail = tail.split('"}')[0]
    tail = tail.rstrip('"{ \n\r\t')
    if not tail.strip():
        return None
    val, changed = repair_ask_value(tail)
    return {"ask": val, "repaired": True, "repaired_changed": changed}


def parse_choice(raw: str) -> tuple[dict | None, str]:
    """返回 (选择 dict, 错误说明)。dict 里可能带 repaired 标记。

    成功时 dict 形如 {"template":..,"params":..} / {"ask":..} / {"refuse":..}，
    并附加 `repaired` (bool) 说明是否经过抢救/截断。
    """
    if not raw or not raw.strip():
        return None, "空输出"
    t = _strip_fence(raw)
    obj = _loads_any(t)
    if obj is not None:
        kind_ok = ("template" in obj) or ("ask" in obj) or ("refuse" in obj)
        if not kind_ok:
            return None, "JSON 里没有 template/ask/refuse 任一字段"
        obj = dict(obj)
        obj["repaired"] = False
        if "ask" in obj and isinstance(obj["ask"], str):
            val, changed = repair_ask_value(obj["ask"])
            if changed:
                obj["ask"] = val
                obj["repaired"] = True
        return obj, ""
    salv = _salvage_ask(t)
    if salv is not None:
        return salv, ""
    return None, "输出里没有可解析的 JSON 对象"


if __name__ == "__main__":
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    samples = [
        r'{"template":"single_ldo_with_indicator","params":{}}',
        r'{"ask":"要修改的是哪一块板？供电域还是信号域？截止频率是多少？截止衰减多少db？截止阻抗几欧？"}',
        r'{"ask":"要修改的是哪一块板？供电域还是信号域？截止频率是多少？截止衰减多少db？截止阻抗和负载阻抗分别是几欧姆？截止相移要求几个度以内？截止纹波幅度限制在什么范围？',
        r'{"refuse":"开关电源超出能力边界。"}',
        r'{"template":"dual_led_555_pot","params":{"r1":"10k"}',
    ]
    for s in samples:
        o, e = parse_choice(s)
        print("-" * 60)
        print("in :", s[:90])
        print("out:", json.dumps(o, ensure_ascii=False) if o else f"失败: {e}")

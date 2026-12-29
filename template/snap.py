"""把一个"看起来对但写法不对"的模板名吸附到库里的真实 id。

为什么要它
----------
模板选择范式里，模型的职责只是"提议用哪个模板"，裁决权在确定性层。
实测（v8 holdout H09，2026-12-30）：模型输出 `liion_charger_3v3Guard` ——
下划线被写成了驼峰，语义完全正确，但精确字符串比对判成 lib_miss（真错误）。
这类"拼写噪声"不该记在模型能力账上，也不该靠再训一轮去纠字面。

吸附规则（从严到宽，命中即返回，都可解释）：
    1. 完全一致
    2. 忽略大小写一致
    3. 只保留字母数字后一致      liion_charger_3v3Guard -> liioncharger3v3guard
    4. 唯一前缀/包含关系          liion_charger_3v3 -> liion_charger_3v3_guard
    5. 唯一别名命中（aliases.json 的值表）
    6. 否则返回 None —— 绝不"猜一个最像的"，宁可判 miss 让人看见。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB_DIR = ROOT / "template" / "library"
ALIAS_FILE = ROOT / "template" / "aliases.json"

_NORM_RE = re.compile(r"[^a-z0-9]")


def _norm(s: str) -> str:
    return _NORM_RE.sub("", (s or "").lower())


def library_ids() -> set[str]:
    return {p.stem for p in LIB_DIR.glob("*.json")}


def _aliases() -> dict[str, list[str]]:
    try:
        return json.loads(ALIAS_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def snap(raw: str, lib_ids: set[str] | None = None) -> tuple[str | None, str]:
    """返回 (吸附后的库 id 或 None, 命中的规则名)。"""
    ids = lib_ids if lib_ids is not None else library_ids()
    if not raw:
        return None, "empty"
    if raw in ids:
        return raw, "exact"
    low = raw.strip().lower()
    for i in ids:
        if i.lower() == low:
            return i, "casefold"
    n = _norm(raw)
    for i in ids:
        if _norm(i) == n:
            return i, "alnum"
    # 唯一前缀 / 包含（太短的串容易撞车，要求归一化后至少 6 个字符）
    cand = []
    if len(n) >= 6:
        cand = [i for i in ids if (i.startswith(n) or n.startswith(_norm(i))
                                   or n in _norm(i) or _norm(i) in n)]
    if len(cand) == 1:
        return cand[0], "prefix"
    # 别名表：只认归一化后至少 5 个字符的别名，否则 "en" 这种两字母会撞上任何含 en 的串
    if n:
        hit = []
        for tpl, words in _aliases().items():
            if tpl not in ids:
                continue
            for w in words:
                wn = _norm(w)
                if len(wn) >= 5 and wn in n:
                    hit.append(tpl)
                    break
        hit = list(dict.fromkeys(hit))
        if len(hit) == 1:
            return hit[0], "alias"
    return None, "no_match"


if __name__ == "__main__":
    import sys

    for arg in sys.argv[1:] or ["liion_charger_3v3Guard", "breath555_typec_lion",
                               "dual_led_555_pot", "sensor_acquire_board"]:
        print(arg, "->", snap(arg))

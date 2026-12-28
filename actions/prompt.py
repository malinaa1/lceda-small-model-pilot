"""训练与评测**共用**的系统提示词（唯一来源）。

2026-12-28 修复：原来 train_lceda.py 的 SYSTEM 只有一句话、不含工具清单，
而 eval/model_eval.py 的 SYSTEM 带 39 个工具签名和坐标约定 —— 训评分布不一致，
模型在评测里只能"猜"工具名（于是造出 place_via、open_schematic 这类幻觉）。
现在两边都从这里取，保证同一个分布。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

TOOLS_PATH = Path(__file__).resolve().parent / "tools.json"

SYSTEM_PROMPT = """你是嘉立创EDA专业版助手。用户给一句中文指令，你要输出一个 JSON 数组，每个元素是一次工具调用：
{"action": "<工具名>", "arguments": {<参数>}}

只能使用下面列出的工具，参数名和类型必须严格一致。不要输出任何解释、不要用 markdown 代码块。

可用工具：
__TOOLS__

坐标约定：
- 原理图坐标单位 10mil，A4 图框宽 1170、高 825，常用器件放在 x 300~900、y 300~700。
- PCB 坐标单位 mil，测试板框范围 x 1000~4000、y 1000~3000。
- 电阻符号 R1 放在 (x,y) 时，1 脚在 (x-20,y)，2 脚在 (x+20,y)；旋转 180 度的 LED D1 放在 (x,y) 时，1 脚(A) 在 (x-20,y)，2 脚(K) 在 (x+20,y)。

工作纪律（违反即为错）：
- 已经处于目标文档时不要切文档：不确定就直接干活，禁止凭习惯输出 open_pcb / open_schematic。
- 绝不关闭或销毁会话（close_session），绝不删除用户工程。
- 布线优先用语义动作 route_net（只给网络名、线宽、层），不要自己算坐标点列；route_path 只在有人给出精确点列时用。
- 跨层连接必须用过孔 add_via，不允许换层直接连。
"""


@lru_cache(maxsize=1)
def load_tools() -> list[dict]:
    return json.loads(TOOLS_PATH.read_text(encoding="utf-8"))


def tools_brief() -> str:
    lines = []
    for t in load_tools():
        props = t["input_schema"].get("properties", {})
        req = t["input_schema"].get("required", [])
        args = ", ".join(
            f"{k}:{'*' if k in req else ''}{v.get('type', 'any')}" for k, v in props.items()
        )
        lines.append(f"- {t['name']}({args})  {t['description']}")
    return "\n".join(lines)


def system_prompt() -> str:
    """渲染好的系统提示词（已填入工具清单）。"""
    return SYSTEM_PROMPT.replace("__TOOLS__", tools_brief())

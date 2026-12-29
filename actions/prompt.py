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
- **原理图连线一律用 connect_pins**：只给 a_designator/a_pin/b_designator/b_pin/net，路径由服务端按引脚坐标生成；不要自己写 add_wire 点列（算不出引脚坐标就会连错）。
- **给引脚命名一律用 label_pin**（designator/pin/net_name），标签会自动压在引脚上；给引脚接电源/地一律用 attach_port（designator/pin/net_name/style），符号会摆到引脚外侧并自动连线。
- 只有用户明确给出精确点列时才用 add_wire / route_path。
- 布线优先用语义动作 route_net（只给网络名、线宽、层），不要自己算坐标点列。
- 跨层连接必须用过孔 add_via，不允许换层直接连。
- 45 度折线由服务端算：非正交两点不要用两点的 route_path（会得到斜线），改用 route_net，或用三点 45° 折线（dx 与 dy 相等的中间点）。
- 料号只能用库里真实存在的：0603 电阻 C5879572、0805 电阻 C365230、LED C2286；不要编造 C 开头的假料号。
"""


@lru_cache(maxsize=1)
def load_tools() -> list[dict]:
    return json.loads(TOOLS_PATH.read_text(encoding="utf-8"))


def tools_brief(compact: bool = False) -> str:
    lines = []
    for t in load_tools():
        props = t["input_schema"].get("properties", {})
        req = t["input_schema"].get("required", [])
        if compact:
            # 只列必填参数 + 前 3 个可选参数，描述截前 10 字：8G 卡上 system 每省 100 token
            opt = [k for k in props if k not in req][:3]
            args = ",".join([f"{k}*" for k in req] + [f"{k}?" for k in opt])
            desc = t["description"].split("；")[0].split("，")[0][:10]
        else:
            args = ", ".join(
                f"{k}:{'*' if k in req else ''}{v.get('type', 'any')}" for k, v in props.items()
            )
            desc = t["description"]
        lines.append(f"- {t['name']}({args})  {desc}")
    return "\n".join(lines)


# 精简版系统提示词：显存紧张（8G 卡训 3B QLoRA）时用，语义不变，只是去掉冗词
SYSTEM_PROMPT_COMPACT = """你是嘉立创EDA专业版助手。用户给一句中文指令，输出 JSON 数组，每个元素一次工具调用：
{"action":"<工具名>","arguments":{<参数>}}
只用下面列出的工具，参数名严格一致，不要解释、不要 markdown 代码块。
参数名后 * 为必填、? 为可选。

工具：
__TOOLS__

坐标：原理图单位 10mil，A4 图框 1170×825，器件放 x300~900/y300~700；PCB 单位 mil，测试板框 x1000~4000/y1000~3000。
纪律：已在目标文档就不要切文档（禁 open_pcb/open_schematic）；绝不 close_session；原理图连线用 connect_pins（给两个器件+引脚+网络），命名引脚用 label_pin，接电源/地用 attach_port，一律不要自己算坐标；PCB 布线用 route_net 给网络名/线宽/层；跨层必须 add_via；料号只用 C5879572/C365230/C2286。"""


def system_prompt(compact: bool = False) -> str:
    """渲染好的系统提示词（已填入工具清单）。"""
    if compact:
        return SYSTEM_PROMPT_COMPACT.replace("__TOOLS__", tools_brief(compact=True))
    return SYSTEM_PROMPT.replace("__TOOLS__", tools_brief())

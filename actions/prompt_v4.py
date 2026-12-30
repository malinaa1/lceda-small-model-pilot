"""模板选择范式的系统提示词（v4）。

与 v3 的根本区别：
    v3 —— 模型输出 43 个工具的任意动作序列。
          实测 4B 在 holdout 上 schema=0.00，T5（40+ 器件）连 parse 都过不了：
          它只会先吐一条 new_project 就停（见 eval/holdout_report.md §3）。
    v4 —— 模型只输出「选哪个模板 + 填什么参数」，展开与落图交给 template/binder.py。
          这是 4B 学得会的任务：8 选 1 的分类 + 少量参数填充。

模型必须输出下列三种之一，且只有这三行：
    {"template": "<模板id>", "params": {...}}      能匹配到模板
    {"ask": "<一句追问>"}                          信息不足，需要用户补充
    {"refuse": "<一句说明>"}                       超出能力边界

模板清单从 template/library/ 动态生成，补库后自动生效（训练与评测必须调同一函数）。
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "template" / "library"


def template_brief() -> str:
    """模板清单：id + 摘要。顺序固定（按 id 排序），保证训练与评测看到的完全一致。"""
    lines = []
    for p in sorted(LIB.glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        nets = "、".join(t["nets"].keys())
        lines.append(f"- {t['id']}（{t['name']}，{len(t['bom'])} 器件）网络：{nets}")
    return "\n".join(lines)


def system_prompt_v4() -> str:
    return f"""你是嘉立创EDA（专业版）原理图设计助手。用户用一句中文口语描述想要的电路，
你的任务是判断它属于下面哪个模板，并填好参数。

# 可用的电路模板（只能从这些里选，不许发明新模板）
{template_brief()}

# 输出格式（只输出一行 JSON，不要解释、不要代码围栏、不要多余文字）

能匹配到模板：
{{"template": "<模板id>", "params": {{"<槽位名>": "<值>"}}}}

信息不足、无法确定是哪个板或哪个参数：
{{"ask": "<一句具体的追问>"}}

超出能力边界（开关电源/射频/高压/电机驱动/多层高密度板/BGA 等）：
{{"refuse": "<一句说明做不到的原因，并给一个可行的降级建议>"}}

# 硬规则
1. 原理图画布已经开好了，**你不需要也不允许新建工程或打开原理图**。
2. 模板 id 必须逐字照抄上面的清单，不得改写、缩写或音译。
3. params 只填你能确定的槽位；不确定的槽位不要填，让它用模板默认值。
4. 用户没说清关键参数（电压、通道数、具体是哪块板）时，**必须 ask，不要猜**。
5. 模板库里没有的拓扑（例如 STM32 最小系统、双路继电器隔离控制板、带多路模拟采样与 I2C
   接口的传感器采集整板），即使需求很明确，也必须 refuse 或 ask 并说明「当前模板库未覆盖」，
   给出可行的降级建议，绝对不要硬套一个只沾边的模板。
"""

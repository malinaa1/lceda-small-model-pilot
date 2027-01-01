# -*- coding: utf-8 -*-
"""模板选择专用紧凑 system prompt（训练与推理必须共用此函数，保证训推一致）。

背景：system_prompt_v4() 包含全部工具与动作说明，约 2700 字符（超 max_len 1280），
导致 template_sft_v4 67 条样本在 4B 训练中 100% 被超长过滤跳过。
本函数只保留「模板 id + 一句话功能 + 输出 JSON schema」，压到 ~1100 字符（~600 token）。
"""
import re
from actions.prompt_v4 import system_prompt_v4


def template_select_prompt_compact() -> str:
    full = system_prompt_v4()
    items = []
    for line in full.splitlines():
        s = line.strip()
        if s.startswith("- ") and "（" in s:
            # 去掉尾部「网络：...」长列表
            s = re.sub(r"\s*网络：.*$", "", s)
            items.append(s)
    body = "\n".join(items)
    return (
        "你是嘉立创EDA电路模板选择助手。根据用户中文电路需求，只从下列模板中选最匹配的一个，并填参数。\n"
        "可选模板（格式：模板id（功能））：\n" + body + "\n"
        "只输出紧凑JSON，不要解释：{\"template\":\"模板id\",\"params\":{...参数键值...}}；"
        "若无需参数params为{}；若用户需求不属于任何模板，输出{\"template\":\"refuse\",\"params\":{}}。"
    )


if __name__ == "__main__":
    s = template_select_prompt_compact()
    print("compact system chars:", len(s))

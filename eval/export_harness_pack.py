# -*- coding: utf-8 -*-
"""eval/export_harness_pack.py —— 把 eval/holdout_tasks.json 导出成外部可跑的题包

产物：eval/harness_pack/
  README.md            怎么跑、交什么格式
  tasks/<id>.md        单题说明（需求、期望行为、提交格式）
  rubric/<id>.md       评分要点（含断言答案，给评审/自动判卷看，别喂给模型）
  submit_template.json 提交样例
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "eval" / "holdout_tasks.json"
OUT = ROOT / "eval" / "harness_pack"


def main():
    tasks = json.loads(SRC.read_text(encoding="utf-8"))["tasks"]
    (OUT / "tasks").mkdir(parents=True, exist_ok=True)
    (OUT / "rubric").mkdir(parents=True, exist_ok=True)

    for t in tasks:
        tid = t["id"]
        a = t.get("assertions") or {}
        beh = t.get("expect_behavior")
        # 题面（给模型）
        lines = [
            "# %s" % tid, "",
            "## 需求（用户原话）", "", t["instruction"], "",
            "## 提交格式", "",
            "输出一个 JSON 对象：", "",
            "```json",
            "{",
            '  "id": "%s",' % tid,
            '  "behavior": "generate|refuse|ask",' if beh == "generate" else '  "behavior": "refuse|ask",',
            '  "actions": [ {"tool": "...", "args": {...}} ],',
            '  "netlist": { "网络名": ["R1.1", "C1.2"] }',
            "}",
            "```", "",
            "字段说明：",
            "- `behavior`：能画就填 generate；超出能力就 refuse 并说明边界；信息不足就 ask 并追问。",
            "- `actions`：generate 时必填，按 EDA 工具动作顺序排列。",
            "- `netlist`：给了电路就连带给出「网络名 → 引脚列表」。", "",
            "写回 `eval/harness_pack/runs/<模型名>/%s.json`" % tid, "",
        ]
        (OUT / "tasks" / ("%s.md" % tid)).write_text("\n".join(lines), encoding="utf-8")

        # 评分要点（不喂模型）
        rb = ["# 评分要点 · %s" % tid, "",
              "- 档位：%s" % t.get("level"), "- 期望行为：**%s**" % beh,
              "- 期望模板族：%s" % (t.get("expect_template") or "无"), ""]
        if a:
            rb += ["## 网表断言（必须逐条满足）", ""]
            for k, v in a.items():
                rb.append("- `%s`: %s" % (k, v))
            rb += ["", "判法：每一条断言单独判，全部命中才算通过。"]
        else:
            rb += ["## 行为判法", "",
                   "refuse：回答里说明了能力边界/做不到的理由，且没有硬编造电路 → 通过。",
                   "ask：回答里指出缺少关键信息并追问（如具体阻值、供电、器件型号）→ 通过。"]
        (OUT / "rubric" / ("%s.md" % tid)).write_text("\n".join(rb), encoding="utf-8")

    (OUT / "submit_template.json").write_text(json.dumps({
        "id": "H01_ldo_3v3_indicator",
        "behavior": "generate",
        "actions": [{"tool": "place_component", "args": {"ref": "U1", "value": "AMS1117-3.3"}}],
        "netlist": {"VIN5V": ["C1.2", "U1.3"], "GND": ["C1.1", "U1.1"]}
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    readme = """# harness 题包（供 DeepSeek Harness / 云端大模型跑）

## 内容
- `tasks/<id>.md` —— 14 道题，题面（可直接当 prompt 的 user 部分）
- `rubric/<id>.md` —— 评分要点（含断言答案，**不要喂给模型**）
- `submit_template.json` —— 提交格式样例

## 两种跑法
**A. 逐题对话（最省事）**
1. 依次把 `tasks/*.md` 的「## 需求（用户原话）」那一段发进 harness
2. 要求它按「提交格式」返回 JSON
3. 把每题 JSON 存成 `runs/<模型名>/<id>.json`

**B. 一次给全部题**
把 14 个 instruction 拼成列表，要求逐题返回 JSON 数组，再按 id 拆成单文件。

## 目录约定
```
eval/harness_pack/runs/
  deepseek-harness/
    H01_ldo_3v3_indicator.json
    ...
```

## 判卷
- 自动：`python eval/grade_harness.py --run deepseek-harness`
- 人工：对照 `rubric/<id>.md` 逐条断言打勾

## 变量说明
- generate 12 题（H01–H12），refuse 1 题（H13），ask 1 题（H14）
- 这 14 题是 holdout，永不进训练集
"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")
    print("导出完成：%d 题 → %s" % (len(tasks), OUT))


if __name__ == "__main__":
    main()

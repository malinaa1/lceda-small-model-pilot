# harness 题包（供 DeepSeek Harness / 云端大模型跑）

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

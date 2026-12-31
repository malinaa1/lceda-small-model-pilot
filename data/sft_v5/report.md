# dataset_v5 构造报告

- 板数：505（去重后）
- 样本：3191，train 2809 / val 382
- 超 1280 丢弃：0；反背诵丢弃：0

| task_type | 条数 |
|---|---|
| KNOW | 1076 |
| VLM | 2103 |
| EDGE | 12 |

备注：TEMPLATE 复用旧的模板选择数据集（未在本脚本重建）；AGENT 由轨迹脚本另行生成，见 data/traj_v1.jsonl。

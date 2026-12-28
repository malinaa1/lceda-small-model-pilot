# 上一阶段训练工作记录（归档）

归档日期：2026-12-27
归档范围：Qwen2.5-VL-3B 通用能力训练与基准测试

## 关键结论

1. 当前默认最优模型是**原版底座** `Qwen2.5-VL-3B-Instruct`。
2. Stage 1 训练得到的 `best_adapter_v3` 在代码基准上普遍低于底座约 10 个百分点，ChartQA 略低，仅在 MMMU Accounting / Art 上小幅领先，且样本量不足，不能作为更强模型对外使用。
3. 项目已实现 guard 信号接入训练循环，后续保留/回滚应以真实探针为准。

## 保留的模型与数据

- `artifacts/base_model_v3`：当前底座模型。
- `artifacts/best_adapter_v3`：Stage 1 最佳 Adapter，仅作实验产物保留。
- `data/dataset_v3.jsonl`、`dataset_stage1.jsonl`、`dataset_p3.jsonl`、`dataset_e2.jsonl`。
- `data/benchmarks`：MMMU、MathVista、ChartQA、HumanEval、MBPP 等公开基准材料。
- `docs` 中的各阶段报告。

## 公开基准结果（Stage 1 后，抽样）

| 测试集 | 样本 | 底座 | Adapter |
|---|---:|---:|---:|
| MMMU Accounting | 30 | 37.0% | 46.7% |
| MMMU Art | 30 | 53.0% | 56.7% |
| MathVista testmini | 50 | 10.0% | 12.0% |
| ChartQA test | 50 | 60.0% | 56.0% |
| HumanEval | 30 | 90.0% | 80.0% |
| HumanEvalPlus | 30 | 83.0% | 73.3% |
| MBPP Sanitized | 30 | 60.0% | 50.0% |
| MBPPPlus | 30 | 50.0% | 46.7% |

## 本次清理记录

- 删除空的旧模型目录：`adapters`、`adapters_v2`、`base_model`、`best_adapter`、`best_adapter_v2`。
- 删除 Stage 1 中间轮次 checkpoint 目录 `artifacts/adapters_v3`，约 4.1 GB；`best_adapter_v3` 已单独保留。
- 将 48 个一次性 patch / 下载 / 启动 / 检查脚本移入 `_archive/legacy_scripts_20261227/`。
- 清理项目与虚拟环境中的 `__pycache__` 缓存。


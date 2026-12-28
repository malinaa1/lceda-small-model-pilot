# LCEDA Small Model Pilot

训练一个本地小模型（Qwen2.5-VL-3B + QLoRA），通过嘉立创EDA专业版官方 CLI / MCP 完成原理图和 PCB 操作。项目不追求“像素级 GUI 控制”，而是把模型限定为输出高层动作，画图、导入、检查全部交给确定性的动作层和验证器。

## 为什么这样做

- 3B 模型直接生成底层 JS 或 Tcl 脚本不稳定，类型错误多。
- 把模型输出缩短为“工具名 + 参数”，脚本生成与校验交给确定性服务端，已经被 AutoEDA 等公开工作证明有效。
- 训练回滚和最终验收只认真实 EDA 结果（DRC、几何检查），不看合成分数。

## 目录

- `actions/`：高层动作层。`tools.json` 定义工具，`executor.py` 调用 lceda-pro，`scripts/` 存放每个动作的 JS 实现。
- `actions/verifier.py`：PCB 工程化验证器。
- `actions/guard_gate.py`：训练与评测闸门。
- `actions/exporter.py`：把 EDA 返回的文件数据落盘，免弹保存对话框。
- `eval/`：真实 EDA 动作序列回放评测。
- `docs/`：方案、复盘与需求文档。
- `PLAN.md`：总体训练方案。

## 快速开始

1. 安装嘉立创EDA专业版 4.1.7x 及以上，确认 `lceda-pro doctor` 通过。
2. 复制 `actions/workspace.example.json` 为 `actions/workspace.json`，填入你的测试工程 UUID。
3. 用 `actions/executor.py` 调用动作，用 `actions/verifier.py` 做验证，用 `eval/runner.py` 回放评测任务。

## 当前状态

- M0 环境检查通过。
- M1 原理图与 PCB 核心动作已实现，闭环烟测通过。
- 闸门层、评测回放器、Gerber/BOM/STEP 导出已落地。
- 首个 LCEDA Adapter 已用 3 条真实 EDA 验证样本完成 QLoRA 烟测训练，结果见 `runs/lceda_train_report.json`。

## 目标

训练出的 Adapter 最终接回本地 agent 客户端，由用户通过自然语言驱动嘉立创EDA完成小规模、强约束、可验证的电路设计任务。单板优先，先证明可靠，再逐步提高复杂度。

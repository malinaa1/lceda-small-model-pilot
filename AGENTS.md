# AGENTS.md — 给未来 Agent / 新会话的入口

开工前请按顺序读：

1. `docs/PROJECT_CONSTRAINTS_AND_METHODS.md` — **项目方法 · 约束 · 记忆总账**（用户口述的方法论、硬约束、决策史、关键路径）。  
2. `PLAN_CURRENT.md` — 当前唯一权威执行路线（含自我对抗审查）。  
3. `docs/STRATEGY_E2E_DRAWING_20270101.md` — 最新破局点与方向（换尺子/换数据/定分工）。  
4. `reports/JOINT_BENCHMARK_REPORT.md` — 最新内外联合评测结果。

几条硬纪律速览（完整版总账里有）：

- 模型只输出工具动作 JSON；确定性服务端执行；只认真实 EDA 回读验收（DRC=0、网表一致、无飞线）。
- 绝不关闭豆包进程/窗口；桌面 EDA 同一时刻只允许一个写进程；未授权不得修改用户原有工程；`PCB2` 基准板禁止破坏性实验。
- 训练前关浏览器/Word/EDA 释放内存（不关豆包），Windows 严禁 `PYTORCH_CUDA_ALLOC_CONF=expandable_segments`；`max_len 1280`、`r=8`、冻结 ViT。
- 错误样本/未过门禁/复读样本不得进正训练集；原理图须先按原厂手册改对并逐脚回读 100% 通过才可采轨迹。
- 用户要求：搞计划、弄方案、按优先度连续自动执行，不要说一句走一步；完成后截图复盘；进度同步 GitHub。
- Python 用 `D:\MOD\text\.venv\Scripts\python.exe`（工作目录 `D:\MOD\LCEDA-PILOT`），不要用 PowerShell 双引号内联复杂 `python -c`；本机 `Bash` 禁用，用 PowerShell。

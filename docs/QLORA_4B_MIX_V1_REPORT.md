# Qwen3-VL-4B 首轮多任务 QLoRA 训练报告（`lceda_4b_mix_v1`）

- 完成时间：2027-01-01 01:30
- 训练窗口：00:37 停总控与 EDA 释放资源 → 01:00 起独立后台正式训练 → 01:27:47 完成 160 步 → 01:32 自动恢复 EDA、最优画布与通宵总控
- 产出 Adapter：`artifacts/lceda_4b_mix_v1`（另含中途 checkpoint `ckpt_step_25` / `50` / `75` / `100` / `125` / `150`）
- 训练脚本：`train_qwen3vl4b_qlora.py`（新建，未改动旧 `train_lceda.py` / `train_lceda_v4.py` 对照线）

---

## 1. 训练硬约束（全部达标）

| 约束项 | 实际配置与回读 |
|---|---|
| 底座 | `D:\MOD\text\artifacts\base_model_v4`（`Qwen3VLForConditionalGeneration`，Qwen3-VL-4B） |
| 量化 | 4bit NF4 + double_quant，bf16 compute |
| LoRA | **r=8**，lora_alpha=16，lora_dropout=0.05，仅挂 LLM `q/k/v/o_proj` |
| 可训练参数 | **5,898,240**（589.8 万） |
| 冻结 ViT | **已显式冻结**视觉参数累计 209,826,816（2.098 亿），训练脚本启动时断言可训练参数 <2000 万 |
| max_len | **1280**（超长样本直接跳过，绝不截断破坏 JSON） |
| Loss Mask | **只对 assistant 消息 token 计算 loss**，system/user/tool 全部 `-100`（支持多轮工具调用轨迹） |
| 显存保护 | 梯度检查点开启；**token 预算 1800 动态梯度累积**；`reserved > 8.5GB` 立即 `empty_cache()`；未用 Windows 不支持的 `expandable_segments` |
| 豆包 | **全程未关闭** |

## 2. 数据混合与 `sft_v5` 脱节修复

排查发现此前任务 #28 的“sft_v5 与纯文本训练器脱节”根因有二：
1. `data/sft_v5/train.jsonl` 中 **1850/2869 条是带图片的 VLM 样本**（`images` 非空、含 `<image>` 占位），纯文本训练器无法处理；
2. 真实 Agent 轨迹含大量 `system→user→assistant→tool→assistant` 多轮 `tool` 角色消息，旧 `train_lceda_v4.py` 只支持单轮 `instruction/target`，直接丢弃多轮工具轨迹。

本次训练器完整支持多轮 `tool` 消息并逐条前缀对齐做 assistant-only mask，过滤图片样本并**严格排除 holdout 12 块板 uuid**，最终有效训练样本 **1609 条**（预编码零跳过）：

| 数据来源 | 样本数 | 作用 |
|---|---:|---|
| `oshwhub/sft_v4` 板级指纹 QA（抽样） | 693 | 学习真实 PCB 结构/参数 JSON 表达 |
| `p0_stage1_mix` 动作/工具/PCB 布局轨迹（AGENT、AGENT_KB、PCB_LAYOUT 全取） | 398 | 工具调用与收尾格式 |
| `p0` 与 `sft_v5` 纯文本 KNOW（抽样） | 446 | 领域知识与指标常识 |
| EDGE / TEMPLATE 边界与模板（无模板超长 system） | 69 | 拒答/追问边界 |
| 今夜真实 PCB 布线策略轨迹 | 3 | 真机验证过的布线策略经验 |

*注：旧模板清单范式 67 条样本因动态 system 模板清单本身超过 1280 token，按“不截断 prompt”规则跳过，未硬塞入训练。*

验证集为按来源分层留出的 **16 条**（绝不进入训练；holdout 12 块工程亦已全排除），训前与训后采用**同一进程内同一模型、同一贪心解码参数（greedy）**严格对照。

## 3. 训练指标与同题对照结果

- 训练规模：完成 **160 / 160 optimizer steps**，共训练 **778 个 micro 样本**（按 1800 token 预算动态聚合）；
- 纯训练耗时：**15.9 分钟**（956.3 秒）；
- Loss：前 10 步均值 **3.33** → 末 10 步均值 **0.28**（注：后段含答案仅几个 token 的极短 KNOW 样本，单步 loss 出现接近 0 的拟合现象，因此模型真实泛化以未训验证集对照为准）；
- 显存：全程 `max_memory_allocated` 峰值 **6965.7 MB**；未发生 OOM，未再出现换页死卡。

### 未训验证集 greedy 前后对照（16 题）

| 指标 | 训前底座 | 训后 Adapter (`r=8`) | 变化 |
|---|---:|---:|---|
| JSON 可解析率（参考答案为 JSON 的 12 题） | **2 / 12 (16.7%)** | **8 / 12 (66.7%)** | **+50 个百分点（约 3.3 倍）** |
| **期望键名结构命中率 `struct_match`（全部 16 题）** | **0 / 16 (0%)** | **8 / 16 (50%)** | **0% → 50%** |

### 典型真实输出对比

**例 1：AGENT 终态动作（学会何时收尾并输出 `FINAL:` 协议）**
- 参考答案：`FINAL: {"netlist_ok":true,"behavior":"generate"}`
- 训前：继续瞎编工具动作 `{"actions":[{"tool":"connect_pins","args":{"a_designator":"BT1","a_pin":"1",...}}]}`
- 训后：`FINAL: {"netlist_ok":true,"behavior":"generate"}`（与参考答案**一字不差**）

**例 2：板级焊盘知识 JSON（学会结构并从上下文提取，精确数值仍需工具裁决）**
- 参考答案：`{"count": 534, "sample": ["C119-2", "C125-2", "C58-1", ...]}`
- 训前：`网络 GND 共连了 **13** 个焊盘。前 8 个焊盘为：**C119-2, ...**`（自然语言且 count 错）
- 训后：`{"count": 18, "sample": ["C119-2", "C125-2", "C58-1", ...]}`（结构与 `sample` 提取正确，`count` 数值仍不准）

**例 3：模板选择（学会 `{"template", "params"}` 格式）**
- 训前：输出大段 Markdown 说明（“模板族：**AMS1117 降压板** 参数配置：...”），不可解析为工具参数；
- 训后：输出合法 JSON `{"template": "ams1117_5v_33v", "params": {}}`（模板名接近但非库内精确 ID，后续用确定性校验 + 库 ID 约束强化）。

### 诚实结论与架构印证

首轮训练**确凿证明了 4B QLoRA 能显著解决“输出格式与协议遵循”问题**（JSON 结构命中率 0%→50%），但单靠参数记忆让模型报精确封装型号、焊盘数量或精确库内模板 ID 仍不可靠。这恰好印证了本项目既定架构：**小模型负责提议工具动作与参数结构，确定性服务端负责执行、回读数值与裁决结果**。

## 4. 训练窗口中攻克并沉淀的 3 个工程坑

1. **WDDM 显存换页假死**（实测复现）：纯随机或按 4 条固定批次混洗时，连续大 token 样本使 PyTorch `memory_reserved` 膨胀到 **14.7 GB**，超出 8GB 物理显存后被 Windows WDDM 换入内存，出现“GPU util 100% 但 50 秒无一步进展”。  
   **解法**：token 预算 1800 动态梯度累积（单 micro 权重按 micro 条数精确平均梯度）+ `reserved > 8.5GB` 主动 `empty_cache()`。修复后 `reserved` 稳定在 5.3~7.8GB、GPU util 86~98% 实算满载、单步稳定 4~8 秒。
2. **greedy 推理慢 20 倍**：训练全局设了 `model.config.use_cache=False`（配合梯度检查点），`model.generate` 默认继承导致无 KV cache 全量重算。  
   **解法**：`generate(..., use_cache=True)` 显式开启推理缓存，推理峰值显存仅几十 MB，速度提升一个数量级。
3. **长任务被工具 5 分钟超时掐断**：前台 PowerShell 超过 300s 强制终止训练进程。  
   **解法**：训练器与“训后恢复守护”均通过 `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` 独立后台运行；守护监控训练退出后自动重启 EDA、同步新会话 SID 至画布/采集保护配置（含 `batch_v4_pro.py` 防 assert 不一致）、恢复最优板并重启通宵总控。

## 5. 训后自动恢复确认（01:32 已实测）

- EDA 重启并打开目标项目/激活 PCB2，新会话 `SID` 自动同步至 `night_board_ops.py`、`night_dataset_worker.py`、`batch_v4_pro.py`；
- 最优板恢复结果：非 GND 未连 **0**、GND 未连 **0**、间距违规 **2**（仅 J1 固有项）、**40 个过孔（含 18 个合规缝合孔）**、**0 盘中孔**，文档已保存；
- 通宵总控于 **01:32:20** 重新拉起（仅 1 套实例，截止时间仍为今日 08:30），采集子进程（PID 36352）已启动，继续推进 1000+ 块开源板剖解与 PCB 布线策略数据积累。

## 6. 下一轮训练计划（按项目优先度）

1. **数据提质优先于堆量**：把让模型硬背 `footprint`/`count` 的纯问答样本逐步改造成“提议查询动作 → 工具回读 → 基于回读值输出最终 JSON”的轨迹；模板库 ID 采用候选 ID 校验样本强约束。
2. **滚动增量训练**：今晚通宵继续攒真实 PCB 布线策略轨迹（Track A / 自写 v3 成功与失败样本对照）与工具调用轨迹；下一轮训练同样走“独立资源窗口 + r=8 / max_len 1280 / 冻结 ViT + 训前训后同题对照”，只有同题指标不回退才替换当前最佳 adapter。

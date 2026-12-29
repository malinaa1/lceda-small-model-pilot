# 嘉立创EDA专用小模型训练方案（LCEDA Pilot）

创建日期：2026-12-27
状态：方案草案，等待下一步指示

## 1. 目标

在现有 `Qwen2.5-VL-3B-Instruct` 底座之上，训练一个专门操作**嘉立创EDA专业版（JLCEDA Pro）**的小模型 Adapter。能力范围明确包含**原理图绘制**和**PCB 设计**两段，模型不负责直接生成大量底层 JavaScript，而是负责：

1. 理解用户的电路设计意图；
2. 把意图拆解成 1 个或多个高层动作；
3. 输出标准化的动作调用（工具名 + 参数）；
4. 由工具层实际调用嘉立创EDA CLI / MCP 完成原理图或 PCB 操作；
5. 根据执行结果决定下一步，并完成“原理图 → 网表 → PCB”的衔接。

## 2. 现实约束

- 硬件：RTX 4060 Laptop，8 GB 显存，16 GB 内存，Windows 11。
- 训练必须走 QLoRA / LoRA 轻量路线，不进行全参数微调。
- 不采用“屏幕像素点鼠标”路线，采用嘉立创EDA官方 CLI / MCP 接口驱动路线。
- 所有实验、数据、指标、失败过程必须真实记录，不得用推测值冒充实测结果。

## 3. 为什么选择接口驱动而不是 GUI 驱动

嘉立创EDA专业版 V4.1.70 及以上自带：

- `lceda-pro` 命令行客户端；
- `lceda-pro --mcp stdio` 可直接作为 MCP 服务器被 AI Agent 调用；
- 统一的 JSON 返回结构（`ok / value / logs / durationMs`）；
- 支持 `open`、`session list`、`invoke`、`doc api`、`functions` 等命令；
- 支持无窗口 `--headless` 模式，便于自动采数和评测。

这决定了小模型不需要“看屏幕”，只需要输出结构化动作，执行和验证交给确定性的工具层，成功率会显著高于像素级操作。

## 4. 总体架构

```text
用户自然语言
   │
   ▼
LCEDA 专用 Adapter（Qwen2.5-VL-3B + LoRA）
   │  输出标准化 tool_use（动作名 + 参数）
   ▼
动作执行层（高层工具库）
   │  每个动作映射到预先验证过的 lceda-pro invoke 脚本
   ▼
嘉立创EDA专业版（lceda-pro CLI / MCP）
   │  返回 ok/value/logs
   ▼
验证器 / guard 门控
   │  检查 DRC、网表、文件产物、执行结果
   ▼
回传给模型继续或结束
```

## 5. 第一版动作集（25~35 个，原理图与 PCB 并重）

按五类划分：

1. 工程与文档
   - `new_project`
   - `open_project`
   - `open_schematic`
   - `open_pcb`
   - `save_project`
   - `list_sessions`

2. 原理图
   - `place_symbol`
   - `add_wire`
   - `add_net_label`
   - `add_power_port`
   - `rename_refdes`
   - `search_library`

3. PCB
   - `place_footprint`
   - `move_component`
   - `set_board_outline`
   - `set_track_width`
   - `route_net`
   - `add_via`
   - `unroute_net`
   - `add_copper_pour`
   - `set_clearance`
   - `import_netlist`

4. 检查与导出
   - `run_drc`
   - `get_drc_result`
   - `export_gerber`
   - `export_bom`
   - `export_step`

5. 查询
   - `get_project_tree`
   - `get_document_info`
   - `read_schematic_netlist`
   - `get_pcb_status`

每个动作需要三件套：工具定义、预写好的 JS 脚本、返回值的业务校验规则。

第一版数据与评测必须覆盖两条主线任务：

- 原理图主线：新建工程 → 放置器件 → 连线 → 加网络标签 → 保存。
- PCB 主线：导入网表 → 画板框 → 摆放封装 → 布线 → 铺铜 → 设置间距 → DRC → 导出 Gerber。

## 6. 数据方案

第一版目标：800~2000 条高质量“指令 → 动作序列”样本，其中 PCB 相关样本不少于 40%。

### 6.1 冷启动数据（强模型生成 + 本地校验）

用强模型批量生成指令与动作序列，再在嘉立创EDA中实际执行：

- 保留执行成功的样本；
- 执行失败或参数错误的样本要么丢弃，要么修正后重跑；
- 记录项目快照和产物（网表、Gerber、DRC 报告）作为真值。

### 6.2 真实演示数据（可选补充）

人工在嘉立创EDA中完成操作，同时用脚本录制高层动作序列。质量最高但采集慢，作为第二阶段补充。

### 6.3 模板增强

对器件、网络名、坐标等参数做模板化替换，扩充样本数量，但必须保证每个样本都通过执行校验。

### 6.4 数据格式

每条样本至少包含：

```json
{
  "id": "lceda_0001",
  "instruction": "新建工程并放置一个 ESP32 主控",
  "tools": [{"name": "new_project", "arguments": {}}, {"name": "place_symbol", "arguments": {"lcsc": "C123456"}}],
  "project_snapshot": "...",
  "verification": "drc_pass",
  "source": "synthetic_verified"
}
```

## 7. 训练方案

1. 底座：`artifacts/base_model_v3`（Qwen2.5-VL-3B）。
2. 训练方式：4-bit NF4 QLoRA，复用现有 `train_loop_v3` 训练循环。
3. 建议 LoRA 参数：rank 16~32，alpha 2×rank，作用于 attention 和 FFN 的关键投影层。
4. 损失：监督微调，重点学习动作名和参数 JSON 的精确输出。
5. 训练规模：每轮 2~8 步，总轮数先做 10 轮烟测，再决定是否扩到 30~60 轮。
6. 保留/回滚：使用真实 EDA 任务探针 + `guard_gate.py`，不使用合成 quality 作为回滚依据。

## 8. 评估方案

建立 20~50 个真实 EDA 任务作为 held-out 探针，在 `--headless` 模式中执行。

核心指标（原理图与 PCB 分开统计）：

- 动作选择准确率；
- 参数正确率；
- 端到端任务完成率；
- 无效调用率；
- 原理图网表一致性；
- PCB 布线完成率；
- PCB DRC 通过率；
- 间距/短路检查通过率；
- 导出产物完整性；
- 与底座的净提升（必须做对照，防止“训练指标上升、真实任务下降”）。

## 9. 部署与使用

优先通过 MCP 接入：

1. `lceda-pro --mcp stdio` 作为工具后端；
2. LCEDA Adapter 通过现有 `serve_model.py` 的 `/v1/messages` 工具调用能力驱动；
3. 在 Claude Code 或 Claude 桌面版 Code 模式中作为本地 agent 使用。

## 10. 里程碑

- M0：确认嘉立创EDA专业版版本、`lceda-pro doctor` 通过、MCP 可连通。
- M1：完成动作库（25~35 个工具）与执行校验脚本，原理图和 PCB 两条主线都要能自动跑通。
- M2：产出 800~2000 条已验证数据，包含完整的“原理图 → PCB”链路样本。
- M3：训练首个 LCEDA Adapter，跑真实任务基线对比。
- M4：接入 agent 客户端，完成端到端演示。

## 11. 主要风险与对策

- 3B 模型工具调用格式不稳定：用高层动作封装，缩短输出空间，加解析重试。
- 底层 JS 代码过长：把复杂操作封装成参数化脚本，不让模型直接生成 JS。
- EDA 领域知识不足：用强模型生成训练数据，并保留 `doc api` 查询工具作为兜底。
- 8 GB 显存不足：坚持 QLoRA，训练时限制 batch 和上下文长度，图像输入按需关闭。
- 数据采集耗时：优先冷启动合成数据 + 自动执行校验，真实演示数据作为增量。

## 12. 参考来源

- 嘉立创EDA专业版命令行客户端：`https://prodocs.lceda.cn/cn/api/guide/cli.html`
- 嘉立创EDA官方扩展 SDK：`https://github.com/easyeda/pro-api-sdk`
- 社区 MCP 方案：`qingpingdiao`（17 工具）、`jlceda-agent-bridge`


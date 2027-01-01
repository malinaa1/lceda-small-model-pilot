# LCEDA Small Model Pilot

> **嘉立创EDA AI 生态热身赛** · 用一台 **RTX 4060 Laptop 8G 显存 / 16G 内存** 的消费级笔记本，跑一个**全离线、数据不出机器**的专用小模型，驱动 **嘉立创EDA 专业版**完成原理图与 PCB 设计。

核心架构一句话：**模型只负责"提议"（输出工具动作 JSON），确定性服务端负责"执行 + 回读验收"。**
坐标对齐、网格吸附、避障、DRC/ERC 检查、网表比对全部由确定性代码裁决，最终验收只认真实 EDA 回读结果，不看合成分数。

---

## 📊 当前快照（2026-12-31）

| 维度 | 现状 |
|---|---|
| 底座模型 | `Qwen3-VL-4B-Instruct`（4bit nf4 + LoRA，冻结 ViT，`max_len 1280`，r=8） |
| 训练数据基座 | 开源广场成品板数据集 v4：**505 块有效板**（专业版 373 + 标准版迁移 132），资产目录 **505/505 已齐**（铜层截图 + JLCEDA/Protel2 网表）；2 层 362 / 4 层 126 / 6+ 层 12（层数偏科已纳入下轮配额计划） |
| 电路模板库 | `template/library/` 共 23 个定义，**20 个经真实 EDA 逐脚网表回读 `placeable=True`**（19 块非基准可采模板 + 1 块基准模板；另 3 块未达标老模板已禁用）。今日按原厂手册新做/修复 11 块，**11/11 全部逐脚回读 100% PASS**（含 MT2492 Buck、CH340C、Type-C 16P CC、TL431、LM358 等） |
| 本地器件知识库 | `data/comp_kb/` **35 张离线手册卡**（覆盖全部 19 块模板 148 个 BOM 器件封装提示 100%）；`search_component` / `get_component_spec` 纯本地离线检索；KB 工具调用轨迹 **105 条**（全部过 1280 token 与 JSON 合法性检查） |
| 真实闭环 AGENT 轨迹 | `scratch/build_traj_v2.py` 正在桌面 EDA 实画采集：单次沙盒画端口+导线、激活缓存、写后真实网表回读（较旧版提速约 4–5 倍），正样本离线网络改名增广，失败/超长样本自动隔离 |
| 评测题包 | `eval/harness_pack_v2`：**H01–H14 共 14 题**；新建 `eval/harness_pack_v3`：**40 题**（2 / 4 / 6 层各 12 题 + 边界 4 题，待跑基线） |
| 基线对照 | DeepSeek V4.1 Flash（DSH harness 干净轮）：**8/13 = 62%**；oracle 自检 **13/13** |
| 自训小模型 | 4B 模板选择范式 v10（`artifacts/lceda_adapter_v10`）：14 题留出集 **14/14 = 100%**（模板选择口径：9 题命中模板 + 3 题无模板诚实拒答 + 2 题边界行为；与 DeepSeek 判卷尺不同，勿直接相减，详见 `eval/harness_pack_v2/REPORT_compare_v2.md`） |
| 训练准入保护 | `train_lceda_agent.py` 内置 `is_verified_record` 硬闸：默认拒绝一切未验证/失败轨迹（`passed=False` 或 `verified=False` 一律拦截） |

> 详细逐日进展：`p2_progress.md`（含所有失败现场与可复用规则）；**当前唯一权威执行路线：`PLAN_CURRENT.md`**（含 2026-12-31 全项目体检、真实家底数字与自我对抗审查；旧 `PLAN_V3.md` 仅作历史存档）。
>
> 🧭 **开工必读（2027-01-01 起）**：`docs/PROJECT_CONSTRAINTS_AND_METHODS.md` —— 用户口述的方法论、硬约束与项目记忆总账；`docs/STRATEGY_E2E_DRAWING_20270101.md` —— 最新破局点与方向（换尺子 / 换数据 / 定分工）；`reports/JOINT_BENCHMARK_REPORT.md` —— 最新内外联合评测结果。根目录 `AGENTS.md` 为 Agent 入口索引。

---

## 这个项目解决什么问题

| 痛点 | 常规做法 | 本项目的做法 |
|---|---|---|
| 大模型直接生成底层 JS/Tcl | 类型错多、不可复现 | 模型只输出 `工具名 + 参数` JSON，脚本由确定性层生成并执行 |
| 云端依赖 / 图纸外泄 | 内网不可用、涉密图纸不能上传 | 本地 4B + 4bit 量化，全程离线 |
| "画完了不知道对不对" | 肉眼 + 手工 DRC | **真实回读**：网表断言 + ERC/DRC + 排版/布线几何指标自动裁决 |
| 失败后乱试 | 随机重试越改越乱 | 画前几何避障，无干净路径时诚实返回 `NO_CLEAN_PATH` / `refuse` / `ask` |

---

## 系统架构

```
一句中文需求
   │
   ▼
Qwen3-VL-4B (本地 / 4bit)  ──►  工具动作 JSON 序列   （place_component / add_wire / route_path ...）
                                    │
                                    ▼
                       确定性服务端（actions/ · pcb/）
                       几何避障 · 网格对齐 · 45° 布线 · 铺铜 · DRC/ERC
                                    │
                                    ▼
                       嘉立创EDA 专业版（lceda-pro CLI，headless 会话）
                                    │
                        回读：网表 / 图元 / DRC / 图层
                                    ▼
                       验收：断言比对 · 评分器 · 失败回退修正
```

### 关键设计约束

- **模型只提议，不裁决**：推理输出永远经过确定性层校验，失败可回读修正、可回滚。
- **回读是唯一真相**：`lceda-pro invoke` 读回的网表/图元/DRC 才算完成，工具返回 `ok` 不算。
- **硬件预算硬约束**：8G 显存，`max_len 1280`、冻结 ViT、LoRA r=8；训练期间可关 EDA 但**不关豆包**。
- **布局遵循工程师范式**：器件落板框内、功能区对齐集中、避免蛇形走线、GND 铺铜与板框同大并直连 GND 焊盘。

---

## 数据基座：开源广场成品板数据集（v4）

不是"网上爬点原理图"，而是**用真实客户端逐块剖解**的真实工程数据：

| 项 | 数量 |
|---|---|
| 主数据集（`data/oshwhub/fingerprints_v4.jsonl`） | **505 条**（全部 ok、无重复 uuid：专业版直开 373 + 标准版迁移 132） |
| 层数分布（有走线 PCB 489） | 2 层 351 · 4 层 126 · 6 层 10 · 8 层 1 · 10 层 1；另有仅原理图 6、空 PCB 10 |
| 训练分档 | **A 复杂多层 136**（≥4 层·≥200 走线·带网表）· **B 标准双层 297** · C 其他 56 |
| 走线数中位（有走线板） | 474 条（p10 88 · p90 1455） |
| 铺铜全填 | 413 / 489 |
| 隔离样本 | 专业版 7 条（`quarantine_v4.jsonl` 4 + `quarantine_fail_v4.jsonl` 3）+ 标准版迁移 8 条（`quarantine_std_v4.jsonl`，`no_pcb_no_net`：迁移后工程解析为空），均已从主表移除 |

**剖解字段**（`actions/scripts/pcb_stats_v4.js` / `scratch/pcb_stats_v4b.js`）：
走线数 · 过孔数 · 器件数 · 焊盘数 · 铺铜/已填充数 · 铜层数 · 层叠 · 总走线长 · 45° 合规率 · 段长/线宽分位 · 按层走线长 · 包围盒 · 原理图网表元件数。

**数据流水线（三条路）**

1. **专业版直开**：`openProject(uuid)` → `pcb_stats_v4b.js`；`scratch/batch_v4_pro.py` 批量跑完 235 条专业版待跑（226 成功 / 5 失败 → 失败 3 条复验后隔离、2 条修复入库）。
2. **标准版迁移**（已批量跑通）：开源广场 `POST /api/project/<uuid>/fork` 批量克隆（150 条中 141 条克隆成功，5 条返回 `104019 工程克隆失败`）+ 专业版网页「迁移标准版」对话框自动化（工程标签→搜索→勾选→确认→导入；140/141 成功迁移，1 条「确认」无响应记 `std_blocked`）→ 拿新 pro uuid → `scratch/batch_std_pro_dissect.py` headless 剖解 → `data/oshwhub/fingerprints_std_v4.jsonl`。状态表 `data/oshwhub/std_pipeline.json`（`src uuid → clone_uuid → pro_uuid`）。详见 `reports/std_migration_v4.md`。
3. **本地 `.epro2` 离线解析**：`data/oshwhub/epro.py` / `epcb.py` / `fingerprint.py`，毫秒级读本地备份工程。

**补资产（已完成 505/505 目录）**：`scratch/export_assets.js` + `scratch/batch_assets_v4.py` 逐块抓取铜层截图与两份网表落盘 `data/oshwhub/assets/<uuid>/`。

---

## 训练与评测

### 评测题包 v2（`eval/harness_pack_v2/`）

- 题面：`tasks_v2/`（每题带「可用器件清单」：位号 / LCSC 编号 / 型号值 / **静态 datasheet 引脚定义** / 封装），**只给一句人话需求，不给连接关系**。
- 断言：`holdout_tasks_v2.json`，H01–H09 直接取 `template/library` 已验证网表，H10–H12 手写断言（已去自相矛盾）。
- 判卷：`python eval/grade_harness_v2.py --dir eval/harness_pack_v2/runs/<run>`（支持无极性二端件 1↔2 换向、二极管换向）。

**对照结果**

| 对象 | 得分 | 说明 |
|---|---|---|
| oracle（以断言为答案） | 13/13 = 100% | 判卷器自检 |
| DeepSeek V4.1 Flash（干净轮） | 8/13 = 62% | 34 项真实拓扑差异；H07/H11 断言偏严待复议 |
| Qwen3-VL-4B + 模板选择 adapter v10 | **14/14 = 100%** | 留出 14 题，模板选择口径（9 命中 + 3 缺口拒答 + 2 边界）；逐题对照见 `REPORT_compare_v2.md` |

### 训练脚本

- `train_lceda.py`（早期 3B QLoRA 入口）· `train_lceda_v4.py`（4B 模板选择/轨迹训练入口）
- `eval/holdout_eval_v4.py`（纯模型侧 holdout，不连 EDA）
- 权重不入库（`artifacts/` 已进 `.gitignore`，本地保留 adapter v2–v10 对照产物）

---

## 快速开始

### 环境要求

- 嘉立创EDA 专业版 **4.1.140+**（`lceda-pro doctor` 通过）
- Python 3.13 · `torch 2.8.0+cu128` · `transformers 4.57.6` · `peft 0.18.0`（见 `requirements.txt`）
- 显存 ≥ 8G（4bit nf4 + double quant）；训练时关 EDA 留豆包，可用约 6.8–7.0 GB

### 安装

```powershell
git clone https://github.com/malinaa1/lceda-small-model-pilot.git
cd lceda-small-model-pilot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 拿到 EDA 会话

```powershell
lceda-pro open --headless true          # 返回 sessionId
lceda-pro session list                  # 或找已 alive 的会话
lceda-pro invoke --session <sid> --code-file actions\scripts\open_project.js --args '{"project_uuid":"<uuid>"}'
python scratch\inv.py <sid> actions\scripts\pcb_stats_v4.js <uuid>   # 剖一块板
```

> `actions/workspace.json` 保存本机工程标识，已在 `.gitignore` 排除。

### 跑一块板 / 跑一批

```powershell
python scratch\batch_v4_pro.py              # 批量剖解（专业版直开，断点续跑）
python scratch\batch_assets_v4.py           # 批量补铜层截图 + 网表实体
python scratch\analyze_v4.py                # 生成 reports\v4_dataset_report.md
python scratch\progress_site.py --watch     # 实时进度看板
```

---

## 目录结构

```
actions/            确定性动作层（工具定义 / 执行器 / 几何 / 排版九项 / 校验 / JS 脚本 / 离线器件KB）
template/library/   23 个电路模板定义（20 个真实 EDA 回读 placeable=True，19 块非基准模板入采集池）
pcb/                PCB 闭环：布局 floorplan · 45° 布线 · 铺铜 · DRC/连通性检查 · 渲染
eval/               评测：baseline 36 题 · holdout · harness_pack_v2（14题）与 v3（40题）· grade_agent_v1.py
data/comp_kb/       离线器件手册知识卡（35 张）与索引
data/oshwhub/       开源广场数据集：fingerprints_v4.jsonl（505）· assets/（505 已齐）· 隔离表
train_lceda_agent.py 4B AGENT 两阶段 QLoRA 训练器（max_len 1280、r=8、冻结 ViT、未验证轨迹硬闸）
scratch/            设计与采集脚本（轨迹采集 build_traj_v2.py / KB 轨迹 / 离线布局 bench 等）
reports/            数据集与验真报告 · 方案 v5 存档 · 进度看板
docs/               复盘与规则实测（pcb_rules_measured.md 等）
PLAN_CURRENT.md     当前唯一权威执行路线与项目体检（取代 PLAN_V3.md / PLAN_data_train_v5.md）
p2_progress.md      逐日研发记录（含踩坑与解决）
```

---

## 已知限制（2026-12-31 如实说明）

1. **真实闭环 AGENT 轨迹仍在积累期**：当前已验真模板集中在单功能原理图模块（5–74 步），离线网络改名增广不能替代真实拓扑多样性；正按 `PLAN_CURRENT.md` P2 推进参数化变体、复合电路拼接与 ≥20% 失败修正轨迹。
2. **开源数据层数与品类偏科**：2 层板占 72.4%，6 层以上仅 12 块；品类偏电源/充电。下一轮按层数与品类双配额定向补 6+ 层板（目标 ≥80 块）及 MCU/电机/射频板。
3. **v5 中间数据集含带图 VLM 样本，纯文本训练器会跳过**：`data/sft_v5` 仅为中间产物；正式训练须按 `PLAN_CURRENT.md` P1 分离纯文本包与 VLM 包，并启用训练器未验证样本过滤。
4. **PCB 泛化布局布线尚未稳定**：离线 45° A* 布线器对部分布局存在搜索超时（120s）或未布通网络，下一步加 A* 节点预算上限并在更多真实模板上跑通 DRC 闭环。
5. **4B 端到端自由画板能力尚待本轮训练验证**：14/14 成绩属于“模板选择口径”，不等于端到端连线正确率；v3 40 题分层基线与训练前后对照尚未完成。
6. **回读抖动与硬件预算**：`read_schematic_netlist` 偶发旧快照需重试比对；8G 显存 / 16G 内存硬约束下训练须关 EDA/浏览器但保留豆包，模型权重与高清截图不入库。

---

## 授权

见 `LICENSE`。本项目知识产权归创作者所有。

# LCEDA Small Model Pilot

> **嘉立创EDA AI 生态热身赛** · 用一台 **RTX 4060 Laptop 8G 显存 / 16G 内存** 的消费级笔记本，跑一个**全离线、数据不出机器**的专用小模型，驱动 **嘉立创EDA 专业版**完成原理图与 PCB 设计。

核心架构一句话：**模型只负责"提议"（输出工具动作 JSON），确定性服务端负责"执行 + 回读验收"。**
坐标对齐、网格吸附、避障、DRC/ERC 检查、网表比对全部由确定性代码裁决，最终验收只认真实 EDA 回读结果，不看合成分数。

---

## 📊 当前快照（2026-12-31）

| 维度 | 现状 |
|---|---|
| 底座模型 | `Qwen3-VL-4B-Instruct`（4bit nf4 + LoRA，冻结 ViT，`max_len 1280`，r=8） |
| 训练数据基座 | 开源广场成品板数据集 v4：**505 块有效板**（专业版直开/直采 373 + 标准版克隆迁移 132，全部经真实客户端剖解，见下） |
| 电路模板库 | `template/library/` **15 个已验证模板**（网表 + 版图骨架 + 参数槽位） |
| 评测题包 | `eval/harness_pack_v2`：**H01–H14 共 14 题**（12 道 `generate` / 1 道 `refuse` / 1 道 `ask`） |
| 基线对照 | DeepSeek V4.1 Flash（DSH harness 干净轮）：**8/13 = 62%**；oracle 自检 **13/13** |
| 自训小模型 | 4B 模板选择范式 v10（`artifacts/lceda_adapter_v10`）：14 题留出集 **14/14 = 100%**（模板选择口径：9 题命中模板 + 3 题无模板诚实拒答 + 2 题边界行为；与 DeepSeek 判卷尺不同，勿直接相减，详见 `eval/harness_pack_v2/REPORT_compare_v2.md`） |
| PCB 侧 | 评分器 + 45° 布线器 + 真实板闭环已通（详见 `pcb/` 与 `p2_progress.md`） |

> 详细逐日进展：`p2_progress.md`（含所有失败现场与可复用规则）；路线规划：`PLAN_V3.md`（唯一权威规划，旧 `PLAN*.md` 已归档 `archive/`）。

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

**补资产**（`scratch/export_assets.js` + `scratch/batch_assets_v4.py`，后台进行中 ~190/372；仅覆盖原 373 主表，新并入的 132 块标准版迁移工程待第二轮补做）：
- 铜层截图：`zoomToBoardOutline()` → 逐层 `setLayerVisible(id, true)` 只显该层 → `getCurrentRenderedAreaImage` 抓 PNG → 落盘 `data/oshwhub/assets/<uuid>/L<层号>_<层名>.png`。
- 网表实体：`getNetlist()`（JLCEDA JSON）+ `getNetlist("Protel2")`（带网络分组文本），
  落盘 `netlist_jlceda.json` / `netlist_protel2.txt`。
- 实时进度看板：`python scratch/progress_site.py --watch` → `reports/progress_dashboard.html`（15 秒自刷新）。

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
actions/            确定性动作层（工具定义 / 执行器 / 几何 / 排版九项 / 校验 / JS 脚本）
template/library/   15 个已验证电路模板（H01–H09 金标都来自这里）
pcb/                PCB 闭环：布局 floorplan · 45° 布线 · 铺铜 · DRC/连通性检查 · 渲染
eval/               评测：baseline 36 题 · L2 十题 · holdout 留出集 · harness_pack_v2 题包与判卷
data/oshwhub/       开源广场数据集：fingerprints_v4.jsonl · assets/ · 离线 epro 解析器 · 待跑队列
reports/            数据集分析报告 · 进度看板 · 进度页
scratch/            设计与采集脚本（批量剖解 / 资产导出 / 清洗复验 / 看板生成）
docs/               方案、复盘、规则实测（pcb_rules_measured.md 等）
runs/               评测与训练运行产物（json / 截图）
p2_progress.md      逐日研发记录（含踩坑与解决）
PLAN_V3.md          唯一权威规划
```

---

## 已知限制（如实说明）

1. **标准版 150 条尚未批量入库**：克隆 → 迁移 → 剖解链路已通但迁移步骤仍是网页手工/半自动，批量待做。
2. **资产补齐进行中**：铜层截图 + 网表实体当前 40/373，预计 4 小时左右跑完。
3. **PCB 评分器只覆盖已接入的几何维度**：利用率/可制造性等更多维度待补；极端复杂板（10 层）单块耗时长。
4. **4B 模型仍依赖模板选择范式**：脱离模板库（H10–H12 类无模板新电路）仍是弱项，需继续扩模板 + 轨迹蒸馏。
5. **回读抖动**：`read_schematic_netlist` 连续调用可能返回旧快照，验收侧必须带重试；导线创建偶发失败已加退避重试。
6. **模型权重不入库**：仓库只保留训练脚本、评测集与报告。

---

## 授权

见 `LICENSE`。本项目知识产权归创作者所有。

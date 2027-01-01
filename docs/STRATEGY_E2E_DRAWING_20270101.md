# 破局点与方向：从“考知识”转向“考真正把板子画出来”

> 2027-01-01 · 基于仓库内实测数据的战略判断（不是拍脑袋）

## 一、先说结论

**现在的 4B 模型不是“绘图工程师”，它是“PCB 知识问答机”。**
若考题真像视频那样——给一句中文需求，要求模型驱动 EDA 真的把原理图和 PCB 画出来——我们目前还没上起跑线。但底座（外部 PCB-Bench 85%+）、工具链（45 个真机工具）、数据源（916 块真板剖解 + 23 个已验证模板 + 40 题 W 系列题包）都已经在，破局点不在“再灌数据/换大模型”，而在三件事：

1. **换尺子**：把主评测从“知识问答”换成“端到端绘图通过率”（需求→网表→真机画成→回读一致→DRC=0）。
2. **换数据**：训练集重心从“读板/问答”切到“真机成功绘制轨迹”，把“画”的动作占比从 12% 拉到一半以上。
3. **定分工**：4B 负责理解、选型、连接关系、动作序列和读回报错纠错；几何/坐标/铺铜/布线交给确定性服务端。这是“工具生态”赛道的正确定位，也是 4B 在 8GB 笔记本上能打赢的路线。

## 二、数据说了什么（今天刚审计过的仓库事实）

### 1. mix_v3 训练集 2175 条的构成

| 类别 | 条数 | 占比 | 性质 |
|---|---:|---:|---|
| KNOW + BOARD_QA + TOOL(get_board_metrics) + TEMPLATE + AGENT_KB | 1901 | **87.4%** | 问答 / 背指标 / 查手册 |
| AGENT + PCB_AGENT + PCB_LAYOUT + EDGE（带动作的） | 255 | **11.7%** | 只有这一成在教“怎么画” |

动作工具在全部训练集里的出现频次：`attach_port` 753、`read_schematic_netlist` 204、`add_wire` 164、`connect_pins` 52、`add_power_port` 51、`place_symbol` 29；**`place_footprint` 0 次**，PCB 侧的 `route_track` 8、`pour_gnd` 20、`place_stitching_vias` 20、`place_via` 10——PCB 绘图几乎空白，原理图也只是“挂端口/连线”的碎片。

### 2. 开源广场 42804 条 sft_v4.jsonl

`comp_item` 24277、`net_pins` 16856、`layer_length` 1166、`board_profile` 505，**带 tool 角色的样本 = 0**。916 块真板采集的数据只教会模型“读板”，没有一条教它“照着自己画一块”。

### 3. 评测覆盖盲区

- 内部 48 题（`[TASK:KNOW]`）：给上下文算指标——考的是背私有字段/阈值。
- 外部 365 题：选择题 + 工具调用单选——考的是通用 PCB 常识。
- **harness_pack_v3 的 W01–W40（按 2/4/6 层配额，需求→网表 rubric）从未用 4B 跑过**；`eval/harness_pack_v3/runs/` 目录是空的。也就是说：**“能不能把需求变成正确网表”这件事，我们一次都没测过 4B。**

## 三、破局点（按优先度）

### P0-1 换尺子：端到端绘图评测（第一优先，立刻做）

用现成的 `eval/harness_pack_v3`（W01–W36 generate：2/4/6 层各 12 题；W37–W38 越界 refuse；W39–W40 信息不足 ask）：

1. **第一段（纯模型，可立刻在采集空档跑）**：4B 读题面 md → 输出 `{"id","behavior","actions","netlist"}` → 用 `grade_harness_v3.py`（断言版 v3）打分 → 得到「网表理解准确率」。
2. **第二段（真机执行，需排 EDA 空档）**：对通过网表的题，由确定性 server 真的在嘉立创EDA 里执行 `place_symbol → connect_pins/add_wire → read_schematic_netlist → run_sch_drc`，判「端到端通过 = 网表对 ∧ 真机画成 ∧ 回读网表一致 ∧ DRC=0」。
3. 分母固定 40 题，先拿出 `base / mix_v2 / mix_v3` 的起跑线分。预计很低——这正是要的真相。

### P0-2 换数据：真机成功轨迹（稀缺资产、别人抄不走）

两种来源，全部要求 **真机回读验证通过才入训**（沿用“错误样本禁入”纪律，防 66 条复读假轨迹重演）：

1. **完整绘制轨迹录制**：对 23 个已验证模板 + 真机验收板（L2_06~L2_10、H07~H09、官方样板），由确定性脚本真机走一遍 `需求 → search_component/get_component_spec → place_symbol → connect_pins/add_wire/add_net_label → read_schematic_netlist → run_sch_drc → 修正`，把整个动作序列**连带每步真实 tool 回读结果**录成 SFT。
2. **“抄画”轨迹**：从 916 块已剖真板里选中小板（8~30 器件），把网表/图元反成动作序列在真机回放，回读一致后入训。这是把“读板数据集”变现成“画板数据集”的关键一步。
3. 规模目标：DRAW 轨迹 ≥1500–2000 条，覆盖 2/4/6 层与 T1–T4 档位。

### P0-3 定分工：4B = 决策与质检，服务端 = 几何执行

- 4B 做的四件事（也就是“视频”里真正难的四件事）：**听懂中文散需求 → 选对器件 → 连接关系（网表）对 → 调对工具序列并看懂 DRC/网表回读报错去修**。
- 不做的：精确坐标、走线几何、铺铜边界、缝合孔阵列——这些由确定性服务端按规则算（已有 API：铺铜直连、狗骨过孔、缝合孔、DRC）。
- 这正好落在“AI 驱动硬件工具生态”赛道的差异化：本地 4B + 确定性工具链，离线，数据不出机器。

### P0-4 配方与门禁：mix_v4

- 新增专用系统提示词 `[TASK:DRAW]`（原理图绘制）/`[TASK:DRAW_PCB]`，与 `[TASK:KNOW]`/`[TASK:TOOL]` 隔离，防止互相稀释。
- 配比：DRAW 动作 ≥45%，KNOW ≤30%，TOOL（get_board_metrics）≤10%，模板/边角补齐。
- 每轮三把尺子同时门禁：① 端到端 W 系列通过率↑；② 外部 365 退化 ≤1pt；③ 内部 48 不降。

### P1 之后

- PCB 全流程端到端（布局→布线→铺铜→缝合孔→DRC→导出 Gerber），以 PCB2 基准板 + 电池座板为真实验收场景。
- 继续 6+ 层高多层采集（当前 27 块 → 80 块目标）；外部 365 题保留为通用能力守卫。

## 四、自我对抗

| 质疑 | 回答 |
|---|---|
| 为什么不训模型直接生成坐标走线，像视频那样端到端？ | 4B + 8GB 显存 + 1280 上下文生成精确坐标是死路（精度、空间推理都不可靠）。所有能跑通的“AI 画板”演示本质都是 Agent 调 EDA 内核/布局布线器。我们执行层已经确定性化，模型只在语义决策层发力，才是可复现的闭环。 |
| 那模型是不是成了摆设？ | 不是。它要干的是整条链上最难的语义活：把一句散话变成正确器件集和正确连接关系（我们 916 块板都是别人画的，模型并没有学会“画”），还要读回 DRC 报错定位并修正。这两件事目前 4B 都还没被系统测过、训过。 |
| 数据从哪来，会不会又是假轨迹？ | 全部来自真机：23 个 verified 模板 + 真机验收板 + 916 块板的图元回放；每条动作序列必须真机回读一致才入训。rubric 也必须 oracle 自检 100% 才可信（继承 harness v2 的教训）。 |
| 评测占 EDA 和显存，和采集冲突怎么办？ | 分段：第一段（模型读题→写网表）纯 GPU，可在采集期跑（今天外部 365 题就是这么跑的）；第二段（真机执行）排在采集空档/训练窗口，沿用总控互斥调度。 |
| 现在 mix_v3 到底是不是变差了？ | 外部 PCB-Bench 最高 86.0%（专业能力最好），但内部 KNOW 掉到 58.33%。原因就是“TOOL 轨迹教它先调工具查数”，而 KNOW 评测不许调工具。这正说明要按 `[TASK:DRAW]/[TASK:KNOW]/[TASK:TOOL]` 分任务提示隔离，而不是一刀切。 |

## 五、下一步动作（已启动）

1. ✅ 本文档落盘。
2. ✅ **P0-1 第一段**已跑出真实起跑线（`scratch/eval_harness_v3_4b.py`，见第六节）：mix_v2 真身 parse 19/40、L1 行为 18/40、网表 rubric **0/36**。base/mix_v3 首跑因 PEFT adapter 未激活 bug 作废隔离，修复后 17:30 重跑中。
3. ⏳ 下一 EDA 空档：对通过网表的题做真机执行段——**执行桥已写好并有 24 条离线单测**（`scratch/eval_harness_v3_stage2.py`），见 6.1；因采集 worker 正占用桌面 EDA，尚未真机跑过。
4. ⏳ P0-2 录制脚本已写好并有 25 条离线单测（`scratch/build_draw_traj.py`，full + segment 双模式），见 6.3；dry-run 19 模板 → 3 条整板 + 213 条分段样本全部 ≤1280 token；真机录制需等 EDA 空档。

---

## 六、2027-01-01 傍晚落地实测（A–E 全部完成）

> 采集 worker 仍占用桌面 EDA（同一时刻只允许一个写进程），所以本时段所有真机动作都只做到「离线 mock 单测 + dry-run」；凡是要碰桌面的（stage-2 真机执行、DRAW 真机录制）都等 EDA 空档。

### 6.1 P0-1 第二段执行桥：`scratch/eval_harness_v3_stage2.py`（commit `20d54cb`）

- 作用：把第一段模型给出的网表在真实嘉立创EDA 里执行 `place_symbol`（A4 图框网格布局）→ 每脚 `attach_port`（带偏移重试）→ `read_schematic_netlist(compact=true)` → 分区比对（连通划分：同网同、异网异、不缺不多、不裂）→ `run_sch_drc`。
- DRC 判据：`drc_summary()` 的 `ok_effective` —— CHECKFLOATPIN 只允许出现在模型未声明的脚上（记 `floating_errors`）；SHOWDANDLING / ONENETNAME 不计错；`ok_strict` 另记。
- 用法：`python scratch/eval_harness_v3_stage2.py --tag mix_v2 --sid <桌面EDA会话id>`（`--only W01,...` 子集、`--limit N`、`--dry-run` 只打印计划不碰 EDA、`--force` 重跑）；报告落 `reports/eval_harness_v3_stage2_<tag>.json`，断点续跑。
- 离线单测 `scratch/test_stage2_unit.py` 24/24（MockEDA，不碰 EDA 不碰 GPU）。
- **前置条件**：真机跑之前必须先停采集 worker（桌面 EDA 单写进程纪律）。dry-run 实测可用：`--tag mix_v2 --only W01 --dry-run` → `rubric=FAIL binding=OK places=6 ports=10`（binding 通过说明题面 BOM 解析与脚位校验自洽）。
- **⚠️ 更正（18:50 真库核实）：不是 pin_table 漏录，是 v3 题包 BOM 料号写错了。** 用只读库探针 `scratch/probe_missing9_geom.py`（`eda.lib_Device.searchByProperties` + `lib_Symbol.getGeometry`，产物 `data/probed_missing9_pins.json`）在真实立创库查 9 个缺号：
  - **查无此件（5）**：`C22437`(继电器)、`C277289`(双路电源模块)、`C291128`(光耦)、`C47315`(取电开关)、`SWD3`(SWD 3P，不是合法 LCSC 码)；
  - **存在但完全是别的器件（4）**：`C2049766`→TDK 电感 B78148S1103K000（2 脚，题包当 8 脚 STM32F405 简化符号）、`C25137`→0402 电阻 0402WGF931JTCE（当保险丝）、`C2935737`→X2 安规电容 X2/333K330VAC（当 2P 电源入口）、`C364140`→光耦 LTV816D 4 脚 A/C/EMIT/COL（当 TMP102 传感器）。
  - 其余 19 个料号都是真实库器件且与题包说明一致。**36 道 generate 题里只有 W07、W16 不含这 9 个错号；而这两题也用了 J1 Type-C 的 `A1`/`B1` 脚名，真实符号的脚名是 `A1B12`/`A4B9`/…，同样对不上。**
  - 结论：**W01–W40 v3 题包是符号/网表级题库，按现稿无法在真机 EDA 上如实复现（34/36 题 BOM 含错号或不存在料号）**。原计划的「stage2 真机拿 L3/L4 零点」对 v3 不成立，应改为：要么做 v4 题包（全部换成真实 LCSC + 真实脚名并重跑第一段），要么把真机尺子的主战场放在已验证模板/抄画板（DRAW 录制）上。本次未对 v3 跑真机执行，避免用错件产出假 realize 数据。

### 6.2 P0-2 前哨：抄画候选板筛选 + 反泄漏需求（commit `9234426`）

- `scratch/select_copy_draw_candidates.py` 扫 505 个 oshwhub 剖解目录：504 有网表 → 496 有器件 → **48 块干净板**（全为 C 码 LCSC、位号合法且唯一、≥4 个多脚网络）→ 泄漏检查后 **47 块**（剔除 1 块：位号恰好等于型号 `SX1308` 会泄题）。剔除原因计数：missing_lcsc 429、non_c_lcsc 29、bad_designators 92、empty 8、too_few_multi_nets 8、dup_designators 2。
- 每块 3 种需求口吻（casual/spec/list）；leak_check 拒位号、LCSC 码、脚位引用、非通用网名、`$auto` 网；允许通用电源名与型号（TS-1063S、H2.0mm）。
- 产物 `data/oshwhub/copy_draw_candidates.jsonl`（47 行）+ `reports/copy_draw_candidates_summary.json`。
- **关键限制**：813 个唯一 LCSC 里只有 **21/47 块板**有任何 pin_table 命中 → 抄画回放要落地，必须先扩 `actions/pin_table.py` 或从板剖解数据抽脚名；否则这些板连"往哪个脚接线"都不知道。这是 P0-2 规模化前必须补的一块。

### 6.3 P0-2 录制器：`scratch/build_draw_traj.py`（commit `ef6b92b`）

- 两种模式，共用一套真实执行 + 回读门禁：
  - **full**：整块板一条轨迹（`place_symbol×N → 逐脚 attach_port → read_schematic_netlist → run_sch_drc → FINAL`），要求整板网表 100% 一致 + DRC 有效通过，才写入。
  - **segment**：把长动作序列切成 ≤8 动作的分段（同一画布链式衔接），每段记录 `start_state`（已放 n_placed / 已接 n_connected）与本段 `touched` 脚集合；门禁 `check_partial_gate`：所有已接脚与期望一致、本段碰过的脚必须接对、起始脚不得丢失（`lost:`）、末段追加整板一致 + DRC；**变件事务门禁**：末段没过 → 整个变件的缓存记录全部改写 `meta.passed=False` 隔离到失败文件，绝不半拉子进训练集。
- Token 预算（真 Qwen 模板实测）：压缩后的 `[TASK:DRAW]` 系统提示 236 token；整板 8 动作约 1003–1018 token（<1280），13 动作 1392–1449（超）；默认 `--full-max-actions 12 --seg-max-actions 8` 下：19 模板 × 3 变体 dry-run = **3 条 full + 213 条 segment 全部 ≤1280**（segment 最大 1198，含 KB 查询轮最大 1260）。KB 轮带预算丢弃（放不下就把 KB 轮整对丢掉，标 `kb_dropped_for_budget`）。
- 用法：`python scratch/build_draw_traj.py --dry-run` 看计划；真机（需先停 worker）`python scratch/build_draw_traj.py --sid <SID> --append`；成功写 `data/draw_traj.jsonl`，失败/超长写 `data/draw_traj_failed.jsonl` / `_overlen.jsonl`，进度 `reports/draw_traj_progress.json`。
- 单测 `scratch/test_draw_traj_unit.py` 25/25（MockEDA）。
- **量级判断**：19 个可放模板 × 3 变体只能出 216 条样本；要够 P0-2 的 1500–2000 条，要么把 `--max-var` 提到 5~6 + 更多模板，要么走 6.2 的抄画回放（47 块干净板，但要先补 pin_table）。

### 6.4 P0-4 mix_v4 配方骨架：`scratch/prep_4b_mix_v4.py`

- 校验器 `validate_draw_record`（17 种拒绝原因：缺 `[TASK:DRAW]` 标记 `marker_in_tail:{标记}`、未过门禁、失败动作、回读不 OK、超 token 预算、DRC 非有效通过、非末段带 DRC、FINAL 行缺/非 JSON/netlist_ok 非真、无 id 等；单测覆盖其中 18 个拒绝用例）。
- 预算分配 `allocate_budget`：给定有效 DRAW 数 d，T=floor(d/0.45)，know=min(pool, floor(T·0.30))、tool=min(pool, floor(T·0.10))，KNOW/TOOL 用不完的份额**滚回 OTHER**（总量恒为 T，四类是不等式上限）。
- 真实底座池（`data/pcb_mix_4b_v3/train.jsonl` 2175 条）：know=1014、tool=600、other=561、base_draw=0。当前 `data/draw_traj.jsonl` 还不存在 → `--plan-only` 输出 `reports/prep_4b_mix_v4_plan.json` 中 budget 全 0（骨架已通、等真机 DRAW 数据）。
- 另有 `collect_forbid_uuids()`（锁定 holdout_layered_48 + holdout + v2/v3 val 共 81 个 UUID 不得进 DRAW）与 id 去重。单测 10/10。

### 6.5 分层判卷：`scratch/report_layered_grading.py`

- 五层漏斗：L0 解析（有提交且非 `_parseFailed`）→ L1 行为（generate 对 `behavior=generate`，refuse/ask 对期望行为）→ L2 网表 rubric（仅 generate，复用 `eval/grade_harness_semantic.try_align`，与 stage2 同口径）→ L3 真机 realize（读 `reports/eval_harness_v3_stage2_<tag>.json`）→ L4 端到端 e2e。每层报 k/n + Wilson 95% CI，按 layer（2/4/6/edge）、level（T1–T5/EDGE）、期望行为分桶；多模型横排。
- 输出 `reports/layered_grading_report.json` + `.md`；单测 5/5。eval 跑完后用它重生成正式报告（现在只剩 mix_v2 真身数据，下面记 mix_v2 基线）。

### 6.6 ⚠️ PEFT adapter 未激活 bug（重要教训，commit 见 `fix(mix_v4, eval)`）

- **现象**：首轮 harness v3 跑完发现 base 与 mix_v2 的 40 题答案 **逐字节相同**，mix_v3 已跑的 20 题答案也与 mix_v2 相同。
- **根因**：peft 0.18.0 的 `load_adapter()` 只是把 adapter 权重加载进去，**不会自动切 active adapter**；脚本里 `from_pretrained(BASE, MIX_V2, adapter_name="mix_v2")` 已把 active 设为 mix_v2，随后 `load_adapter(MIX_V3, adapter_name="mix_v3")` 后从未 `set_adapter("mix_v3")` → 三个 tag 全部用 mix_v2 生成。
- **修复**：`tag=="base"` → `with model.disable_adapter():`；`mix_v2/mix_v3` → `model.set_adapter(tag)`；日志打印 `[harness_v3:{tag}] adapter active = …`，报告里记 `adapter` 字段；未知 tag 直接退出。
- **处置**：`eval/harness_pack_v3/runs/base` 与 `runs/mix_v3` 首轮输出移入 `runs_bug_active_adapter/` 作废；`runs/mix_v2` 是真身保留；`reports/eval_harness_v3_4b.json` 去掉 bug base 条目并加 `bug_note`。修复后 17:30 重跑 base+mix_v3，W01 二者输出已确认不同（base 输出未训练口径 `tool: connect`，mix_v2 输出 `footprint/netlist` 口径）。
- **教训**：以后任何多 adapter 对照，先做「base vs adapter 同题输出必须不同」的 sanity check，再信分数。

### 6.7 真实起跑线（三模型真身，W01–W40，`report_layered_grading.py`，2027-01-01 18:40）

| 层 | base | mix_v2 | mix_v3 |
|---|---|---|---|
| 已提交 | 40/40 | 40/40 | 40/40 |
| L0 解析 | 37/40 (92.5%) | 19/40 (47.5%) | 19/40 (47.5%) |
| L1 行为 | 36/40 (90.0%) | 18/40 (45.0%) | 18/40 (45.0%) |
| L2 网表 rubric | **0/36** (CI [0–10%]) | **0/36** (CI [0–10%]) | **0/36** (CI [0–10%]) |
| L3/L4 真机 | 未评 | 未评 | 未评 |

- 按层 L1（2 层 / 4 层 / 6 层）：base 12/12、11/12、12/12；mix_v2 9/12、6/12、1/12；mix_v3 9/12、4/12、5/12。edge 4 题：base 1/4、mix_v2 2/4、mix_v3 0/4。
- 网表 rubric 失败原因：base 连接关系不符 35 + parse_failed 1；mix_v2 parse_failed 20 + 连接关系不符 15 + 缺器件 1；mix_v3 连接关系不符 18 + parse_failed 18。
- 读法：**base 能吐合法 JSON 但连接关系几乎全错（0/36）；mix_v2/mix_v3 反过来把解析率掉到约一半（输出跑偏成 `footprint`/`generate` 之类的动作+网表长输出，撞 max_new 被截断或格式不合题面 `{"id","behavior","actions","netlist"}` 契约）**；三者"需求→网表"都是零。mix_v3 与 mix_v2 逐题 40/40 不同（adapter 确实切换），但汇总分一模一样。
- 下一步含义：① 先修输出契约（题面要求"只输出一个 JSON 对象"、动作 schema 要在 DRAW 训练里教对）；② 真机 L3/L4 仍待 EDA 空档。

### 6.8 下一窗口动作（按优先级）

1. ✅ base/mix_v3 重跑完（mix_v3 40/40 18:36）→ `python scratch/report_layered_grading.py` 已重生成正式分层报告 `reports/layered_grading_report.{json,md}`，base / mix_v2 / mix_v3 三方真身基线见 6.7。
2. EDA 空档（worker 停）→ ① ~~补 pin_table 9 个缺 LCSC~~ → 真库核实后改为：**9 个是题包错号，pin_table 不动**（见 6.1 更正）；② stage2 真机对 v3 **暂不跑**（题包 BOM 无法如实复现）；③ ✅ 真机 DRAW 录制已开跑：18:42 冒烟 `resistor_divider_rc#v0` 整板 8 动作 **pass（tok=1144，回读一致，DRC 有效通过，0 失败动作，289s）**，已入 `data/draw_traj.jsonl`；18:44 起完整批次（57 工作项 = 3 full + 54 segment 变体）后台 `--append` 续跑（日志 `reports/draw_traj.log`，进度 `reports/draw_traj_progress.json`）。桌面会话 ddadad08 已切到测试工程 LCEDA-AI-TEST-PCB 原理图 P1（清板后作画布，不碰 PCB2）；worker 已达 1020 目标自停，遗留 headless 会话 715076b1 已关闭。
3. 扩 pin_table（抄画候选 813 LCSC 只有 21 板命中）→ 做「网表→动作序列」抄画回放 builder，冲 DRAW 1500–2000 条。
4. 录到第一批 DRAW 后 `python scratch/prep_4b_mix_v4.py --plan-only` → 真跑（非 plan-only）生成 `data/pcb_mix_4b_v4/{train,val}.jsonl` → 训 mix_v4 → 三把尺子门禁复测。

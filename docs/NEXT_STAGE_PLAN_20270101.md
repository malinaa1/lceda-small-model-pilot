# 立创 EDA 离线 4B 小模型下一阶段执行方案（基于 mix_v2 实测结果）

- 制定时间：2027-01-01 12:05（UTC+8）
- 制定依据：mix_v2 训练结果（`reports/mix_v2_train_report.json`）、48 题分层三方评测（`reports/eval_layered48_3way.json`）、全局采集层数精确统计、Track B 沙箱与昨夜真机复盘（`docs/IDLE_TIME_PUSH_PLAN.md`）
- 执行方式：**方案与自我对抗审查一次落盘，后台总控流水线 `scratch/master_pipeline_v3.py` 串行调度画布与 GPU 阶段、自动接力训练与评测并恢复采集，无需人工逐步催办。**

---

## 1. 一页结论与优先级

| 优先级 | 阶段 | 核心动作 | 为什么排这个位置 | 验收/切换门禁 | 预计耗时 |
|---|---|---|---|---|---|
| **P0** | 高多层样本定向扩容（Stage A+B） | ① 热升级采集脚本：多 PCB 工程自动选铜层最多的一块剖解（已生效，无需重启）；② 详情页 `projectid` 解析种子 URL + 本地标题高置信 SoC/多层词候选，生成高多层置顶队列；③ 优雅重启 worker 优先剖高多层 | **6+ 层样本是结构性短板**（19/819 = 2.3% vs 目标 ≥80）；2 层占比 75.1%，继续随机跑普通队列几乎只增 2 层样本 | 采集窗口最长 **120 分钟**，提前达到 **6+ 层 ≥45 块**（净增 ≥26）即提前进入训练窗口 | 当前 ~12:05 起，预计 **12:35 ~ 14:05** 触发训练 |
| **P1** | 数据配方重构 `mix_v3`（已并行完成预检） | ① 剔除 66 条 `overnight_pcb_route` 复读假轨迹；② `osh_board_qa` 从 545 降到 220；③ 并入 `v3_delta` 400 条规则/schema 补丁；④ 新增 600 条 `TOOL_TRAJ`「先调工具→读服务端精确返回值→输出 FINAL」多轮轨迹 | 直接针对 mix_v2 实测暴露的 4 个病灶（schema 0 覆盖、BOARD_QA 数值编造、复读假轨迹污染、多位小数心算末位错） | **已验证通过**：train 2175 / val 72，`encode_sample` **0 跳过**，最大 **1253 token <1280**，52 个 holdout UUID 零泄漏，关键字段出现 269~491 次 | 已完成（数据就绪，不占 GPU 等待） |
| **P2** | 第 3 轮 4B QLoRA 训练（Stage C） | 自动停采集、保存桌面文档、`WM_CLOSE` 关嘉立创 EDA（绝不关豆包）、等空闲内存 ≥5.5GB 后启动训练 | 数据配方已就绪，趁热迭代；GPU 训练与采集互斥（内存与显存保护），必须由总控串行交接 | `adapter_model.safetensors` 生成且 >20MB；峰值显存稳定不 OOM | 180 步，约 **28~32 分钟** |
| **P3** | 48 题三方对照评测（Stage D） | 纯 GPU 对照 `base / mix_v2 / mix_v3`（统一 `[TASK:KNOW]` 提示词，与上一轮口径 100% 一致） | 客观验证 mix_v3 是否比 mix_v2 更强，且区分 35 题干净留出与 13 题规则题 | `reports/eval_layered48_mix_v3.json` 落盘；生成 `docs/MIX_V3_TRAIN_EVAL_REPORT.md` | 约 **8~10 分钟** |
| **P4** | 恢复采集持续滚动（Stage E） | 训练与评测结束后自动重启采集 worker 继续跑剩余队列，累积冲全局 ≥1020 与 6+ 层 ≥80 | 不让机器在评测完闲置；高多层目标 ≥80 分轮滚动逼近 | worker 进程在跑且 `relogin_worker_status.json` 心跳恢复 | 持续后台运行 |
| **P5（离线支线，不占画布/GPU）** | Track B 纯自写正样本门禁 | 离线几何预检候选只把“离线未连=0 + 沙箱真机非GND/GND未连双 0 + 过孔不打贴片焊盘 + 缝合孔齐全”的轨迹进正样本 | Track B 昨夜未达标，未过门禁轨迹绝不能进正训练集（用户铁律） | 真机 DRC 未连双 0 验证 | 离线候选筛选随数据积累滚动做 |

---

## 2. 现状硬数据与审计铁证

### 2.1 第 2 轮 mix_v2 训练与 48 题三方评测结果

| 口径 | base（底座） | mix_v1（第1轮） | mix_v2（第2轮） |
|---|---|---|---|
| 全部 48 题精确通过率 | 22/48 (45.83%) | 17/48 (35.42%) | **30/48 (62.50%)** |
| **35 题干净留出集**（板 UUID 锁定未进训练） | 9/35 (25.71%) | 6/35 (17.14%) | **19/35 (54.29%)** |
| 13 题规则/层叠题 | 13/13 | 11/13 | 11/13 |
| L2 组（16 题） | 4/16 | 3/16 | 5/16 |
| L4 组（16 题） | 4/16 | 2/16 | **11/16** |
| L6+ 组（16 题） | 14/16 | 12/16 | 14/16 |
| 统一 KNOW 提示词下 JSON 解析率 | 100% | 100% | 100% |

- 训练参数：底座 `base_model_v4`、4bit NF4、LoRA `r=8 alpha=16`（q/k/v/o）、冻结 ViT、`max_len=1280`、160/160 步、22.47 分钟，首 10 步平均 loss 0.8903 → 末 10 步 **0.0773**，峰值显存 reserved 10.34GB，无 OOM。

### 2.2 错题与数据审计发现的四大病灶（均有逐条证据）

1. **目标 schema 字段在 mix_v2 训练标签中出现次数为 0**：审计 mix_v2 `train.jsonl` 1566 条标签，`stitchingRequired`、`viaDensityLevel`、`mustAvoidSmdPad` 出现次数全是 **0**；模型在铺铜枚举上输出 `"connectionMethod":"direct"` 或 `"pad2pad"`，而硬规则 GT 是 **`"Direct-connected"`**，`mustAvoidSmdPad` 模型猜 `false`（GT `true`）。
2. **背诵问答（`osh_board_qa`，545 条占 mix_v2 的 34.8%）诱发“格式对、内容编”**：内置 20 题抽样里，模型对 `BOARD_QA` 能输出 100% 合法 JSON，但把真实封装答成 `R0603`、型号参数张冠李戴——说明 4B 模型硬背几百块板的具体数值必然产生幻觉，正路是**调工具查真值**。
3. **阈值分级与多位小数心算误差**：训练器标签按四舍五入后的 `ratio=round(v/t,3)` 判级（`>=0.5 high`，`>=0.25 mid`，否则 `low`），模型直接拿未舍入值或心算猜级导致 `0.096` 猜成 `mid`；多道错题比值只差 0.001（如 `0.212` vs `0.213`）。工程正解是**确定性服务端算好比值放进工具返回**，模型负责读取。
4. **66 条 `overnight_pcb_route` 是“复读假轨迹”**：实测这 66 条样本的 `messages[1]`（user）与 `messages[-1]`（assistant）**字符串完全相等**——都是同一份 `{"router":"pure_self_route_v3_ripup","pour":{...}}` 配置 JSON，输入直接包含了答案字符串（违反反背诵判据），且对应昨夜未通过 DRC/未连门禁的自写方案。mix_v2 混入这 66 条既教复读又污染动作分布，**mix_v3 已全部剔除**。

### 2.3 采集进度与层数缺口

- 全局唯一 `ok`（含 `sch_only`）约 **827**（worker 自停线为 1020，差 193 块）；其中含 PCB 指纹 **819** 块，铜层分布：
  - **2 层 615（75.1%）**、4 层 185（22.6%）、6 层 15、8 层 3、10 层 1 → **6 层及以上合计仅 19 块（2.3%）**。
- 目标：**开源采集总量 ≥1000**、**6 层以上 ≥80 块**（缺口 **61 块**）。按当前自然队列剖解，到 1020 自停时 6+ 层预计只能长到 23~25 块，**不定向扩源就永远到不了 80**。
- 存量队列：`priority_pro_untried_queue.json` 剩约 285 条未成功；`night_pro_queue.json` 共 1121 条、约 799 条尚未 `ok`。标题宽泛搜“核心板”会混入大量 STM32F103/F407 **2 层**小板，纯标题筛层数噪声大，因此本方案采用**“正文/URL 种子优先 + 标题 SoC 词次优 + 真机 `copper_layers` 唯一入库门禁”**。

### 2.4 网络与发现通道实测红黑榜（避免后续重复踩坑）

| 通道 | 实测结果 | 结论 |
|---|---|---|
| `POST https://oshwhub.com/api/search/data` | 持续 HTTP 418 | ❌ 不用 |
| `GET pro.lceda.cn/api/projects?keywords=...` | 401 Not logged in | ❌ 不用 |
| `GET oshwhub.com/explore?tag=...` / `?keyword=...` | 返回统一 152,297 字节 CSR 壳页面，内嵌列表 projectid 为 0 | ❌ 无 SSR 列表数据 |
| `pro.lceda.cn/api/projects/{uuid}` 高并发批量拉正文 | 串行单查可 200；但 **10 线程并发触发风控返回非 JSON**，慢且不稳定 | ❌ 不作为主扩源通道 |
| 外网搜索 `general_search`（`site:oshwhub.com "6层" 开发板 立创`、`"六层板"` 等短引号词） | 能直接返回 4~6 条真实工程 URL 与正文（含“打板参数：6层”） | ✅ 供种子 URL |
| `GET https://oshwhub.com/<user>/<slug>` 详情页 | 200 稳定（~113KB），`html.unescape` 后正则 `"projectid":"..."` 100% 提取工程 UUID | ✅ **种子 URL → UUID 主通道** |
| 本地 `night_pro_queue.json` 等 3 个队列标题筛高置信 SoC 词 | 共 1505 个唯一 UUID，本地匹配零网络开销 | ✅ 第二梯队候选来源 |

---

## 3. 参考依据（外部实践与论文）

1. **Thinking Machines《LoRA Without Regret》**：`https://thinkingmachines.ai/blog/lora/`
   - LoRA 挂全线性层（含 MLP）优于仅挂 attention；小任务 rank 8–32；有效 batch 不宜过大。当前先保持 `r=8`、冻结 ViT 的已验证稳定配置保证本轮可比性，是否扩 `all-linear` 留作下一轮单变量对照，避免一轮同时改多个超参无法归因。
2. **NVIDIA NeMo Agent SFT 官方文档**：`https://docs.nvidia.com/nemo/automodel/latest/recipes-e2e-examples/agent-sft`
   - 多轮轨迹结构为 `user → assistant(tool_calls) → tool response → …`；**loss 只对 assistant 与工具调用 token 计算，user/tool 返回必须 mask 掉（-100）**。本项目训练器 `encode_sample` 对非 assistant 角色统一填 `-100`，已实测 `tool` 角色样本编码通过且长度正常，完全符合该规范。
3. **LiteSearch-VL（arXiv 2608.29357）**：4B 级 VLM 轨迹 SFT 的主要收益是**行为契约/输出格式对齐**，而非全领域均匀涨点——印证“先把 schema 枚举、工具调用动作格式固定教对，再谈复杂推理”的配方重点。
4. **PRIOR（arXiv 2611.33648）与 TRACECRAFT（arXiv 2612.40269）**：重“可执行环境验证 + 筛选高质量轨迹”，而不是盲目堆失败或未验收样本——支持剔除 66 条未验收复读轨迹、坚持“门禁通过才进正样本”。
5. **ms-swift Qwen3-VL 最佳实践**：`https://swift.readthedocs.io/en/latest/BestPractices/Qwen3-VL-Best-Practice.html`（消息列表 schema 与多模态 token 预算控制）。
6. **内部既有方案衔接**：`reports/PLAN_data_train_v5.md` 的反背诵判据（prompt 中不得出现目标答案字符串）与按板划分 train/holdout 防泄漏原则（OmniLayout / SCHGEN）。

---

## 4. 自我对抗审查（逐条问：为什么这样做？隐患是什么？怎么完美解决？）

| 决策点 | 为什么这样做 | 自我对抗：可能的隐患 / 会不会白做 | 兜底与完美解决措施 |
|---|---|---|---|
| **多 PCB 工程优选铜层最多板**（已热升级 `pcb_stats_v4b.js`） | 复合电调等工程含“4层半孔控制板+6层功率板”，原脚本只开 `boards[0]` 会漏 6 层那块 | 多开文档会不会增加卡死风险、拖慢采集？ | 仅当 `boards.length>1` 时探测，且**最多探测前 4 块、单块 4.5s 超时、总预算 20s**，所有异常 `try/catch` 吞掉回退原 target；单 PCB 工程**零额外开销**。原文件已备份 `.bak_20270101`，JS 已通过 node 语法检查。 |
| **用搜索种子 URL 提 `projectid` + 标题 SoC 词扩 6+ 层** | `pro.lceda` 高并发被风控、POST 搜索 418，而详情页 GET + `unescape` 提 `projectid` 实测 100% 成功 | ① 正文写“6层”实际可能是 4 层（实测 ChameleonUltra 写“没有6层板审核限制，全用4层板”）；② STM32F103 也有 6 层板，标题 SoC 词也可能误捞 2 层底板 | **正文/标题只决定“优先剖谁”，绝不作为层数标签！** 最终入库与分层训练标签一律以 EDA 真机剖解出的 `copper_layers >= 6` 为唯一标准；标题筛排除 `底板/扩展板/转接板/外壳` 降噪。 |
| **P0 采集只跑到“6+层 ≥45 或满 120 分钟”就切训练** | 61 块缺口一次吃满可能要 4 小时以上，会拖慢模型迭代闭环 | ① 会不会采了 2 小时 6+ 层只涨了 5 块，新数据不够？② 会不会拖到太晚还没训练？ | 设**双触发条件（提前达标或时间盒到点都切训练）**，保证 14:05 前必进训练；同时 Stage E 训完评完**自动恢复采集继续追 6+ 层 ≥80**，高多层扩容是持续滚动过程而非一次性赌博。 |
| **剔除全部 66 条 `overnight_pcb_route`** | 实测 user==assistant 复读配置，且 `route_v3_ripup` 昨夜未过门禁 | 删了之后 Track B 布线动作监督会不会太少？ | 本来这 66 条也没有动作监督（标签就是配置本身），删掉只有正收益；真正的布线能力靠离线确定性服务端执行 + 后续真机验收通过的轨迹回填（P5 支线）。 |
| **BOARD_QA 降采样而非全删（545→220）** | 降幻觉但不能完全丢掉板级问答多样性 | 留 220 条会不会还有数值编造？ | 同时用 600 条 `TOOL_TRAJ` 教“先查后答”对冲；且 P3 用 **35 题干净留出** 做纯外部尺子检验，若 mix_v3 干净留出退步，下一轮直接把 BOARD_QA 降到 0 或全改工具轨迹。 |
| **`TOOL_TRAJ` 600 条工具调用轨迹** | 教模型调用工具拿服务端精确比值/数值，根治心算除法误差与数值背诵幻觉 | ① **最大隐患**：48 题评测是无工具的 `[TASK:KNOW]` 口径，600 条 TOOL 样本会不会让模型在 KNOW 评测里也去输出 `{"tool":...}` 而不直接答，导致 48 题分数大跌？ | **已做显式隔离**：TOOL_TRAJ 全部使用独立的 system prompt `[TASK:TOOL]...`，动作要求也写明“第一步只输出工具调用JSON”；而 48 题 KNOW 题使用 `[TASK:KNOW]...`（训练集中仍有 1400+ 条同 system 的纯 KNOW 样本）。同时总控 Stage D **固定跑同一套 48 题 KNOW 口径**对比 base / mix_v2 / mix_v3，用数据检验隔离是否有效；另外新增 TOOL 行为小样抽检（若需可在评测后离线补测 `SYS_TOOL` 下是否先调工具）。 |
| **训练窗口自动关闭嘉立创 EDA** | 实测训练与采集同时跑会因内存/显存争抢崩溃 | 误关用户工程或关掉豆包 | 严格沿用 mix_v2 已安全跑通的流程：只写 `STOP_RELOGIN.flag` 停采集 → 只对标题含“嘉立创EDA”且**不含“豆包/Doubao”**的窗口发 `WM_CLOSE` → 空闲内存 <5.5GB 绝不强开训练（宁可恢复采集也不 OOM）。**绝不触碰 `PCB2` 最优板的布线/清铜操作，全程不保存任何外来开源工程。** |

---

## 5. 自动执行时间线（无需人工干预）

1. **12:05 起（已启动）**：`prep_4b_mix_v3.py` 已完成 CPU 预检（2175/72，0 跳过），`master_pipeline_v3.py` 后台启动。
2. **Stage A（约 3~8 分钟）**：解析 12 个高多层种子 URL 详情页提取 `projectid` + 本地标题高置信候选 → 生成高多层置顶 `priority_pro_untried_queue.json` → 优雅重启采集 worker 加载新队列。
3. **Stage B（最长 120 分钟，预计 12:15 ~ 14:05）**：高多层优先采集冲刺，每 60 秒刷新 `reports/master_pipeline_v3_status.json`（含当前 6+ 层块数、全局 PCB ok 数、剩余时间）。
4. **Stage C（约 28~32 分钟）**：自动停采集、释放 EDA → 跑 `mix_v3` QLoRA 180 步 → 落盘 `artifacts/lceda_4b_mix_v3/` 与 `runs/lceda_4b_mix_v3_train_report.json`（已修复训练器报告文件名硬编码覆盖问题，以后每轮独立命名）。
5. **Stage D（约 8~10 分钟）**：自动跑 `eval_layered48_v3.py` 输出 `reports/eval_layered48_mix_v3.json`（base / mix_v2 / mix_v3 三方对比）并自动生成 `docs/MIX_V3_TRAIN_EVAL_REPORT.md`。
6. **Stage E（持续）**：自动重启采集 worker 继续积累样本至 1020 与 6+ 层目标，总控写 `phase="cycle_completed_collector_resumed"`。

---

## 6. 执行后记（2027-01-01 17:45）

- Stage A–E 已全部跑完（mix_v3 训练 + 48 题评测 + 恢复采集，结果见 `docs/MIX_V3_TRAIN_EVAL_REPORT.md` 与 `reports/JOINT_BENCHMARK_REPORT.md`）。
- 后续方向已转为 `docs/STRATEGY_E2E_DRAWING_20270101.md`（换尺子 / 换数据 / 定分工 / mix_v4），其第六节记录了 2027-01-01 傍晚 A–E 落地实测（stage-2 执行桥、抄画候选、DRAW 录制器与 token 预算、mix_v4 配方骨架、分层判卷、PEFT adapter 未激活 bug 与修复、mix_v2 真身起跑线 L0 19/40 · L1 18/40 · L2 0/36）。

# mix_v5 方案：根因复盘 → 漏洞清单 → 下一步计划（2027-01-02）

> 触发：mix_v4（DRAW 增强第一轮）三把尺子分化——外部 365 新高 77.53%，内部 48 从 28→23，harness v3 L0 从 19→11、L2 仍 0/36。
> 本文先给根因与漏洞清单（全部带可复核证据），再给已执行/进行中的 mix_v5 计划。

## 0. 一句话结论

**mix_v4 的回落不是「加 DRAW 错了」，而是三件事叠在一起：① 配方用 DRAW 条数倒推总预算，把 2175 行底料砍到 397 行（KNOW 1014→119）；
② DRAW 轨迹教的是多轮 `{"actions":[...]}`，与 W 题要的「单个 JSON + netlist 映射」契约冲突，模型在 W 题上输出被截断/结构错乱；
③ harness v3 评测脚本本身有 bug：`is_t5` 永远不命中（题号是 W01..W40），全部 40 题只给 800 tokens，T4/T5 答案被系统性截断——
之前所有模型的 L0/L2 数字都被这个 bug 压低，必须先修再重测。**

## 1. 根因分析（逐条有证据）

### 1.1 配方：预算由 DRAW 条数倒推 → 底料被砍 82%

- `scratch/prep_4b_mix_v4.py::allocate_budget`：`T = floor(d / 0.45)`。d=179 → T=397 行（v3 的 2175 行的 18%）。
- 结果：KNOW 1014→119、TOOL 600→39、OTHER 561→60。mix_v4 训练包的 **字符/token 占比**：DRAW 73.4%、KNOW 7.9%、OTHER 13.0%、TOOL 5.7%。
- 内部 48 题掉分直接对应 KNOW 缩水：失败项多是数值计算差最后一档（L4_06 `viasPerTrack` 0.207 vs 0.208；L6_03 0.553 vs 0.554；L4_05 0.212 vs 0.213；L4_02 0.875 vs 1.082；L6_04 `gndNamedLayerCount` 3 vs 2）。

### 1.2 训练：固定 180 步 + 每步 1800 token 预算 → 只看了 0.77 个 epoch

- 训练循环（`train_qwen3vl4b_qlora.py`）：按长度分组交错，token 预算 1800/step 触发 optimizer step。
- mix_v4 实际：180 步、304 个 micro 样本（报告 `steps.micro=304`）= **397 行里只看了 304 行**，93 行从未出现（复现顺序模拟：DRAW 32 / TOOL 22 / OTHER 26 / KNOW 13 未见，占 25% token）。
- 已见 token 中 DRAW 占 **77.5%**、KNOW 仅 12%——模型几乎只被 DRAW 的动作 JSON 塑造。
- 历史对比：mix_v3 时 180 步也只看了 2175 行里的 304 行（14%）——「步数固定、与数据量无关」是既有隐患。

### 1.3 契约冲突：DRAW 从不教 netlist 映射，W 题却要

- DRAW 行的 assistant 只有两种输出：每轮 `{"actions":[{"tool":...,"args":{...}}]}`（≤6 个）与末条 `FINAL: {"netlist_ok":true,"behavior":"generate"}`（197/197 行如此，`loss_mask=assistant_only`）。
- 网表映射只出现在 **tool 消息**（`read_schematic_netlist` 回读 `{"nets":{...}}`）——模型只学 assistant 输出，等于从没学过「输出 netlist 映射」。
- W 题要的是单轮一个 JSON：`{"id","behavior","actions":[{"tool","args"}],"netlist":{"网络名":["R1.1",...]}}`。
- mix_v4 在 W 题上的表现（`eval/harness_pack_v3/runs/mix_v4/`）：
  - 29/40 解析失败，其中 15 个含 `"tool":"connect"`、4 个 `"circuit"`、4 个 `"add_via"`、3 个 `"place"`——把 DRAW 的动作列表塞进 `actions` 撑爆输出；
  - 11 个解析成功的里 10 个 netlist 结构错乱（如 W01 的键是引脚 `"C1.1": [...]` 而不是网络名）；
  - rubric 0/36。
- 对比 mix_v3（无 DRAW）：19/40 解析成功，netlist 非空 19 个，但仍 0/36（连接关系不符 18）——W 题本身也难，但 DRAW 把它推得更远。

### 1.4 评测 bug：harness v3 的 max_new 分级永远不生效

- `scratch/eval_harness_v3_4b.py` 旧代码：`is_t5 = any(x in tid for x in ("T4","T5"))`，题号是 `W01_…`~`W40_…`，**永远为假** → 40 题全部 `max_new=800`（T4/T5 本应 1200）。
- 证据：解析失败样本的保存原文正好截在 800 tokens（tokenizer 复核：mix_v4 29 个解析失败里 27 个 raw<2000 字且=800 tokens、1 个 raw≥2000（必截断）、仅 1 个是真·非法 JSON（W32 重复循环）；mix_v3 16 截断 / 5 真非法；mix_v2 20 / 1；base 2 / 1）。
- 影响：`reports/layered_grading_report.{json,md}` 里的 L0 解析率、L1 行为、L2 rubric（0/36）都不可信；三把尺子里这把必须先重测。
- 次要问题：`extract_json` 用 `find("{")..rfind("}")`，输出带尾随杂讯时整段解析失败；runs 目录按 tag 缓存，修好后必须换目录重跑（旧结果留档）。

## 2. 漏洞清单

| # | 位置 | 现象 | 影响 | 处置（状态） |
|---|---|---|---|---|
| V1 | `eval_harness_v3_4b.py` | `is_t5` 永不命中 → 全部 800 tokens | L0/L2 被截断压低；T4/T5 尤其 | 已修：`max_new_for_level(level)` 读任务 level；`--runs-dir/--out` 可换目录；`_truncated` 标记；`extract_json` 加 raw_decode 容错；单测 `test_eval_harness_v3_unit.py` 7/7 |
| V2 | `prep_4b_mix_v4.py::allocate_budget` | T=floor(d/0.45) 由 DRAW 条数倒推总量 | DRAW 少时砍底料（v4：2175→397） | v5 废弃：底料全量 + 新数据叠加，见 `prep_4b_mix_v5.py` |
| V3 | `train_qwen3vl4b_qlora.py` 调用参数 | steps 固定 180，与数据量无关 | v4 只覆盖 0.77 epoch（93 行未见） | v5 按 epoch 设步数（见 §4.3） |
| V4 | DRAW 数据契约 | assistant 从不输出 netlist 映射 | W 题 netlist 缺失/错乱 | 已建 `build_wformat_rows.py` → `data/wformat_traj.jsonl` 153 行（W 题同构单轮样本，同 SYS、同提交格式；模板网表 57/57 与 DRAW 真机回读逐脚一致） |
| V5 | DRAW 语料结构 | 197 条正样本里 full 只有 3 条（且全是 resistor_divider_rc）；npn 3 条 full 因 12 动作 1458–1482 tok 超 1280 进 overlen | 模型几乎没见过「整板一镜到底」 | 计划：`--full-max-actions` 调低或按模板判断；见 §5 |
| V6 | 数据量 | DRAW 179 条（54 变体，网络重命名变体为主） | DRAW 学不出完整网表 | 计划：max-var 3→6、copy-draw、新模板；见 §5 |
| V7 | 度量 | harness 只有 L0/L1/L2 一层判 | 分不清「格式错 / netlist 字段缺 / 网表错」 | 计划：三层分解（格式合法率 / netlist 字段存在率 / 网表正确率）；本轮先用 `_truncated` + rubric_why 统计 |
| V8 | report §6 建议 | 「两阶段：从 mix_v3 adapter 用 DRAW-only 增量微调」 | DRAW-only 会把 netlist 契约再打坏、且 KNOW 遗忘 | 不采用；v5 从 base 全量混训，增量方案留待 DRAW 数据充足后再评估 |
| V9 | 验证集 | val 90 行（TOOL 30/90=33% vs 训练 9.8%），训练只取前 20 条做 greedy 对照 | 监控指标代表性弱 | 记录在案，非阻塞；v5 的判分以三把尺子为准 |

## 3. mix_v4 结果复核（在修好的尺子上）

- 已用修复版重跑 harness v3 四模型（`runs_maxnew_fix1`，11:39 全部完成，wall 192.3 min）：
  `--models mix_v4,base,mix_v3,mix_v2 --runs-dir eval/harness_pack_v3/runs_maxnew_fix1 --out reports/eval_harness_v3_4b_fix1.json`
- 修正报告：`reports/layered_grading_report_fix1.{json,md}`；三层分解：`reports/harness_3level_fix1.json`。

| 模型 | L0 解析（修正后） | 撞上限截断 | netlist 非空 | L2 rubric | （旧·800 截断版 L0） |
|---|---:|---:|---:|---:|---:|
| base | 37/40 | 2 | 35 | 0/36 | 37/40 |
| mix_v2 | 19/40 | 20 | 15 | 0/36 | 19/40 |
| mix_v3 | 19/40 | 16 | 18 | 0/36 | 19/40 |
| mix_v4 | 12/40 | 27 | 11 | 0/36 | 11/40 |

**读法**：修正 max_new（T4/T5 给 1200）后解析率几乎不变（v3 19→19、v4 11→12、v2 19→19）——v2/v3/v4 在 1200 上限下仍撞顶（v4 19 题撞 1200、8 题撞 800）。
说明**主因不是评测 bug，而是 v2/v3/v4 真的在输出超长动作列表**；base 的短输出（最长 704 tokens、中位 282）证明 800/1200 预算对「只给 netlist」的契约足够。
旧 `reports/layered_grading_report.*`（800 截断版）保留留档，不再引用。

## 4. mix_v5 方案（本轮）

### 4.1 契约对齐数据：WFMT（已产出）

- 脚本 `scratch/build_wformat_rows.py`（单测 `test_wformat_rows_unit.py` 6/6）：
  - 来源：19 个已验证可放置模板 × 3 变体（vi=0..2，非地网络重命名 `net_vi`，与 DRAW 变体同规则）× 3 种需求措辞。
  - 题面与 harness v3 的 W 题同构：`# <id>（题面）` → `## 需求（用户原话）` → `## 可用器件清单`（位号/LCSC/型号值/引脚定义/封装，引脚定义取组件 KB 卡）→ `## 提交格式`（同一 JSON 样例 + 同一「网络名不参与判分」说明）。
  - 系统提示词与 harness v3 评测的 SYS 逐字一致。
  - 答案：`{"id","behavior":"generate","actions":[],"netlist":{网络名:[引脚,...]}}`（stage2 只用 netlist 做确定性绘制，actions 留空；base 原生输出也是 `actions: []` 形态）。
  - 网表真值：模板 nets（变体重命名后）。已核对 57/57 变体与 DRAW 真机末段 `read_schematic_netlist` 回读逐脚一致。
  - 预算：>1280 tokens 的行不入训（liion_charger_3v3_guard 9 行、breath555_typec_liion 9 行超限被过滤）→ **153 行**（17 模板 × 9），token 490–1059，均值 802。

### 4.2 训练包：mix_v5（已产出）

- 脚本 `scratch/prep_4b_mix_v5.py`（单测 `test_prep_4b_mix_v5_unit.py` 8/8）：
  - 底料 = `data/pcb_mix_4b_v3` 全量 2175 行，**一行不砍**；+ DRAW 179 行 + WFMT 153 行 = **2507 行**（val 90 行）。
  - 行占比：KNOW 40.5% / TOOL 23.9% / OTHER 22.4% / DRAW 7.1% / WFMT 6.1%。
  - **token 占比**：KNOW 24.1% / TOOL 19.3% / OTHER 29.6% / DRAW 16.8% / WFMT 10.3%（总 1.19M tokens）。
  - 硬断言：DRAW 走 `validate_draw_record`（passed/readback/DRC/FINAL netlist_ok/≤1280）；WFMT 走 `validate_wfmt_row`；非本类行不得带 `[TASK:DRAW]`；holdout uuid 81 个禁撞；encode_sample 预检 0 跳过。
  - 明确取消「DRAW≥45% 行占比」门槛：179 条 DRAW 时该门槛只能靠砍底料实现（v4 已证伪）；等 DRAW 扩到 ~1800 条再按比例收口。
- 产物：`data/pcb_mix_4b_v5/{train,val}.jsonl`、`mix_meta.json`、`reports/prep_4b_mix_v5_done.json`。
- **11:31 DRAW 扩容批次完成后重建（当前实际训练包）**：DRAW 正样本 197→**404 条**（+207 通过、+12 overlen、0 失败 0 事务失败；`data/draw_traj.jsonl` 404 行，overlen 25），重建后
  - train **2693 行**：KNOW 1014 / TOOL 600 / OTHER 561 / DRAW **365** / WFMT 153（val 111 = 底料 72 + DRAW val 39）。
  - 行占比：KNOW 37.7% / TOOL 22.3% / OTHER 20.8% / DRAW 13.6% / WFMT 5.7%。
  - **token 占比**：DRAW 29.1% / OTHER 25.2% / KNOW 20.5% / TOOL 16.4% / WFMT 8.7%（总 1.40M tokens，预检 0 跳过）。

### 4.3 训练配置（待 GPU 空闲后执行）

- 与 v3/v4 同参：`r=8, lr=1e-4, grad_accum=4, max_len=1280, 4bit NF4, 冻结 ViT`，从 base 新训 adapter `artifacts/lceda_4b_mix_v5`。
- **步数按数据量定**：2507 行 / 1.19M tokens，token 预算 1800/step → 1 epoch ≈ 660 步；实测 ~2.0–2.6 s/micro、~4.4 s/step → 设 `--steps 650`、`LCEDA_TRAIN_MAX_MINUTES=45`（时间到即停，预计 0.6–0.8 epoch，覆盖量是 v3/v4 的 3–4 倍）。

### 4.4 三把尺子（训练后）

- 内部 48：`eval_layered48_v3.py --models mix_v5 --out reports/eval_layered48_mix_v5.json`（需先加 mix_v5 适配）。
- harness v3：`eval_harness_v3_4b.py --models mix_v5 --runs-dir eval/harness_pack_v3/runs_maxnew_fix1`（修好的 max_new）。
- 外部 365：`eval_external_suite.py --models mix_v5`（需加 ADAPTERS 条目）。
- 判读标准：
  - 主指标：修正尺子下 harness **L2 rubric 能否 >0/36**（首个离开 0 的模型）与 L0 解析率相对 mix_v4/v3 的变化；
  - 内部 48 应回到 ≥28/48（v3 水平）；外部 365 退化 ≤1pt（守卫线）；
  - 若 L2 仍 0 且 L0 无改善 → 问题在 W 题能力本身（题面长、30–53 脚），转 §5 扩数据 + 检查训练分布与 W 题差异；
  - 若 L2>0 但内部仍低 → 调 KNOW 权重/步数。

## 5. DRAW 扩容计划（需 EDA 桌面会话，下一阶段）

1. **19 模板 max-var 3→6**：57→114 变体（vi=3..5 继续网络重命名 `_3.._5`），约 +190 条 segment 记录（需真机录制，约 4–5 h）。
2. **full 模式修正**：`--full-max-actions 12` 只覆盖 resistor_divider_rc 一个模板（8 动作）；npn 12 动作 1458–1482 tok 超限进 overlen。→ 改为按模板实测 token 判定（或用 `--full-max-actions 11`），把 npn 3 条从 overlen 救回（改走 segment）。
3. **copy-draw（47 块干净开源板）**：`data/oshwhub/copy_draw_candidates.jsonl` 47 板、813 个 LCSC；`actions/pin_table.py` 只有 35 件，**0 块板全覆盖**，缺 987 处；3 块板只缺 2 件、3 块缺 6–8 件。→ 先在 EDA 探针补 top-N 缺失器件的引脚几何（写 `register_probed_pins.py` 流程），再录 copy-draw 轨迹（需新写录制器）。
4. **新模板**：补 MCU/继电器/Type-C 等中大型板模板（当前 19 个里 17 个 ≤ 25 动作）。
5. 数据达标（DRAW ≥1500–2000）后再按 P0-4 配方（DRAW≥45%）做 mix_v6。

**注意**：headless 会话不继承桌面登录态（历史实测「尚未登录」），DRAW/copy-draw 录制必须用桌面会话（需打开并登录嘉立创EDA专业版）；当前 EDA 已关闭（`doctor connected=false`、`session list=[]`）。

## 6. 当前状态（2027-01-02 11:45）

- ✅ V1 修复 + 单测；harness 四模型修正版重测完成（`runs_maxnew_fix1`，见 §3 表）。
- ✅ WFMT 153 行；✅ DRAW 扩容批次完成（max-var 6 + npn 分段修复：+207 正样本，DRAW 正样本 404 条）；✅ mix_v5 包 2693 行（§4.2）。
- ⏳ 11:41 起训 mix_v5（`artifacts/lceda_4b_mix_v5`，steps 700、LCEDA_TRAIN_MAX_MINUTES=45、token 预算 1800/step；日志 `reports/mix_v5_train.log`）。
- ⏳ 训练完 → 内部 48 / 外部 365 / harness v3（runs_maxnew_fix1）→ 报告 → 提交推送。
- ⏳ copy-draw 47 板：现有 pin_table 35 件下 0 板全覆盖，贪心探针前 59 个缺件仍覆盖不了任何一块（缺 987 处），成本高，排在变体扩容之后。

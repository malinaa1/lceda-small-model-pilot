# 数据处理与训练方案 v5（修订版，2026-12-31）

> 本方案替代此前“直接拿 22.5k 切片混训”的做法。所有结论都对照过官方/开源实践与公开论文（见 §2），并在 §8 做了自我对抗审查。

## 0. 一页结论

| 项 | v4 之前（要废掉的做法） | v5（本方案） |
|---|---|---|
| 样本构成 | 92% 是背板子（comp_item/net_pins 填空） | 五类任务分层：AGENT 动作轨迹 / TEMPLATE 模板选择 / NET 设计推导 / VLM 图文 / EDGE 边界，背诵型 ≤ 25% |
| 范式隔离 | 三种输出混在一起训 | 每条样本带 `task_type` 标签 + 不同 system prompt；**两阶段训练**（先多任务知识/模板，后 AGENT 轨迹） |
| 多模态 | 纯文本训 VLM | 用铜层截图造图文样本（层识别/走线统计/铺铜判断），VLM 名实相符 |
| 动作轨迹 | 一条没有 | 真实闭环回读造 200–500 条（成功:失败修正 = 8:2） |
| 泄漏防护 | 只排除题包 | 板级 90/10 切分 + holdout 题包 uuid 级排除 + 去重 |
| 训练配置 | r=8 只挂 attention? | QLoRA 4bit NF4 + LoRA **all-linear** + r=16/α=32 + lr 1e-4 起步 + 有效 batch<32 + 只对 assistant token 计 loss |

## 1. 现状盘点（截至 2026-12-31）

- 主表 `data/oshwhub/fingerprints_v4.jsonl`：**505 块**（专业版 373 + 标准版迁移 132），6 层以上仅 12 块，2 层 351 块。
- 资产 `data/oshwhub/assets/<uuid>/`：第一轮 372/372 已跑完，第二轮接力中（目标 505/505），每块 = 铜层截图 PNG + `netlist_protel2.txt` + `netlist_jlceda.json`。
- 切片 `slices_v4.jsonl`：22,535 条（board_profile 505 / layer_length 1,166 / net_pins 8,472 / comp_item 12,392）；网表补齐后预计 45k+。
- SFT 粗转 `sft_v4.jsonl`：22,535 条纯文本 messages，无 task 标签、无图、无轨迹。
- 模板选择范式（4B v10）：holdout 14/14（9 命中 + 3 拒答 + 2 边界）；DeepSeek 干净轮 8/13。
- 题包：v2 14 题 + 新建 v3 40 题（2/4/6 层各 12 + 边界 4，`eval/harness_pack_v3/`）。
- 事故/坑清单在 §9。

## 2. 参考依据（外部实践 + 论文）

**LoRA / QLoRA 配置**
- Thinking Machines《LoRA Without Regret》：LoRA 挂**所有线性层（含 MLP）**，attention-only 加 rank 也补不回来；最优 lr ≈ FullFT 的 **10×**（短训 ~15×）；rank 按数据量选，小任务 8–32；有效 batch 不宜过大（建议 <32）；RL 用低 rank（1–32）即可。`https://thinkingmachines.ai/blog/lora/`
- Aquanode LoRA 指南（2026）：默认 rank 16 + `target_modules="all-linear"`，dropout 0.05，QLoRA 4bit NF4 在 BF16 放不下时用。`https://www.aquanode.io/blog/lora-fine-tuning-guide`
- Nodus lr 综述（2026-12）：LoRA/QLoRA 扫 {5e-5, 1e-4, 2e-4, 4e-4}，warmup ~3% + cosine。`https://www.nodus-compute.ai/blog/learning-rate-for-llm-fine-tuning/`
- PEFT/QLoRA 常规：`alpha` 取 rank 的 1–2 倍或固定、loss 要 mask 掉 prompt、合并时 base 必须一致。

**Qwen-VL 系微调官方实践**
- ms-swift Qwen3-VL 最佳实践：多模态 dataset jsonl 用 messages 格式，可设 `IMAGE_MAX_TOKEN_NUM` 控制图像 token 预算。`https://swift.readthedocs.io/en/latest/BestPractices/Qwen3-VL-Best-Practice.html`
- Qwen-VL-Series-Finetune（社区实现）：**QLoRA 不要和 vision LoRA / 解冻视觉塔同用**；冻结视觉分支要 `--freeze_vision_tower True --vision_lora False`；只训文本 adapter 用 `--lora_enable True --freeze_llm True` 配 vision 冻结。`https://github.com/2U1/Qwen-VL-Series-Finetune`
- 阿里云百炼：多模态 SFT 单图宽高 ≤1024px；图像 token 由缩放后像素/max_pixels 决定。`https://help.aliyun.com/zh/model-studio/text-generation-tuning-data-upload-rules`

**Agent / 工具调用 SFT 数据**
- NVIDIA NeMo Agent SFT：多轮轨迹 = user → assistant(tool_calls) → tool response → …；**loss mask 只对 assistant 与 tool-call token 计**，user/tool 输出遮掉。`https://docs.nvidia.com/nemo/automodel/latest/recipes-e2e-examples/agent-sft`
- 阿里云 PAI Agent tool-call 蒸馏：从角色→合成多步任务→需求模糊化（教模型主动追问）→工具校验→教师 rollout→按 rubric 选最优轨迹。`https://help.aliyun.com/en/pai/agent-tool-call-distillation`
- TRACECRAFT（arXiv 2612.40269）：在**可执行环境**里合成+验证 agent 轨迹，质量闸门=规则检查+模型评估+不变量，8k 轨迹/90k 可训轮次能提升 Qwen3-4B/8B。
- Orchard（arXiv 2605.15040）：两阶段 = 教师轨迹 SFT → 环境奖励 RL。
- LiteSearch-VL（arXiv 2608.29357）：Qwen3-VL-2B/4B 单卡 LoRA 蒸馏轨迹，**主要收益是行为契约（会发正确格式的工具调用）**，不是均匀涨点——说明轨迹 SFT 对 4B 有效但要先对齐格式。
- PRIOR（arXiv 2611.33648）：SFT 数据里“调用前推理”的质量比调用次数重要，应做筛选而不是堆量。

**PCB/原理图领域多模态**
- OmniSch（arXiv 2604.00270）：1854 张真实原理图，标注符号/引脚/文本/连通图，支持结构化视觉推理。
- OmniLayout（arXiv 2607.03261）：1681 个 2–8 层真实布局+原理图配对，评布局可布线性/几何合法性/功能连通性。
- SCHGEN（arXiv 2605.30345）：生成评测三指标——可执行性/ERC 零错、空间重叠、网表准确率；**按设计（板）划分 train/test 防泄漏**。
- THEIA（arXiv 2609.35035）：布局图文数据集按 layout 维度切分，同一图纸不跨 split。

## 3. 数据流水线 v5

### 3.1 流程总览

```
epro2 工程
  → 剖解指纹 fingerprints_v4.jsonl（已有，505）
  → 资产 assets/<uuid>/（铜层 PNG + 两份网表，接力补齐）
  → 质量门（ok / 层数 / 空板 / 隔离表剔除）
  → 切片（5 类，见 3.2）
  → 任务化样本（带 task_type / meta / split / images）
  → 采样配比 → SFT jsonl（train / val）
  → 泄漏检查（holdout 题目 uuid、板级切分、去重）
  → 训练（两阶段）
```

### 3.2 五类样本（替代原来 4 类切片）

| task_type | 内容 | 输入 → 输出 | 单板上限 | 目标量 |
|---|---|---|---|---|
| `AGENT` | 动作轨迹（§5） | 需求+状态 → 动作 JSON/回读结论 | 由轨迹数定 | **200–500 条（最高优先）** |
| `TEMPLATE` | 模板选择范式（4B v10 已用那套） | 需求+器件表 → 模板名/参数 | — | 3,000–5,000 |
| `NET`（改造） | **设计推导题**：给器件表+需求，让模型推导出「网络名→引脚」，不是直接问答案 | 需求 → netlist JSON | 每板 1–3 | 8,000–12,000 |
| `VLM` | 铜层截图问答（§4） | 图 + 问题 → 答案 | 每板 2–6 | 4,000–8,000 |
| `EDGE` | 拒答/追问/边界 | 需求 → behavior=refuse/ask | — | 500–1,000 |

**被砍掉/降权的样本**：
- 原 `comp_item`（12,392 条“位号是什么”→ 直接看 BOM）→ 只保留 10–15% 作为基础事实样本，或转成“给器件表补全缺失字段”的填空但限量；
- 原 `net_pins` 直接问答 → **改写为 NET 设计题**（从同板网表反向生成“需求描述”作为 prompt，答案才是 pins），且每板限量防背诵；
- 原 `board_profile`/`layer_length` 保留但限量（每板 1–2 条）。

> 反背诵判据：任意样本的 prompt 里不能出现目标答案的字符串（板内网表、pins 列表），板名允许出现但不得作为唯一解题线索。

### 3.3 样本 schema（SFT 统一格式，兼容 ms-swift/TRL）

```json
{
  "task_type": "AGENT | TEMPLATE | NET | VLM | EDGE",
  "id": "board_uuid#kind#idx",
  "board_uuid": "…",
  "split": "train | val",
  "images": ["assets/<uuid>/L1_Top_Layer.png"],
  "messages": [
    {"role": "system", "content": "[TASK:AGENT] …（该类任务固定系统提示）"},
    {"role": "user", "content": "…"},
    {"role": "assistant", "content": "…"}
  ],
  "loss_mask": "assistant_only",
  "meta": {"layer": 4, "source": "pro", "verified": true}
}
```
- system prompt 带 `[TASK:xxx]` 前缀做**范式条件隔离**；
- `loss_mask: assistant_only`：user/system/tool 输出不计 loss（对照 NeMo 做法）；
- 多模态样本 `messages.content` 用 `[{"type":"image","image":...},{"type":"text","text":...}]` 结构（ms-swift/Qwen-VL 通用）。

### 3.4 切分与去重（防泄漏）
- **板级切分**：按 `board_uuid` 做 90/10 train/val，同板的所有样本只进同一侧（SCHGEN/THEIA 同理）；确定性哈希分（不用随机种子漂移）。
- **holdout 排除**：`eval/harness_pack_v2` 与 `v3` 的题面/期望网表涉及的器件+板名关键词，凡命中即从 train 剔除（做题包时已记录题目集合，脚本里做字符串匹配 + 人工复核）。
- **去重**：对 `(task_type, prompt)` 做归一化 sha1 去重；`images` 同图的重复问答保留 ≤2 条。
- **隔离样本**：`quarantine_*.jsonl` 永不过流水线。

### 3.5 采样配比（token 预算视角，而非条数）
- 按 token 计目标：AGENT 20–25% / TEMPLATE 15% / NET 25% / VLM 20% / EDGE 10% / 事实型 ≤5%。
- 过采样：AGENT 轨迹每条过采样 2–3×（数量少但价值高）；EDGE 按类别均衡（refuse:ask = 1:1）。
- 同一层数内按 2/4/6 层配额上限，防止 2 层淹没（建议上限 2 层 ≤55%，4 层 ≤35%，6+ 层 ≥10%）。

## 4. VLM 图文样本（用现有资产，不依赖坐标）

现有资产每块有：各铜层 PNG（`L{n}_{Name}.png`）、两份网表、指纹数值（层数、走线长度、铺铜数 `pours/poured`、线宽分位、45° 合规率）。据此造图文题：

| 子类 | 输入（图+问题） | 答案 | 每板条数 |
|---|---|---|---|
| 层识别 | 某层图 → “这是第几层/什么层名？该层有走线吗？” | 层ID/层名/有无线 | 1–2 |
| 走线统计 | 顶层图 → “该层走线长度(mil)？”（答案来自 len_by_layer 真值） | 数值 | 2（Top/Bottom） |
| 铺铜判断 | 某层图 → “这块板有几层铜、其中几层铺了铜？” | pours/poured | 1 |
| 线宽判断（粗档） | 某层图 → “该层主要线宽属于细(<8mil)/中(8–15)/粗(>15)” | 由 w_p50 分档 | 1–2 |
| 空层/单面板识别 | 图 → “这是单面板还是双面板？” | 由 copper_layers/层图判断 | 1 |

- 截图压缩：长边 ≤1024px（百炼限制），每张图 token 预算用 `IMAGE_MAX_TOKEN_NUM≈256–512` 控制，否则多图样本会把 max_len 1280 吃爆——**典型误操作：把整张高清图拼进 max_len 1280 的纯文本训练**。所以 VLM 样本单独成集合：要么单独一轮训练（图像 token + 文本合并计长度，单图 + 短问 + 短答，控制在 1280 内），要么降到 256 token 小图。推荐**单图 + ≤40 token 文本**，max_len 仍 1280 够。
- 不造“器件坐标/布局建议”题：现有资产没有坐标，硬造会变成胡编（对应后续 `export_assets.js` 加坐标导出后再补 `LAYOUT` 子类）。

## 5. AGENT 轨迹数据（核心，必须真实闭环）

### 5.1 轨迹来源（三条）
1. **模板库可执行任务**：H01–H09 模板 + v3 里 24 道双/四层简单题，走真实 EDA API：`状态查询（当前工程/画布/文档） → 生成动作（放器件/连线/设置） → 执行 → 回读（netlist/DRC/截图） → 校验（网表断言 + ERC） → 通过则结束 / 失败带错误码回一步修正`。
2. **教师蒸馏 + 拒绝采样**：DeepSeek（或强模型）产生初始动作序列 → 服务端执行 → 只保留 verifier 通过的轨迹（对照 TRACECRAFT/LiteSearch-VL 的 rejection sampling）。
3. **失败修正轨迹**：故意保留第一次错误 + 回读报错 + 第二次修正成功，比例 20%，训练模型从报错中恢复的能力（这是 DeepSeek 干净轮 8/13 里失败题的主要成因）。

### 5.2 轨迹格式
```json
{"task_type":"AGENT","id":"traj_0001","board_uuid":"…","split":"train",
 "messages":[
   {"role":"system","content":"[TASK:AGENT] 你是嘉立创EDA专业版助手，只输出 JSON 动作；每次动作后必须回读验证。可用工具：eda.*（open_project/create_schematic/add_component/connect_pin/create_wire/run_drc/export_netlist/screenshot/get_board_state）"},
   {"role":"user","content":"做个 5V 转 3.3V 的板子，带电源指示灯"},
   {"role":"assistant","content":"{\"tool\":\"eda.open_project\",\"args\":{...}}"},
   {"role":"tool","content":"{\"ok\":true,\"project_id\":\"…\"}"},
   {"role":"assistant","content":"{\"tool\":\"eda.place_component\",\"args\":{...}}"},
   {"role":"tool","content":"{\"ok\":true,\"readback\":{...}}"},
   {"role":"assistant","content":"FINAL: {\"netlist_ok\":true,\"behavior\":\"generate\"}"}
 ],
 "meta":{"steps":6,"verifier":"netlist_assert_v3","passed":true,"attempts":1}}
```
- 只保留 assistant/tool_call token 计 loss；工具返回作为 observation 不计 loss；
- 每条轨迹必须带 verifier 结果（`passed`、错误类型枚举：`pin_not_found / net_mismatch / drc_error / readback_mismatch`）；
- 上限：单条 ≤ 15 步，超步数截断丢弃（对齐“每板最多 25 调用”的社区经验）。

### 5.3 数量与验收
- 先做 **50 条** 冒烟（确认 verifier + 数据生成脚本跑通）→ 再扩 **200–500 条**；
- 质量闸门：① 所有轨迹 verifier 通过或有明确失败修正闭环；② 人工抽查 10%；③ 工具名/参数 schema 100% 合法；④ 同一模板的不同轨迹去重。
- 产出：`data/traj_v1.jsonl`，同时产 `reports/traj_v1_report.md`（步数分布、失败类型分布、通过率）。

## 6. 训练配置（具体数字）

**底座**：Qwen3-VL-4B-Instruct，4bit NF4 量化（bitsandbytes），LoRA。

| 项 | 值 | 依据 |
|---|---|---|
| target_modules | `all-linear`（q/k/v/o/gate/up/down + lm_head 除外） | LoRA Without Regret / Aquanode |
| r / alpha / dropout | **16 / 32 / 0.05**（若显存/内存吃紧降 r=8，α=16） | 小任务 8–32 |
| lr | **1e-4 起步**，扫 {5e-5, 1e-4, 2e-4} | Nodus / QLoRA 10×规则 |
| 调度 | cosine，warmup 3%，weight_decay 0.0–0.01 | 常规 |
| 有效 batch | 8–16（per_device=1 × grad_accum=8–16），**<32** | LoRA 对大 batch 不宽容 |
| max_len | 1280（已测 99.9% 切片不超；超长者裁/弃） | 实测 sft_stats_v4 |
| 视觉 | 冻结 ViT（`freeze_vision_tower=True`, `vision_lora=False`）；**QLoRA 不与 vision LoRA 混用** | Qwen-VL 社区实现 |
| 精度 | bf16 计算 / 4bit 存储；不启用 liger（QLoRA 冲突） | 社区实践 |
| epoch | 2–3（小数据过采样类按上采样处理） | 经验 |
| 评测频率 | 每 100–200 step 在 val（板级留出 10%）算 loss + 抽样生成；正式只看 holdout v2/v3 | — |
| 种子/复现 | 固定 seed，记录 config hash、数据文件 sha256 | — |

**两阶段训练（关键改动）**
- **Stage 1（多任务 SFT）**：TEMPLATE + NET + VLM + EDGE + 少量事实型（限 ≤5%），每条样本带 `[TASK:xxx]` 系统前缀，训 2–3 epoch → 产出 `adapter_s1`。目标：格式对齐 + 领域知识 + 模板选择。
- **Stage 2（AGENT SFT）**：从 `adapter_s1` 继续训 AGENT 轨迹（可混 10% Stage1 样本防遗忘），1–3 epoch → `adapter_final`。
- **理由**：三种输出目标彼此冲突，混训会让“同一需求随机三种输出”；分阶段先在各自范式内建立映射，再在 adapter 上叠加动作策略（类似 Orchard/TRACECRAFT 的 SFT→RL 两段，但我们先用两段 SFT）。
- **可选 Stage 3（RLVR，不进本轮）**：有 200+ 可验证轨迹后再考虑 GRPO，rank 1–32 即可（LoRA 在 RL 里低 rank 够用），奖励 = verifier 通过 + 步数惩罚。

**不做的**：不做全参训练（8G 显存放不下）；不在 Stage1 混入 AGENT（避免格式冲突）；不做 vision LoRA（QLoRA 冲突）；不在没有 verifier 轨迹前做 RL。

## 7. 评测方案

| 指标 | 工具/数据 | 说明 |
|---|---|---|
| 连通性通过率 | `grade_harness_v2.py` + 题包 v2（13 题计分） | 与 DeepSeek 对照的主尺子 |
| 分层通过率 | 新建 40 题 v3（2/4/6 层各 12 + 边界 4） | 需把 `grade_harness_v2.py` 的 `TASKS` 指向 `holdout_tasks_v3.json`（新增 `--tasks` 参数） |
| 模板选择 | `holdout_eval_v4.py`（4B v10 口径） | 9 命中+3 拒答+2 边界 |
| AGENT 闭环成功率 | 新写 `eval/grade_agent_v1.py` | 动作 schema 合法率 / 回读一致率 / 一次通过率 / 平均步数 |
| VLM 识图准确率 | 新写 `eval/grade_vlm_v1.py` | 层识别 / 走线数值（容差 10%） |
| 人工抽检 | 每版抽 10 条 | 格式、幻觉、是否丢步骤 |

- 所有评测必须**有 n、有分层、有置信区间**（题少时用 Wilson 区间，避免 1 题=8% 的噪声被过度解读）。
- 训练前后同一评测脚本、同一题包、同一解码参数（T=0 / greedy）对比。

## 8. 自我对抗审查（为什么这样做 / 行不行 / 隐患 / 怎么解）

| # | 质疑 | 回答 | 隐患与解法 |
|---|---|---|---|
| 1 | 为什么不用 22.5k 切片直接训？ | 92% 是背板子填空，和真实任务格式不一致 | 改成 NET 设计题 + 限配额，背诵型 ≤25%；跑反背诵检查 |
| 2 | 改造成 NET 题会不会自己造出错误答案？ | 答案来自真实网表 pins，只是把 prompt 改成需求描述 | 需求描述由模板生成，脚本校验 prompt 不含答案字符串 |
| 3 | 三种范式混训行不行？ | 不行，会互相稀释 | `[TASK:xxx]` 标签 + 两阶段分离 + 评测分范式统计 |
| 4 | 板子会泄漏吗？ | 同板样本同 split + holdout uuid 排除 + 归一化去重 | 写 `check_leak.py` 自动检查，不通过不出包 |
| 5 | VLM 图片 token 会撑爆 1280 吗？ | 单图 resize ≤1024px + `IMAGE_MAX_TOKEN_NUM` 256–512，VLM 样本单独统计长度 | 实测一条超 1280 就裁剪/弃用 |
| 6 | 4bit QLoRA + VLM 有冲突吗？ | 有已知冲突：QLoRA 不能配 vision LoRA / 解冻 ViT | 严冻 ViT + `vision_lora=False`，只用文本 side LoRA |
| 7 | rank 8 够吗？ | 小任务 8–32 都行，但 LoRA 要挂 all-linear | 用 16/32；显存/内存不够再降 8/16；不挂 attention-only |
| 8 | lr 取多少？ | QLoRA 10× FullFT，社区扫 5e-5~2e-4 | 先 3 步 lr sweep 小实验再定主跑（成本很低） |
| 9 | 轨迹数据太少先训会不会过拟合？ | 会；200–500 条必须配合过采样 + 少量混训 | 先 50 条冒烟确认质量，再扩；留 10% 轨迹做 val 不放训练 |
| 10 | 没坐标怎么评布局？ | 现在评不了 | 明确不做假布局数据；等 export_assets.js 加坐标后再做 LAYOUT 子类 |
| 11 | 505 块是不是太少？ | 对训练切片够（几万条）；对“多样性”不够（2 层 70%） | 下一轮按高层配额抓 6 层+ ≥80 块，仍用 2/4/6 层配额采样 |
| 12 | RLVR 现在上不上？ | 不上，先 SFT 到能出合法动作 | 轨迹 verifier 稳定 + ≥200 条通过轨迹后再评估 GRPO |
| 13 | 评测题只有 40+14 会不会看运气？ | 会 | 分层报告 + Wilson 区间；后续扩到 60–80 题再下强结论 |
| 14 | 模型只输出动作 JSON，会不会学成“只会说 JSON 不会设计”？ | 有这个风险，但确定性服务端才是执行者，模型职责就是提议 | 用“动作合法性/回读一致/一次通过率”衡量，不拿“布线漂亮”当模型指标 |
| 15 | 会不会忘掉通用能力？ | LoRA 比全参更不易遗忘（Biderman et al.） | 混入少量通用指令样本；用 holdout 对照即可发现 |

## 9. 已知事故与坑（必看）

- 8 条 std 迁移工程 `no_pcb_no_net`（JSON 解析空）→ 已在 `quarantine_std_v4.jsonl`，不进流水线。
- fork `code:104019` 5 条、`std_blocked` 1 条 → 不重试不入库。
- `sft_stats_v4`：max_len 1280 下仅 18 条 `net_pins` 超长（超大网络），处置：裁剪为前 40 引脚或丢弃。
- 直接 HTTP 抓 oshwhub 被 418 反爬 → 必须走内置浏览器会话。
- `batch_assets_v4.py` 启动时读入 372 条，不会感知新增 132 条 → 已用接力 `chain_assets_pass2.ps1` 起第二轮。

## 10. 执行顺序与验收门槛（按序，不并行抢内存）

| 阶段 | 动作 | 产出 | 验收门槛 |
|---|---|---|---|
| P0 | 等第二轮资产跑完；重跑 `build_slices_v4.py` / `build_sft_v4.py` | 505 块 45k+ 切片 | 资产 505/505，无重复 uuid |
| P1 | 写 `scratch/build_dataset_v5.py`：五类样本 + task 标签 + split + 去重 + 泄漏检查 | `data/sft_v5/*.jsonl` + `reports/dataset_v5_report.md` | 反背诵检查 0 违规；train/val 板不交叉；holdout 0 命中 |
| P2 | 写 `scratch/build_traj_v1.py`：50 条轨迹冒烟 + verifier | `data/traj_v1.jsonl` + 报告 | 50 条 schema 合法率 100%，verifier 可复现 |
| P3 | 扩轨迹到 200–500 条（失败修正 ≥20%） | `data/traj_v1.jsonl` | 抽检 10% 通过，步数 ≤15 |
| P4 | Stage1 冒烟训练（200 step，验证显存/内存/速度）→ 全量 Stage1 | `adapter_s1` | 8G 显存不 OOM；内存余量 ≥2G；不关豆包 |
| P5 | Stage2 AGENT 训练 | `adapter_final` | AGENT 闭环成功率、v2/v3 分数不低于 Stage1 |
| P6 | 评测报告 + 消融 | `reports/REPORT_train_v5.md` | 有 n、有分层、有前后对照 |

## 11. 附：本轮不需要用户操作的事

- 不改用户原有工程；不提交 API Key；所有脚本放 `scratch/`，数据进 `data/`，报告进 `reports/`。
- 训练相关文件（`eval/`、`data/` 新增子集）不覆盖 `holdout_*` 与现有 `fingerprints_v4.jsonl`，只新增。

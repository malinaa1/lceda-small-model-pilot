# LCEDA Small Model Pilot

#嘉立创EDA AI生态热身赛

用一台 **8G 显存的消费级笔记本**，跑一个**完全本地、离线、不联网**的 3B 小模型，驱动嘉立创EDA专业版完成原理图与 PCB 设计。

核心思路：**不追求像素级 GUI 控制，把模型限定为"只说画什么"，坐标、几何、避障、验收全部交给确定性的动作层。** 模型只输出高层动作 JSON，脚本生成与校验由确定性服务端完成，最终验收只认真实 EDA 回读结果（网表、ERC/DRC、几何检查），不看任何合成分数。

> ## ⚠️ 当前执行规划
>
> **见 [`PLAN_V3.md`](PLAN_V3.md) —— 2026-12-29 起唯一权威版本。** 旧规划 `PLAN.md` / `PLAN_V2.md` 已归档至 `archive/`。
>
> 本文件记录的是**已达成现状**；`PLAN_V3.md` 定义的是**下一阶段的路线变更**：
>
> | 维度 | 现状（本 README 记录） | 规划（PLAN_V3） |
> |---|---|---|
> | 底座 | Qwen2.5-VL-3B-Instruct | **Qwen3-VL-4B-Instruct**（视觉定位代际跃迁 25.9→59.3） |
> | 泛化来源 | 权重记忆（SFT） | **电路模板库 + 检索 + 参数绑定** |
> | PCB | 仅能力验证 | **PCB 评分器 + 45° 布线器，双面板 DRC 0** |
> | 训练法 | 纯 SFT | **SFD 蒸馏冷启动 + early-init RL**（避免 OOD 退化） |
> | 器件规模 | 8~11 器件（T1~T3） | **30~48 器件（T4/T5）** |

## 这个工具解决什么问题

| 痛点 | 现有做法 | 本项目的做法 |
|---|---|---|
| 大模型直接生成底层 JS/Tcl 脚本 | 类型错误多、不可复现 | 模型只输出 `工具名 + 参数`，脚本由确定性层生成 |
| 云端 API 依赖网络、图纸数据外传 | 离线/内网环境不可用，涉密图纸不能上传 | **本地 3B + 4bit 量化，全程离线，数据不出机器** |
| "画完了但不知道对不对" | 靠肉眼 + 手工 DRC | **真实网表回读 + 断言比对 + 排版九项尺子，自动裁决** |
| 失败后反复试错 | 随机重试，越改越乱 | 画前本地几何避障，无干净路径时**诚实返回 `NO_CLEAN_PATH`** |

## 快速开始

### 环境要求

- 嘉立创EDA 专业版 **4.1.140** 及以上（`lceda-pro doctor` 需通过）
- Python 3.13，`torch 2.8.0+cu128` / `transformers 4.57.6` / `peft 0.18.0`
- 显存 ≥ 8G（4bit nf4 + double_quant，实测 allocated 2.92G / reserved 4.23G）

### 安装

```bash
git clone https://github.com/malinaa1/lceda-small-model-pilot.git
cd lceda-small-model-pilot
python -m venv .venv

# Windows
.venv\Scripts\activate
# Linux / macOS
# source .venv/bin/activate

pip install -r requirements.txt
```

> `requirements.txt` 里 pin 的是实测通过的版本（RTX 4060 Laptop 8G）。
> 无 NVIDIA GPU 时删掉 `--extra-index-url` 与两个 `+cu128` 后缀即可装 CPU 版。

### 配置工程

```bash
cp actions/workspace.example.json actions/workspace.json
# 填入你自己的测试工程 UUID（team_uuid / folder_uuid / project_uuid / schematic_uuid 等）
```

> `actions/workspace.json` 保存本机工程标识，已在 `.gitignore` 中排除，不会上传。

### 获取 EDA 会话 ID

```bash
lceda-pro session list          # 找 status: alive 的那条 sessionId
```

## 三个可运行测试案例

以下三个案例均为**真实 EDA 闭环**：清板 → 放器件 → 连线 → 回读网表 → 断言比对 → 排版评分。
把脚本里的 `SID` 换成你的 `sessionId` 后直接运行。

### 案例 1：两级 AMS1117 稳压链（8 器件 / 17 引脚 / 4 网）

```bash
python scratch/design_l2_06d.py
```

- **预期结果**：网表精确分出 `VIN5V / V3V3 / V2V5 / GND` 四网，共 17 个引脚；全部 `sch_net_pins` 断言 PASS；`layout_check` 输出 `score: 100`、`verdict: PASS`
- **考察点**：级联稳压、主链一字排开、负载链短直、去耦电容竖直对齐

### 案例 2：双通道 ADC 采样前端（8 器件 / 16 引脚 / 4 网）

```bash
python scratch/design_l2_09.py
```

- **预期结果**：`VIN5V / CH1 / CH2 / GND` 四网 16 引脚精确，断言 5/5 PASS，`score: 100`
- **考察点**：两路分压通道上下并排、单条竖干贯通、电容引脚自然压在干线上、六个独立地符号不做实体汇聚

### 案例 3：完整小模块（11 器件 / 16 引脚 / 6 网）

```bash
python scratch/design_l2_10.py     # 设计与验收
python scratch/verify_l2_10.py     # 只做验收（规避读回抖动）
```

- **预期结果**：6 网全部精确——
  `VIN5V={C1.2,U1.3}`、`V3V3={U1.2,U1.4,C2.1,C3.1,R1.1,R3.1}`、`VADC={R1.2,R2.1,R4.1}`、
  `LED_33={R3.2,D1.1}`、`CLAMP={R4.2,D2.1}`、`GND={C1.1,C2.2,C3.2,D1.2,D2.2,R2.2,U1.1}`
  7 项断言全 PASS（含 `sch_gates`，其中 `sch_drc_errors` 已清零）
- **考察点**：3.3V 稳压 + 分压采样 + 双指示 + 钳位保护集成；AMS1117 密集引脚（间距 10）无法靠旋转拉开，必须靠错列引出
- **当前限制**：排版 `score: 90`，`diagonal_wire=1`、`V3V3` 同网跨度 632 > 500，尚未收口

### 通用验收命令

```bash
python -m actions.layout_check <sessionId>        # 排版九项尺子
python -m actions.tests_geometry                  # 几何层 29 条单测
python scratch/probe_pinmap.py                    # 打印每个引脚的真实网络归属
python scratch/probe_wire_line.py <sessionId> <NET>   # 打印某网络的原始导线顶点
python scratch/dedupe_labels.py --dry             # 预演清理重复网络标签
python scratch/export_sch_png.py <sessionId> out.png  # 整页高清导出
```

> **注意**：`read_schematic_netlist` 存在读回抖动（连续调用可能返回旧快照甚至空）。
> `scratch/verify_l2_10.py` 已封装「重试直到引脚数达标」的读数逻辑，请以它为准。

## 目标验收表

对照本赛事「许愿式硬件开发」挑战目标（一句话构想 → 可编辑原理图/PCB/BOM/制造文件），逐项核验现状：

| # | 验收项 | 立项目标 | 当前状态 | 证据 |
|---|---|---|---|---|
| 1 | 一句话 → 可编辑原理图 | 端到端生成 | **部分完成**：固定网表输入下可全自动生成 | `scratch/design_l2_06d.py` 等 3 个案例 |
| 2 | 真实网表正确 | 引脚级精确 | **完成**：11 器件 22 引脚逐脚归网正确 | `scratch/probe_pinmap.py` 输出 |
| 3 | ERC 清零 | 无 ERC 错误 | **完成**：`sch_drc_errors` 已 pass | L2_10 断言 `sch_gates` |
| 4 | 排版规则达标 | 无斜线/不压器件/跨度合规 | **部分完成**：9/10 题 score 100，L2_10 待收口 | `python -m actions.layout_check` |
| 5 | 原理图 → PCB | 可编辑 PCB | **未完成**：PCB 侧仅做过跨层过孔/层面翻转能力验证，未进阶梯 | `runs/shots/pcb_v4_flip_via_1938.png` |
| 6 | BOM / Gerber / STEP 制造文件 | 可下单 | **完成**（工具层） | `eval/exports_model/` |
| 7 | 增量改版、保留已锁定约束 | 需求变更闭环复验 | **未完成** | — |
| 8 | 离线本地推理 | 不联网 | **完成**：8G 显存 4bit 量化本地跑 | `runs/lceda_train_report.json` |
| 9 | 跨厂商兼容 | 越多越好 | **进行中**：已验证 Qwen2.5-VL-3B，待扩 | 见下节 |
| 10 | 可复现开发记录 | 真实连续 commit | **完成**：全程真实 commit，非截止前一次性上传 | 本仓库 commit 历史 |

## 复杂度阶梯与达成情况

设计能力按 L1→L4 分级爬升，每级都有真实断言，不达标不进下一级：

| 级别 | 定义 | 状态 |
|---|---|---|
| **L1** | 单器件、单网络、无源 | 完成 |
| **L2** | 多器件、多网络、含稳压/分压/滤波/保护 | **L2_02–L2_09 全部通过真实回读验收**，其中 L2_06–L2_09 达 `score 100`；**L2_10 电学 7/7 通过，排版待收口** |
| **L3** | 完整板级：原理图 + PCB + BOM + 制造文件 | 待启动 |
| **L4** | 增量改版、约束锁定、可下单交付 | 待启动 |

### L2 题集（`eval/l2_tasks.json`）

`L2_01_ldo_dual_load`、`L2_02_divider_adc`、`L2_03_diode_or_gate`、`L2_04_two_stage_rc`、
`L2_05_dual_led_state`、`L2_06_cascade_ldo`、`L2_07_protect_chain`、`L2_08_three_tap_divider`、
`L2_09_adc_dual_channel`、`L2_10_module_full`

## 模型接入记录

同一作品版本、同一组测试样例（`eval/baseline_tasks.json` 36 题）验证：

| 厂商 | 模型 | 版本/量化 | 运行方式 | parse | schema | match | readback | 命令 |
|---|---|---|---|---|---|---|---|---|
| 阿里云 | Qwen2.5-VL-3B-Instruct（底座） | 4bit nf4 | 本地离线 | 0.861 | 0.500 | 0.611 | 0.417 | `python eval/model_eval.py <sid> --compact --tasks eval/baseline_tasks.json --max-new-tokens 1600` |
| 阿里云 | Qwen2.5-VL-3B + LCEDA Adapter v2 | LoRA r=16 (q/k/v/o)，7.37M 参数 | 本地离线 | **1.000** | **0.917** | **0.889** | **0.722** | `python eval/model_eval.py <sid> --adapter artifacts/lceda_adapter_v2 --compact ...` |
| 阿里云 | Qwen2.5-VL-3B + LCEDA Adapter v3 | 语义动作层，工具集 39→42 | 本地离线 | 1.000 | 0.944 | 0.917 | 0.833 | `python eval/model_eval.py <sid> --adapter artifacts/lceda_adapter_v3 --compact ...` |

- 指标含义：`parse` 输出能否解析为合法动作 JSON；`schema` 参数结构是否合规；`match` 动作序列是否与期望一致；`readback` 真实 EDA 回读是否与预期网表一致。
- **待补**：接入更多厂商（云端 API 及其他开源模型），按同一测试样例跑通后计入。
- 模型权重不入库（`artifacts/` 已在 `.gitignore`），仓库只保留训练脚本与评测报告。

## 能力边界（如实说明）

这个项目**已经做到**的是：一个稳定的**工具执行器**——给定明确任务，能可靠地把动作序列落到 EDA 里，并自我验收。

**没有做到、短期也做不到**的是：一个**自主设计师**。3B 参数无法承担电路拓扑层面的创造性推理。所有"该画成什么样"的决策，
来自确定性几何层与人工设定的布局规则；模型负责的是"读懂意图 → 选对动作 → 填对参数"。

这是**有意为之的架构选择**，不是妥协：把不确定性收进确定性的壳里，才能让结果可复现、可验收、可回滚。

## 已知限制

1. **PCB 尚未进入阶梯**：PCB 侧只验证过跨层过孔、层面翻转、跨层连接等底层能力，未做系统化训练与评分。
2. **排版评分器缺"利用率"维度**：现有九项尺子不惩罚"电路挤在图纸 1/4、大片留白"，曾出现 score 100 但视觉明显空的情况。
3. **读回抖动**：`read_schematic_netlist` 连续调用可能返回旧快照，验收侧必须带重试。
4. **导线创建偶发失败**：同参数重放即成功，已在动作层加 6 次退避重试。
5. **数据集偏窄**：SFT 集全为成功路径，缺"回读失败→修正"分支样本。

## 目录结构

```
actions/            高层动作层（确定性执行）
  tools.json        工具定义（43 条）
  executor.py       动作执行（含退避重试、避障、T 接）
  geometry.py       引脚几何表 / 避障 / 正交路径 / 路径冲突
  layout_check.py   排版九项尺子
  tests_geometry.py 几何层 29 条单测
  schematic_verifier.py  网表与线形验证
  scripts/          各动作的 JS 实现
template/           电路模板库（PLAN_V3 L4 知识层）
  library/          参考设计：网表 + 布局骨架 + 参数槽位
pcb/                PCB 评分器与 45° 布线器（PLAN_V3 P2）
eval/               评测：36 题基线 + L2 十题阶梯 + holdout 留出集
data/               SFT / 偏好数据集
scratch/           设计脚本与现场勘查工具（3 个可运行案例在此）
docs/               方案与复盘
archive/           历史规划与旧 adapter（不再作为执行依据）
PLAN_V3.md         当前唯一权威规划
m2_progress.md      逐题开发记录（含失败现场与可复用规则）
train_lceda.py      QLoRA 训练入口
```

## 授权

见 `LICENSE`。本项目知识产权归创作者所有。

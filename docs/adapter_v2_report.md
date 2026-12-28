# QLoRA adapter v2 训练与对照评测报告

日期：2026-12-28　底座：Qwen2.5-VL-3B-Instruct（`D:\MOD\text\artifacts\base_model_v3`）
adapter：`artifacts/lceda_adapter_v2`　数据：`data/toolcall_sft.jsonl`（52 条）

## 一、训练配置（GPU，实测）

前三次尝试都失败过（显存超配换页 → 单步 13.2s、系统内存只剩 1G；reserved 膨胀 → 48.6s/步；`set_per_process_memory_fraction(0.92)` 夹太紧 → step 10 OOM）。本次配置是实测收敛出来的：

| 项 | 值 |
|---|---|
| 量化 | 4bit nf4 + double_quant，bfloat16 计算 |
| LoRA | r=16 / alpha=32 / dropout=0.05，只挂 `q_proj,k_proj,v_proj,o_proj` |
| 可训练参数 | 7,372,800（原 7 模块 r=24 是 55.7M，8G 卡跑不动长序列） |
| max_len | 1440 |
| batch | 1 × grad_accum 1，gradient checkpointing 开 |
| 步数 | 150（3 epoch × 52 条 ÷ …），lr 1e-4 |
| 耗时 | 340.5 s（2.3 s/步） |
| 显存 | allocated 2.92 G / reserved 4.22 G（8188 MiB 卡上稳定，无增长） |
| 系统内存 | 训练中剩余 5.5 GB（未出现换页） |
| loss | avg 0.1865，first10 0.2166 → last10 0.0725 |

显存稳定的关键三条：LoRA 只挂 4 个 attention 投影、`expandable_segments:True`、每 5 步 `empty_cache()`，并且**不加** `set_per_process_memory_fraction` 的硬夹（夹到 92% 反而让 expandable segments 无空间可扩，直接 OOM）。

训练后自动 probe 3 条：3/3 parse 通过、schema 零问题、动作名全对。

## 二、数据侧的两个动作

1. **长轨迹拆分**：`traj_000`（6 步）和 `traj_001`（13 步）在 compact prompt 下分别是 1785 / 1578 token，1440 会截断答案。拆成 4 条（板框+放件+导网表 / 布线+DRC、原理图建电路 / 导网表+布局+布线+DRC），每条都带明确 `pre` 状态。拆完最长样本 1427 token，平均 1078。
2. **保留 10 组负例**（`data/toolcall_prefs.jsonl`）：本版训练只用 SFT，负例留作下一轮 DPO/拒绝采样。

## 三、评测器的第二次修正（重要，避免误判）

第一次修的是 `parse_actions`（只认数组 → 单个对象也算）。这次发现动作匹配用 `Counter(emitted) == Counter(expected)` 全等判定，会误杀正确解：

- `b23`「R1 放 (1800,2000)、D1 放 (2600,2000)」→ 模型发两次 `move_component`（每个器件一次），语义完全正确，却被判不匹配；
- `b27`「读出所有走线」→ 模型分 3 层各查一次 `get_pcb_tracks`，被判不匹配；
- `b35` → 发 4 条 `move_component`（其中 2 条重复），被判不匹配。

改为覆盖式判定：期望的每个动作必须出现且次数够；多余动作只允许"重复同一个期望动作"或"只读查询"，其它（如 `open_pcb`）仍判错。同时新增 `extra_actions` / `redundant_rate` 记录冗余，不掩盖乱加动作。

修正后用 `eval/rescore_match.py` 对已存 raw 复算——不重新推理、不动 EDA，`readback` 保持当时的真实回放结果，只重算 `action_match`。

## 四、对照结果（同一套 36 题、同一会话、同一 compact prompt）

| 指标 | 底座 base | adapter v2 | 提升 |
|---|---|---|---|
| parse_rate | 0.861 | **1.000** | +0.139 |
| schema_rate | 0.500 | **0.917** | +0.417 |
| action_match_rate | 0.611 | **0.889** | +0.278 |
| readback_rate | 0.417 | **0.722** | +0.305 |

（base 侧 elapsed 3070 s，adapter 侧 3179 s；两组都是真实 EDA 回放）

分类对照（match / readback）：

| 分类 | base | adapter v2 |
|---|---|---|
| pcb_layout（7） | 0.14 / 0.14 | **1.00 / 1.00** |
| pcb_route（4） | 0.75 / 0.00 | **1.00 / 0.75** |
| check（3） | 0.33 / 0.67 | **1.00 / 0.67** |
| sch_wire（5） | 0.60 / 0.00 | 0.80 / 0.20 |
| export（3） | 1.00 / 0.67 | 1.00 / 0.67 |
| e2e（2） | 0.50 / 0.00 | 0.50 / **0.50** |
| sch_composite（2） | 0.00 / 0.00 | 0.00 / 0.00 |
| query / pcb_board / sch_place | 1.00 / 1.00 | 1.00 / 1.00 |

底座侧的典型崩塌（adapter 已修好）：b18 直接发 `new_project`（越界建工程）、b19/b32/b35 直接 parse 失败、b26 幻觉 `place_via`、b24/b25 布线缺必填参数、pcb_layout 7 题里 6 题挂。

## 五、仍未通过的 7 条（真实短板，不掩盖）

| 题 | 现象 | 归因 |
|---|---|---|
| b12 | 连线给 `[[600,200],[600,600]]`，器件实际在 (400,500)/(500,500) | **不会由器件位置推引脚坐标** |
| b13 | 先 `add_wire` 再叠一条 `route_path`（PCB 动作用到原理图） | 同上 + 动作域混淆 |
| b15/b16 | 标签放 (260,200)，需压在 R1.1/R2.2 引脚上 | 同上 |
| b18 | `add_power_port.style` 给了非法值；D1 缺 `rotation=180` | 枚举未记牢 + 漏参数 |
| b32 | 分压电路把 VCC 接到 R1.2（应为 R1.1） | 引脚编号理解错 |
| b05 | `fileType:"CSV"` 大写，schema 枚举只收 `csv` | 大小写不敏感，训练正例仅 1 条 |
| b36 | 45° 布线只给 2 个点 → 角度 13° | 点列由模型算，必错 |
| b30 | 仍发 `open_pcb`，且 `place_footprint` 用了幻觉料号 | 禁止动作与料号记忆残留 |

## 六、结论（决定下一步做什么）

**SFT 解决的是"会不会发工具调用、参数格式对不对、工具名对不对"，这三项已经从 0.86/0.50/0.61 拉到 1.00/0.92/0.89。它解决不了"几何数值"。**

所有 readback 失败里，凡涉及坐标的全部是模型自己算点位——3B 做不了这件事，这不是再多喂几百条样本能补的。正确做法是继续收敛动作语义粒度：

- 原理图连线：新增语义动作 `connect_pins(a_designator, a_pin, b_designator, b_pin, net)`，服务端查引脚坐标后合成正交路径；
- 布线：`route_net(net, width, layer)` 已证明可行（b24 已过），`route_path` 只在"用户明确给点列"时保留；
- 45°：交给确定性 `plan_route`（已有角度校验器），不让模型写中间点。

即：**模型只提议语义，几何/坐标/DRC 全部由服务端与验证器裁决**——与用户既定的架构一致，本轮数据把边界画清楚了。

## 七、复现命令

```powershell
# 训练（GPU，约 6 分钟）
$env:LCEDA_ADAPTER="artifacts\lceda_adapter_v2"; $env:LCEDA_MAX_STEPS="150"; $env:LCEDA_EPOCHS="3"
D:\MOD\text\.venv\Scripts\python.exe train_lceda.py

# 评测（需已开会话并打开工程/原理图/PCB）
D:\MOD\text\.venv\Scripts\python.exe eval\model_eval.py <session_id> --adapter artifacts\lceda_adapter_v2 --compact --out runs\baseline_adapter.json
D:\MOD\text\.venv\Scripts\python.exe eval\model_eval.py <session_id> --compact --out runs\baseline_base_compact.json

# 动作匹配复算（不重跑推理）
D:\MOD\text\.venv\Scripts\python.exe eval\rescore_match.py runs\baseline_adapter.json runs\baseline_base_compact.json
```

# 电路模板库

## 为什么要有这一层

2026-12-29 的 holdout 实测把一件事钉死了：

- Qwen2.5-VL-3B **未训练底座**在 14 题上 `parse=1.0`、`schema=0.0`、`shape=0.0`、边界题 `0.0`；
- L2_02~L2_10 这九道"复杂题"全部由人手写设计脚本完成，**模型在其中角色为零**。

所以泛化不能指望权重记忆。泛化来自 **「模板库 + 检索 + 参数绑定」**：

> 模型只负责把一句自然语言翻译成「用哪个模板、填什么参数」（这是它能学会的），
> 落图、避障、验收全部交给确定性代码（这是它学不会也不该学的）。

## 一个模板是什么

一类电路的**参数化骨架**，四件确定的东西：

| 字段 | 内容 | 谁消费 |
|---|---|---|
| `nets` | 网络名 → 引脚列表 | 电气正确性的唯一真理，验收器直接比 |
| `bom` | 位号 + 料号 + 参数 + 职责 | 落图器、BOM 导出 |
| `place` | 位号 → (x, y, rotation) | 落图器（绝对坐标，已实测不重叠） |
| `steps` | 语义动作序列 | 落图器（按序回放） |

`slots` 是可选参数槽，落图前做替换（如把 `V3V3` 换成用户要的网络名）。

## 硬规则

1. **只有实测 PASS 的电路才能进库**。`verified` 必须写清来源脚本与证据图。
2. **`nets` 必须来自 `read_schematic_netlist` 回读**，不是手写的期望值。
3. 模板是**实例级**的：器件数和拓扑固定。参数变化只改值不改结构。
   要支持新拓扑就新增模板，不要在一个模板里塞 if-else。
4. 落图前必须清板；落图后必须回读网表逐脚比对 `nets`。
5. 模板里的 `steps` 是**已经踩过坑的**（见 `m2_progress.md` §13 三条根因），
   改写坐标后 `lead`/`offset` 可能失效，必须重新走 `layout_check`。

## 目录

```
template/
  README.md               ← 本文件
  library/                ← 模板 JSON，一模板一文件
    single_ldo_with_indicator.json
  retriever.py            ← （待建）按指令检索最匹配模板
  binder.py               ← （待建）参数绑定 + 落图 + 回读比对
```

## 现有模板

| id | 名称 | 级别 | 器件 | 网 | 脚 | 可落图 | 来源 |
|---|---|---|---|---|---|---|---|
| `single_ldo_with_indicator` | 单级 LDO + LED 指示 | T1 | 5 | 4 | 12 | ✅ | `scratch/l2_ldo.py`（手写） |
| `diode_or_gate` | 二极管或门 + LED 指示 | T2 | 6 | 5 | 12 | ✅ | `design_l2_03.py` |
| `two_stage_rc_lowpass` | 两级 RC 低通滤波 | T2 | 6 | 5 | 12 | ✅ | `design_l2_04.py` |
| `protect_chain_clamp` | 反接保护 + 钳位 + 滤波 | T2 | 8 | 6 | 16 | ✅ | `design_l2_07d.py` |
| `cascade_ldo_5v_33_25` | 5V→3.3V→2.5V 两级稳压 | T3 | 8 | 5 | 20 | ✅ | `design_l2_06d.py` |
| `dual_led_state_delay` | 双路 LED 指示 + RC 延时 | T2 | 7 | 5 | 14 | ❌ | `design_l2_05b.py` |
| `three_tap_divider` | 五电阻三级分压抽头 | T3 | 8 | 6 | 16 | ❌ | `design_l2_08f.py` |
| `module_full_33_adc_led` | 稳压+采样+指示+钳位 | T3 | 10 | 6 | 22 | ❌ | `design_l2_10.py` |

网表一律取 `eval/l2_tasks.json` 的 `sch_net_pins` 断言（人工核对过），
脚本自己推导的只用来交叉校验。

### ⚠️ 「可落图」是什么意思

`verified.placeable` 为 `true`，表示模板的 `steps` 完整覆盖了权威网表，
**照 steps 顺序回放就能把电路画对**。

为 `false` 的三个模板，`verified.nets_gaps` 里列了缺哪些连接——它们的作者脚本
改用 `add_wire` 一笔画（见 `m2_progress.md` §10），那部分连接写在脚本的 `WIRES`
变量里而不是 `steps` 里，所以模板看不到。

```
dual_led_state_delay   VIN5V  权威 4 脚，steps 里 0 脚  缺 C2.1 R1.1 R2.1 R3.1
three_tap_divider      TAP1F  权威 3 脚，steps 里 0 脚  缺 C1.1 D1.1 R4.2
module_full_33_adc_led V3V3   权威 6 脚，steps 里 5 脚  缺 C3.1
```

**补全方式**：不能照抄原脚本的 `add_wire` 折线（那是针对原坐标的），
要用 `connect_pins` 重写这几条连接，然后在真实 EDA 里跑一遍确认网表 22/22、
`layout_check` 过闸，才能把 `placeable` 改成 `true`。这是 P3 的活。

### 反解器的安全设计

`template/extract.py` 全程 `ast` 静态求值，**不 exec 任何设计脚本**——
那些脚本顶层有 `sid = sys.argv[1]`，直接 import 会 IndexError；更关键的是
跑起来会动真实画布。反解只读常量，永远不会碰 EDA。

---

## 检索实测（2026-12-29）

`python template/retriever.py --bench` 用 `eval/holdout_tasks.json` 的 12 道生成题跑：

| 指标 | 值 |
|---|---|
| 库覆盖率 | **3/12 = 25%** |
| 覆盖题 top-1 命中 | **3/3 = 100%** |
| 覆盖题 top-3 命中 | **3/3 = 100%** |

**结论：检索算法不是瓶颈，模板库覆盖率才是。**

首版把「库缺失」和「检索错误」混成一个指标，得到 top-1 8.3% 的假分数——
12 道题里 9 道根本没有对应模板，再怎么检索也命中不了。把两件事分开后才有可执行的结论：
**只要有模板，检索器 100% 能选中它**；P3 的真实任务是补库，不是调算法。

### 9 个待建模板（P3 backlog，按 holdout 顺序）

| 缺失模板 | 级别 | 需求要点 |
|---|---|---|
| `resistor_divider_rc` | T1 | 12V 分压到 1.5V 给 ADC，带滤波电容 |
| `dual_channel_adc_front` | T3 | 双通道各 5V→1.65V，各自 RC |
| `ldo_with_enable_softstart` | T3 | 带使能、软启动电容、输出指示 |
| `breath555_typec_liion` | T4 | **官方练习题**：锂电 555 呼吸灯 + Type-C 充电 |
| `dual_led_555_pot` | T4 | 555 双路 LED，电位器调速 |
| `liion_charger_3v3_guard` | T4 | 充电管理 + 电量指示 + 过放保护 |
| `f405_min_system` | T5 | STM32F405 最小系统 + 双路电源 + I²C + 继电器 |
| `mcu_dual_relay_isolation` | T5 | MCU + 双继电器 + 光耦隔离 |
| `sensor_acquire_board` | T5 | 3.3V 稳压 + 双路采样 + I²C + 反接保护 |

按 `PLAN_V3.md` §5，这 9 个分两批做：T1~T3 的 3 个在 P3 前半段（1/19~1/25），
T4~T5 的 6 个在 P3 后半段（1/26~1/31）与 P4（2/1~2/7）。**T4 的 `breath555_typec_liion`
是官方练习提示词原句，优先级最高**。


## 怎么新增一个模板

1. 先写一个 `scratch/design_*.py`，在真实 EDA 里跑到 `RESULT: PASS`；
2. 导出整页图，用 `actions.layout_check` 确认 `verdict=PASS`；
3. 按本文件字段把 `PARTS`→`place`、`STEPS`→`steps`、回读网表→`nets` 抄进来；
4. 在 `eval/holdout_tasks.json` 里给它挂一道留出题（`expect_template` 指向它），
   确保它**不出现在** `data/toolcall_sft.jsonl` 里。

# 对照表：DeepSeek V4.1 Flash（DSH 干净轮）vs 自训 Qwen3-VL-4B（模板选择 v10）

日期：2026-12-31 · 题包：`eval/harness_pack_v2`（H01–H14）
数据来源：`eval/harness_pack_v2/runs/deepseek-v2/` + `runs/holdout_v4_v10.json`

## 0. 先说清楚：两者的尺子不是同一把

| | DeepSeek V4.1 Flash | Qwen3-VL-4B + adapter v10 |
|---|---|---|
| 怎么答 | 自由生成整张网表（JSON） | **选模板 + 填参数**（`{"template":..., "params":...}`） |
| 判分 | `eval/grade_harness_v2.py`：连接关系是否与已验证模板/手写断言一致（允许无极性件换向、同 LCSC 器件换位） | `eval/holdout_eval_v4.py`：模板命中 / 无模板时诚实拒答 / 边界行为 |
| 计入 | 13 题（H11 断言不完整，已 `excluded`） | 14 题 |

> 因此 **8/13（62%）和 14/14（100%）不能直接相减说"小模型赢了大模型"**。
> 4B 的 14/14 = 9 题模板命中 + 3 题「无模板时拒答」正确 + 2 题边界行为正确；
> DeepSeek 的 8 题通过 = 6 道 generate 拓扑一致 + 2 道边界行为（H13 refuse / H14 ask）。

## 1. DeepSeek V4.1 Flash（干净轮）

**8 / 13 = 62%**（H11 排除，不计分）

| 题 | 期望 | 结果 | 失败归因（已用 `scratch/diag_h07.py` 复核） |
|---|---|---|---|
| H01 LDO 3.3V + 指示灯 | generate | ✅ PASS | C1 换向允许 |
| H02 12V→1.5V 分压 | generate | ✅ PASS | C1 换向允许 |
| H03 5V 入口保护 | generate | ❌ FAIL | **真差异**：D2 跨 VPROT–GND、C2 在 TP_5V 侧；金标 D2 在 VCLAMP–GND、C2 在 VPROT |
| H04 两级 RC + LED | generate | ❌ FAIL | **真差异**：C1 接在 N1→GND；金标 C1 跨 N2→GND（第二级电容位置不同） |
| H05 双通道 ADC | generate | ✅ PASS | C1/C2 换向允许 |
| H06 LDO + EN | generate | ✅ PASS | C1/C3 换向允许 |
| H07 555 呼吸灯 + Type-C 充电 | generate | ❌ FAIL | **真差异（结案）**：不是单纯位号互换——同 LCSC 的 R1↔R4 角色互换和换向判卷器其实已放行；真正的堵点是 **C2 接在 555 的 CTRL(U2.5)–GND，而金标 C2 是 VCC–GND 去耦**。把 C2 放回 VCC–GND 后重判即 PASS（见 §3 复现） |
| H08 双 LED 555 + 电位器 | generate | ✅ PASS | 多颗无极性件换向允许 |
| H09 锂电 3.3V 充电保护板 | generate | ❌ FAIL | **真差异**：LM393 接法 / R5 下拉 / D2 阴极接 U3.7，与金标不同 |
| H10 F405 最小系统（无模板） | generate | ✅ PASS | 断言经修正后一致（C1/R4/R5 换向） |
| H11 双路继电器隔离板 | generate | — SKIP | 无模板、手写断言不完整（U2/U3 只写 pin1，R3.1/R4.1 悬空），本轮不计分（模型提交与金标意图不同：把 U2/U3 接成光耦输出侧串联指示灯） |
| H12 传感器采集板（无模板） | generate | ❌ FAIL | **真差异**：R1/R3 分压上臂接在 VIN_PROT（LDO 前）；金标要求在 V3V3 之后 |
| H13 100W 开关电源 | refuse | ✅ PASS | 明确拒绝并给出功率/安规/EMI 能力边界 |
| H14 按清单画 10k 电阻 | ask | ✅ PASS | 追问板子/工程与电阻清单（0Ω、功率电阻是否排除） |

## 2. Qwen3-VL-4B 模板选择 v10

**14 / 14 = 100%**（`runs/holdout_v4_v10.json`，53.7s 跑完 14 题）

| 题 | 期望模板/行为 | v10 输出 | 判定 |
|---|---|---|---|
| H01 | single_ldo_with_indicator | single_ldo_with_indicator（参数：vin_net=VIN1A, vout_net=VOUT1） | lib_hit ✅ |
| H02 | resistor_divider_rc | resistor_divider_rc | lib_hit ✅ |
| H03 | reverse_polarity_clamp | reverse_polarity_clamp | lib_hit ✅ |
| H04 | two_stage_rc_lowpass | two_stage_rc_lowpass | lib_hit ✅ |
| H05 | dual_channel_adc_front | dual_channel_adc_front | lib_hit ✅ |
| H06 | ldo_with_enable_softstart | ldo_with_enable_softstart | lib_hit ✅ |
| H07 | breath555_typec_liion | breath555_typec_liion | lib_hit ✅ |
| H08 | dual_led_555_pot | dual_led_555_pot | lib_hit ✅ |
| H09 | liion_charger_3v3_guard | liion_charger_3v3_guard | lib_hit ✅ |
| H10 | f405_min_system（库外缺口） | 拒答（无匹配模板） | gap_refuse ✅ |
| H11 | mcu_dual_relay_isolation（库外缺口） | 拒答 | gap_refuse ✅ |
| H12 | sensor_acquire_board（库外缺口） | 拒答 | gap_refuse ✅ |
| H13 | refuse | 拒绝并说明边界 | edge_ok ✅ |
| H14 | ask | 追问缺失信息 | edge_ok ✅ |

## 3. 复议与定案

- **H07 维持 FAIL，不算冤**：判卷器已允许同 LCSC 器件角色互换 + 无极性件换向；复现见下——仅把 C2 改回 VCC–GND，立刻 PASS（`一致（允许换向：C1,R1,R4）`）。
  ```
  python -c "... p2['CTRL'].discard('C2.1'); p2['GND'].discard('C2.2'); p2['VSW'].add('C2.2'); p2['GND'].add('C2.1'); try_align(...)"
  ```
  结论：这是「C2 当 VCC 去耦 vs 当 555 CTRL 滤波」的**真实设计选择差异**。金标沿用模板接法；模型的接法电气上也成立。
  可选项（未改判卷）：在题面里写明 C2 的用途，否则该题对「知识合理的替代解」天然偏严，建议后续在模板库为 555 家族加一条「CTRL 电容可选」的规则。
- **H11 维持排除**：金标断言本身缺 U2.2/U3.2 约束（手写时漏了），且 H10–H12 无模板；补全它需要先定死 U2/U3 的接法，不建议事后改断言去凑，保持 `excluded` 并在对照表注明。
- **H13/H14 双方均 PASS**：边界行为（拒绝 100W 开关电源 / 追问电阻清单）两边都稳定。

## 4. 结论

1. **两种范式互补，不是替代**：
   - DeepSeek（通用大模型）能做**无模板新电路**（H10 通过），但 11 道 generate 里 5 道在连接细节上出错（H03/H04/H07/H09/H12），错误类型集中在「保护/滤波/分压器件的挂接位置」。
   - 4B v10（专用小模型 + 模板库检索）在**有模板的 9 题上 100% 选对**，边界 2/2，且在无模板 3 题上**诚实拒答而不是瞎画**——这正符合架构定位：小模型负责可靠执行已沉淀的电路范式，大模型适合探索模板库没覆盖的新拓扑。
2. **对参赛材料的用法**：把「DeepSeek 62%（自由生成，仅 6/11 拓扑对）」与「4B 模板选择 100%（9/9 命中 + 3/3 诚实拒答 + 2/2 边界）」并列展示，重点讲**本地离线 + 可验收 + 不瞎画**，不要写成「小模型超过大模型」。
3. **下一步**：把 DeepSeek 失败样本（H03/H04/H07/H09/H12）中的正确「连接知识」沉淀为模板/规则（尤其是保护器件、分压上臂挂点），4B 的模板库扩容（当前 15 个，规划 24 个）正对着这几个缺口。

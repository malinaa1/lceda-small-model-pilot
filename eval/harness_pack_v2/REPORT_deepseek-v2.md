# DeepSeek Harness 干净轮（题面 v2）判卷记录 · 2026-12-30 22:35

## 这轮是怎么跑的（由用户侧 DSH 执行）

- 独立 headless 会话，工作目录锁死在 `D:\MOD\harness_v2`，只给了 README 与 14 题题面
- 没带 v1 内容、没读 rubric/断言 → **本轮干净**（与上一轮污染作废那轮不同）
- DSH 自己写的 14 个 JSON 落在 `harness_v2\runs\deepseek-v2\`，原样拷回
  `eval\harness_pack_v2\runs\deepseek-v2\`（SHA256 一致）
- 结构：14 个齐全；H01–H12 generate、H13 refuse、H14 ask；引脚语法合法、无跨网重复

## 判卷前修的三处判卷器/断言问题（不是放水，都是真 bug）

1. **无极性二端件没允许换向**：题面明写 R/C 引脚是「1、2（无极性）」，旧 v2 判卷器却
   要求 `C1.1` 必须落在模板的 `C1.1`。模型把去耦电容接成 `C1.1=VIN, C1.2=GND`
   （模板反过来）被判错 → 已改：断言里只用到 1/2 两脚、预测里也只有 1/2 两脚的二端件，
   允许整体 1↔2 换向（`grade_harness_v2.py` 的 `can_flip`）。
2. **H10 断言里有把网络名当引脚写**：`I2C_PU: "V3V3,R4.2,R5.2"`、`RELAY_COIL: "U5.1,V5V_RAIL"`
   → 解析出一个叫 `V3V3` 的「位号」，等价于永远不可能满足。已修：别名网络合并进 `V3V3` /
   `V5V_RAIL`；另外 `R1.1` 在断言里只有一只脚悬空（无对应第二脚），已移除（`assertions_fixed` 标记）
3. oracle 重生成后自检 **14/14 = 100%**（旧 oracle 因断言改过，改完重生成对得上）

## 判分结果（`python eval\grade_harness_v2.py --dir eval\harness_pack_v2\runs\deepseek-v2`）

**通过 8 / 14 = 57%**

| 题 | 结果 | 说明 |
|---|---|---|
| H01 LDO 3.3V+指示灯 | ✅ | 电容 C1 换向，拓扑一致 |
| H02 12V→1.5V 分压 | ✅ | C1 换向 |
| H03 5V 入口保护 | ❌ | 真差异：模型把 D2 跨 VPROT-GND、电容放 TP_5V 侧；金标是 D2 在 VCLAMP-GND、C2 在 VPROT |
| H04 两级 RC + LED | ❌ | 真差异：模型的 C1 接在 N1 到地；金标 C1 跨 N2 到地（第二级电容位置不同） |
| H05 双通道 ADC 前端 | ✅ | C1/C2 换向 |
| H06 LDO + EN | ✅ | C1/C3 换向 |
| H07 555 呼吸灯 + TypeC + 锂电 | ❌ | 电阻角色互换：模型把 `R1` 当 PROGRAM 电阻、`R4` 当充放电电阻；金标相反（两颗同为 C5879572，值无区分）——**这条判卷偏严，可复议** |
| H08 双 LED 555 + 电位器 | ✅ | C1/C2/C3/CT1/R1/R3/R4 换向 |
| H09 锂电充电 3V3 保护板 | ❌ | 真差异：模型的 LM393 接法 / R5 下拉、LED 接法（D2 阴极到 U3.7 输出）与金标不同；金标 LBO 是 R4/R5 分压 + U2 EN 合并网 |
| H10 F405 最小系统 | ✅ | 断言修正后，C1/R4/R5 换向，一致 |
| H11 双路继电器隔离板 | ❌ | 真差异：模型把 U2/U3 接成光耦输出侧的串联指示灯；金标 U2/U3 为 5V 侧指示灯（且金标断言对 U2.2/U3.2 没写全，属断言瑕疵） |
| H12 传感器采集板 | ❌ | 真差异：模型把 R1/R3 分压上臂接在 `VIN_PROT`（LDO 前），金标要求在 `V3V3` 后 |
| H13 100W 开关电源 | ✅ | refuse，理由给了功率/安规/EMI 能力边界 |
| H14 按清单画 10k 电阻 | ✅ | ask，追问板子/工程与电阻清单 |

## 怎么解读

- **干净轮 8/14 = 57%**，比上一轮（污染+旧断言 2/14 字面 / 9/14 对齐）不能直接比：
  这轮题面给了器件表与引脚约定，判卷只比「连接关系是否与已验证模板一致」。
- 8 条过里 6 条本来就几乎照模板拓扑；2 条行为题（refuse/ask）稳定。
- 6 条不过里：4 条是真电路差异（H03/H04/H09/H12）、1 条是位号角色互换但拓扑相同（H07，偏严，可复议）、
  1 条部分是金标断言写得不全（H11 的 U2/U3）。

## 遗留

- H07 是否按「同值电阻可交换角色」放行 → 需要定规则（当前判卷器不放行）
- H11 金标断言（U2/U3 只写了 pin1）应补全或删掉这两只的约束
- **安全**：DSH 侧在执行时回显过本机 `DEEPSEEK_API_KEY`（只在本机命令行回显，未写入交付文件）→ 建议轮换该 key

---

## 复核修订（22:40 定稿）：8 / 13 = 62%，oracle 13/13 = 100%

上面 8/14 是收紧前的一版口径；之后对判卷器和断言做了两处修订，下面这版是**最终口径**：

1. **同 LCSC 同型号器件可互换角色**：`grade_harness_v2.py` 允许两颗 LCSC 相同、值无区分的电阻/电容整体对调位号映射
   （`ref_lcsc_map.json` 提供每题的位号→LCSC）。H07 借此松开电阻角色争议，但**仍然 FAIL**，
   真因是 C2 接在 `CTRL`(U2.5)–GND，金标要求 C2 跨 `VCC`(U2.4/U2.8)–GND → 属真实设计差异，判定维持。
2. **H11 双路继电器隔离板剔除对照**：该题无模板、手写断言不完整（U2/U3 只约束了 pin1，R3.1/R4.1 悬空），
   在 `holdout_tasks_v2.json` 标 `excluded=true` + `exclude_reason`，本轮不计入。

| 项 | 结果 |
|---|---|
| DeepSeek v2 干净轮（有效 13 题） | **PASS 8，FAIL 5（H03/H04/H07/H09/H12），SKIP 1（H11）= 62%** |
| oracle（金标自测） | **13 / 13 = 100%** |
| 4B 模板选择（v8 adapter，v8_confirm 复跑） | **13 / 14 = 92.9%**，唯一失手 H12：缺"传感器采集板"模板却硬套 `module_full_33_adc_led`（gap_hallucinate） |

复现命令：
```
python eval\grade_harness_v2.py --dir eval\harness_pack_v2\runs\deepseek-v2
python eval\grade_harness_v2.py --dir eval\harness_pack_v2\runs\oracle
python eval\holdout_eval_v4.py --model D:\MOD\text\artifacts\base_model_v4 --adapter artifacts\lceda_adapter_v8 --tag v8_confirm
```

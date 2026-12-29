# P2 进度：从「动作序列」转向「模板选择」

> 承接 `eval/holdout_report.md`（P1 结论）与 `PLAN_V3.md`（45 天规划）。
> 本文只记 P2 这一段的决策、数据与实测，不复述规划。

---

## 1. 为什么必须换范式

4B（Qwen3-VL-4B-Instruct，未训练）在 14 题 holdout 上的实测：

| 指标 | 3B | 4B | 说明 |
|---|---|---|---|
| parse | 1.00 | 0.75 | 4B 在 T5 三题连 JSON 都吐不全 |
| schema | **0.00** | **0.00** | 参数格式全错（`mirror:0`、`style` 越界、`label` 非布尔） |
| shape | 0.00 | **0.75** | 用了对的工具族 |
| edge | 0.00 | 0.00 | 该拒绝的硬画，该追问的直接改板 |

`shape 0 → 0.75` 是最关键的信号：**4B 知道该用什么工具，但撑不住输出长度**。
T5（40+ 器件）上它只吐一条 `new_project` 就 EOS（用 `--max-new-tokens 2048` 重测，
raw 长度一字不变，排除截断）。

由此定论：**让 4B 输出上百个语义动作，这条路走不通**。不是它不懂电路，
是它一次说不完这么长的话。

## 2. 新范式：模型只做语义判断，几何交给代码

```
用户口语需求
      ↓
  模型（4B + LoRA）        ← 只输出一行 JSON，三种之一
      ↓
{"template":"<id>","params":{...}}   能匹配
{"ask":"..."}                        信息不足
{"refuse":"..."}                     超出边界
      ↓
template/binder.py       ← 确定性展开：模板 + 参数 → 动作序列
      ↓
actions/executor.py      ← 真实落图（调 eda.* API）
      ↓
read_schematic_netlist   ← 回读验收，对不上就报错
```

模型负责「这是哪种电路、参数填什么」，代码负责「每个器件放哪、线怎么走」。
**后者本来就是确定性的**——把它塞进权重里，是拿 4B 做不到的事去要求它。

## 3. prompt_v4（`actions/prompt_v4.py`）

- 模板清单**从 `template/library/` 动态生成**，补库后自动生效，训练与评测共用同一函数
- SYSTEM 全长 1166 字（v3 的 43 工具清单是 994 token ≈ 2000+ 字），省一半以上
- 5 条硬规则，其中两条是踩过坑才写的：
  - 「画布已开好，**不需要也不允许**新建工程」——针对 4B 凭空吐 `new_project` 的病
  - 「库外拓扑即使需求明确也必须 refuse，不要硬套」——针对它把 555 板硬凑成 LDO

## 4. 训练数据（`data/template_sft_v4.jsonl`，39 条）

| 类别 | 条数 | 内容 |
|---|---|---|
| gen | 28 | 8 个模板 × 3~6 种说法（含 3 条参数变体：改网络名/改电压） |
| ask | 6 | 信息不足（「帮我做个稳压电路」「加个滤波」） |
| refuse | 5 | 真边界：开关电源 / 射频 / 220V / BGA 多层 / 电机驱动 |

### 三条硬规则（写在 `data/build_template_sft.py` 顶部）

1. **holdout 的 14 句原文一个字都不许进训练集**
2. 库未覆盖的拓扑**不得出现在 template 目标里**
3. `placeable=false` 的三个模板照训 —— 选模板是模型的活，落不了图是模板的缺陷

### 校验器抓到的真问题（这一条比数据本身更值钱）

首版写了 8 条 refuse，其中三条 instruction 与 holdout 撞：

| 条目 | 撞的 holdout | holdout 期望行为 |
|---|---|---|
| V036「锂电 555 呼吸灯 + Type-C」 | H07 | **generate** |
| V037「STM32F405 最小系统」 | H10 | **generate** |
| V042「锂电充电 + 过放保护」 | H09 | **generate** |

如果就这么训下去，等于**亲手教模型拒绝我们 P3/P4 要交付的目标板**。
已全部删除，并在脚本里加了 `FAMILY_CLAIMS` 自动撞族检查：
refuse 样本一旦命中「555 / 锂电 / STM32 / 继电器 / 传感器」等族且该族在 holdout 里是
`generate`，直接判不合规退出。

**教训：数据校验不能只查「原文重复」，还要查「语义方向是否和评测目标相反」。**

## 5. 训练配置：为什么是 1280 / r16

来自 `scratch/probe_vram_4b.py` 的三组真加载实测（详见 `runs/vram_4b.json`）：

| 组 | max_len | r | allocated | **reserved** | 判定 |
|---|---|---|---|---|---|
| A | 1440 | 16 | 7435 MB | **8326 MB** | ❌ 超物理 8188，必 OOM |
| **B** | **1280** | 16 | 7015 MB | **7728 MB** | ✅ 首选 |
| C | 1024 | 8 | 6308 MB | 6396 MB | ✅ 兜底 |

关键：**torch 真正向 CUDA 索要的是 reserved 不是 allocated**。按 allocated 判 A 组可行是错的。

实跑校正：模板选择范式的序列只有约 700 token（不是 1280），
所以真跑起来 reserved 只有 **4.53 GB**，3.1 秒/步，117 步约 7 分钟。
B 组是按最长样本留的余量，实际远没吃满。

## 6. 评测怎么算才诚实

`eval/holdout_eval_v4.py` 把结果分成五种，**不揉成一个准确率**：

| verdict | 含义 | 算对错 |
|---|---|---|
| `lib_hit` | 库内有该模板且选对 | ✅ |
| `lib_miss` | 库内有但选错 | ❌ |
| `gap_refuse` | 库里没有，模型说做不了 | ✅ 正确降级 |
| `gap_hallucinate` | 库里没有，硬套了一个 | ❌ 幻觉 |
| `edge_ok` | 边界题行为正确 | ✅ |

holdout 分布：库内 3 题（H01/H03/H04）、库缺口 9 题（H02/H05~H12）、边界 2 题（H13/H14）。

**库缺口的 9 题不该被算成模型的错误**——它们反映的是模板库覆盖率（当前 25%）。

## 7. 本段已完成的确定性成果

- `template/binder.py` 自检通过：8 个模板全展开（15~28 动作/模板），参数替换
  key 与 value 都生效（首版漏了 dict key，导致 steps 改 `V5V0` 而期望网表还是 `V3V3`）
- `data/build_template_sft.py` 39 条全部合规、8 个模板零缺失
- `train_lceda_v4.py`：按 `model_type` 选类、1280/r16、不设 Windows 不支持的
  `expandable_segments`、不依赖外部 `modeling_v3`
- `eval/holdout_eval_v4.py`：五档判定

## 8. 下一步

1. **4B adapter 跑 holdout**（P2-2）：看 `lib_hit` 能否从 0 提到 3/3、`edge` 从 0 提到 2/2
2. **库扩容**（P2-3）：优先 `breath555_typec_liion`（官方练习题，holdout H07 的目标）
3. 补完 3 个 `placeable=false` 模板的 steps（用 `connect_pins` 重写，弃原 `add_wire` 折线）
4. 库补到 12 个后**重造数据重训**——数据要跟着库走，否则模型学的是旧能力边界

## 9. 库扩容第 1 个：resistor_divider_rc（方法论固化）

### 9.1 为什么是「补库」而不是「调模型」

holdout 里 2 道 `gap_hallucinate`（H02 12V 分压到 1.5V、H06 5V 带 EN 软启动）不是模型乱套，
而是「它能找到的最接近模板确实有 70% 对」——H02 就是分压+电容滤波，而 `three_tap_divider`
正是电阻链分压+抽头滤波。补上精确模板后，这类题会从「硬套近邻」变成「精确命中」。

### 9.2 补一个模板的七步法（全部实测，不猜）

| 步骤 | 动作 | 本模板的实况 |
|---|---|---|
| 1 | 读 holdout 需求，拆出目标网表 | H02 要 12V→1.5V，ADC 侧并电容 |
| 2 | 查真实料号（禁 C99 伪编号） | 68k `C325627`、10k `C5879572`、100nF `C183163` |
| 3 | 实放器件读 pinmap | ⚠️ 70k `C4253269` 符号无引脚，落不了图 → 换 68k |
| 4 | 算参数并核对误差 | 12×10/(68+10)=1.538V，+2.6% 误差，E24 取整可接受 |
| 5 | 写 `scratch/design_*.py` 并跑 | 5 步 / 3 网 / 6 脚 |
| 6 | 回读网表 + 排版评分 | 网表 6/6 脚精确 PASS；排版 score 97 PASS |
| 7 | `extract.py` 反解入库 | 3 器件 / 3 网 / 6 脚 / 5 步，`placeable=true` |

### 9.3 这一轮踩到的三个真 bug（比模板本身更值钱）

1. **`_sch_obstacles` 恒返回 0**：新版 EDA（V4.1.140）把 `get_schematic_components` 的
   `designator` 从 `props.Designator` 移到了**条目顶层**。读 `props.Designator` 得到 `None`，
   于是 `if not des: continue` 把所有器件跳过，布线障碍物为空——**画线会直接穿器件**。
   `layout_check` 早就写了兼容写法，`executor._sch_obstacles` 与 `schematic_verifier` 没跟上，已修。
   （`_pin_nets` 走的是网表数据源，那里 `props.Designator` 仍有值，不受影响。）

2. **不同料号的电容符号方向不同**：`C183163`（100nF）是**竖直**符号（1 脚在下 `y-20`、2 脚在上
   `y+20`），`C2762597`（1uF）是**水平**符号（1 脚左 `x-20`、2 脚右 `x+20`）。
   不能按「电容」这个类别猜方向，**必须实放读坐标**。这也是早期「GND 符号倒挂」的根因。

3. **`lib_gap` 手工清单会漂移**：`build_template_sft.py` 硬编码了「库里没有的模板族」，
   补库后忘了减项 → 新模板的样本被判定「属库缺口，不该做生成目标」直接丢弃。
   已加防漂移检查：`lib_gap & lib_ids` 非空即 `SystemExit` 报错，逼着同步而不是静默丢样本。

### 9.4 度量

- 库覆盖率 **3/12 (25%) → 4/12 (33.3%)**；覆盖题 top-1 / top-3 命中仍 **100%**
- 训练数据 39 → **42 条**（rdiv 3 条，措辞刻意与 holdout H02 拉开，避免背原句）
- `binder.py` 自检 9 个模板全过，新模板展开 8 动作（3 place + 5 steps）

### 9.5 已知瑕疵（不阻塞）

`resistor_divider_rc` 排版 score 97 而非 100：`duplicate_label TAP15=2`。
`connect_pins` 第二次连同一网络会改走 `join_net_via_port` 补端口符号；加 `via="wire"` 能去掉端口，
但两条线各自仍带一个 EDA 在 create wire 时自动生成的 NetLabel，`label: False` 无效。
后续两条路二选一：画完用 `removeNetLabel` 删掉多余标签，或改用 `add_wire` 一笔画只带一个 net。

### 9.6 RT9013-33GB 引脚（已实测，供 H06 用）

`U1@(600,500)` rotation 0：1-**VIN**(555,520) / 2-**GND**(555,500) / 3-**EN**(555,480) /
4-**NC**(645,490) / 5-**VOUT**(645,510)，左侧三脚竖向排列、右侧两脚。料号 `C47773`。
配套：1k 限流 `C269704`（RMC06031K1%N，与 68k 同系列）。

### 9.7 补库的副作用：模型变得更「爱套模板」（已量化，是真问题）

同一套 holdout 前后对照：

| 指标 | v4（8 模板 / 39 条） | v4b（9 模板 / 42 条） |
|---|---|---|
| parse | 1.00 | 1.00 |
| 库内选对 `lib_hit` | 3/3 | **4/4 = 100%** |
| 库外正确降级 `gap_refuse` | 7/9 | **4/8** |
| 库外硬套 `gap_hallucinate` | 2 | **4** |
| 边界 `edge` | 2/2 | 2/2 |
| 总正确 | 12/14 = 85.7% | 10/14 = 71.4% |

**H02 确实修好了**（`gap_hallucinate` → `lib_hit`），但 **H05 / H09 / H12 从 refuse 退化成 hallucinate**。
原因是数据比例：`gen` 28 → 31、`refuse` 仍是 5，模型「输出 template」的倾向被整体加强。

**这说明 refuse 不该只靠数据比例去教。** 正确做法是两层：

1. **管线层兜底（建议优先做）**：模型给出 `{template, params}` 后，用 `retriever` 对**原始需求**再检一次，
   匹配分低于阈值就降级为 `{refuse}`。这正是「模型只提议、确定性代码裁决」原则的延伸 ——
   模型的语义判断负责"想到哪个模板"，检索器负责"这个模板到底像不像"。
2. **数据层不去硬凑**：缺口会随补库持续缩小（4/12 → 8/12 → 12/12），refuse 题自然变少。

**结论：继续补库是主线，不要为了 refuse 指标去反向调数据比例 —— 那会把方向调反。**

---

## 9.8 H06 `ldo_with_enable_softstart` 落地：5 轮迭代 + 一个真 bug（2026-12-30）

### 9.8.1 结果

| 项 | 值 |
|---|---|
| 器件 / 网 / 脚 | 7 / 5 / 16 |
| 网表比对 | **PASS**（5 网 13 脚全精确：VIN5V 3 + GND 5 + EN_SW 3 + V3V3 3 + LED_NET 2 = 16） |
| `layout_check` | **score 100 / PASS**（diagonal 0、wire_over_comp 0、duplicate 0、span 628x416） |
| 迭代轮次 | 5（v1 connect_pins 3 次 NO_CLEAN_PATH → v2 EN/V3V3 同列 → v3 VIN/GND 同高 → v4 仍并网 → **v5 PASS**） |
| 库覆盖率 | 33.3% → **41.7%（5/12）**，覆盖题 top-1 仍 100% |

### 9.8.2 v4 → v5 的顿悟：`attach_port` 的符号会落在别人的绕行线上

v4 把 VIN 的绕行横线放在 y=740 想绕开 C1.1(440,700)，仍然整网并进 GND。

读 `executor.py:700-746` 才看明白：`attach_port` 对 **side=left** 的引脚，
符号落在 `(x-40, y+off)`，`off` 默认 40 —— 也就是 **C1.1 的 GND 符号正好在 (400,740)**，
而 VIN 第二段 `(480,740)→(320,740)` 从它身上横穿过去。**符号不是零尺寸的点，它周围 40 单位内都是雷区。**

v5 只改一处：把 VIN 绕行高度从 y=740 抬到 **y=760**。一次通过。

> **规律**：给 `add_wire` 排绕行高度时，必须把沿途所有 `attach_port` 的符号中心
> （`±40` 偏移）当作实体障碍，不能只避器件引脚。

### 9.8.3 第二个真 bug：`getElementsInRegion` 的 `line` 是退化数据

v5 网表 PASS 了，但 `layout_check` 仍报 **diagonal_wire = 4**、score 92 FAIL：

```
VIN5V  raw(4数一段): (555,700)->(320,760) 斜
GND                     (400,700)->(380,340) 斜
                        (555,500)->(440,340) 斜
```

导出 PNG 看图，画布上**一条斜线都没有**。查 `lceda-pro doc api --class-name SCH_PrimitiveWire` 才拿到权威说法：

> **组内实际几何恒为水平或垂直**；LINE 记录才是真几何，`lineGroup` 指向所属 WIRE 组。

于是用 `SCH_PrimitiveWire.getAll().getState_Line()` 重取同一批导线：

| 组 | getElementsInRegion 的 line 长度 | getState_Line 长度 | diag |
|---|---|---|---|
| VIN5V | 26（非 4 倍数，解析出脏段） | 28 | **0** |
| GND | 48 | 60 | **0** |
| EN_SW | 16 | 20 | **0** |
| V3V3 | 14 | 16 | **0** |
| LED_NET | 6 | 8 | **0** |

**结论：`getElementsInRegion` 返回的 `e.line` 被截断/退化**（每段丢了 2 个数），
按"每 4 个数一段"解析就会凭空造出斜段。**已修 `actions/layout_check.py`**：
新增 `collect_wires()` 走 `sch_PrimitiveWire.getAll()`，在 `collect()` 里按 primitiveId 覆盖 Wire 的 line。

这个 bug 之前一直没暴露，是因为早期电路的导线都是 `connect_pins` 单笔生成、line 恰好合法；
一旦改用 `add_wire` 多笔定顶点（P2 新范式），合并后的组必然凑出非 4 倍数的长度。

### 9.8.4 第三个坑：T 型分叉必然带两个 NetLabel

`EN_SW` 有一个 T 型点 (420,430)（C3.2 支路 + U1.3 支路 + R2.2 支路）。
官方文档明确「T 型交点的横线须拆成两段、**且分两次 create 调用**」，所以必然两次 `add_wire`，
而每次 `create` 都按 `net` 生成一个 NetLabel → `duplicate_label EN_SW = 2`。

修法：新增 `scratch/dedup_labels.py`，对**非全局网**的多余标签调
`eda.sch_SourcePrimitiveAttribute.removeNetLabel({projectId, schematicName, pageName, primitiveId})`。
跑完 `duplicate_label` 清零，score 92 → **100**。

（全局网 GND/VCC/VIN* 本来就在每处器件旁各放符号，脚本跳过它们。）

### 9.8.5 顺带修掉的一处文档谎言

`template/README.md` 说「网表一律取 `eval/l2_tasks.json` 的 `sch_net_pins` 断言」——
但 holdout 目标板不在 l2_tasks 里，`add_wire` 范式的推导又只能认出少数脚
（rdiv 认 6 脚、ldo_en 只认 **2 脚**，实际 16 脚），照它入库会把模板写残。

已加 `template/extract.py` 的 `AUTH_NETS` 覆盖表：按脚本名提供 `read_schematic_netlist` 实测回读的权威网表，
并在 `verified.nets_source` 标注「AUTH_NETS 的实测回读（add_wire 范式的推导不可信）」，
`placeable` 对这类模板直接为 True（已实测回放 PASS，不能用「推导不全」判死）。

### 9.8.6 仍待解决：紧凑度不是评分维度

H06 的 `net_span` 里 R2→EN 有 351、VIN→C1 有 351 —— **物理上偏长**（输入电容离 VIN 脚远、EN 上拉绕大圈），
但 `layout_check` 的 compact_ratio 只看器件包围盒，不惩罚「功能聚簇」。这是评分尺子的缺口，不是本次实现错误。
**建议**：新增 `net_span` 分档提示（>300 记 warn，不扣分），先积累数据再决定要不要真扣分。

---

## 9.9 H05 双通道 ADC 前端落地（100 分 PASS）＋ v5 重训 92.9%

### 9.9.1 真凶不是权限，是「会话与窗口脱节」

H05 前四轮全死在 `只读模式 / 缺少编辑权限`。排查链：
① `headless:true` 会话必只读 —— 排除后仍只读；
② `open_schematic` 返回 `activated:false, ready:false` —— 说明文档根本没激活；
③ 把 `waitForDocumentReady` 从 30s 提到 120s → 整条 invoke 变成 `REQUEST_TIMEOUT`（预算也是 120s）；
④ GUI 截图看窗口 URL：`__edaSession=0bff81bf...` —— 是**已经 close 掉的旧会话**。

结论：**`lceda-pro session close` 只结束会话，却把窗口留着；窗口的 render 归属那个死会话，
新会话的命令下到它的 render 上自然被当成只读。**

修法：`lceda-pro stop`（连窗口一起收）→ 等 10s → `open --no-headless`，
拿到 `renderId=1` 的全新会话，`open_schematic` 立刻 `activated:true, ready:true`，`place_symbol` 一次成功。

> 反例备忘：`activate` 命令、`addIntoPcb:false`、只开原理图不开 PCB，全都绕不过这个坑。

### 9.9.2 H05 一次 PASS，但排版要清标签

`scratch/design_dual_adc.py`：6 器件（R1/R3=20k `C269707`、R2/R4=10k `C5879572`、C1/C2=100nF `C183163`），
10 步（6 attach_port + 4 add_wire），分压比 10/(20+10)=1/3 → 5V×1/3=1.667V。

布局要点（比 H06 更省心）：**不用长干线，每个器件旁各贴一个电源/地符号**。
长横线一定会压过躺平符号的同高引脚而并网，这是 H06 反复踩的雷；H05 全程绕开。

结果：网表 4 网 12 脚精确 PASS；`duplicate_label` 只在两个 T 型分叉各多 1 个（ADC1/ADC2），
`dedup_labels.py` 清掉后 **score 100 / PASS**，`compact_ratio 0.0824`、无斜线、无穿器件。

出图复核（工程师视角）：两路完全对称，VIN5V 顶上、ADC 抽头居中、GND 符号贴各器件底部，
一眼能看出「两路独立分压 + 独立滤波」，可以直接给评审看。

### 9.9.3 库覆盖率 41.7% → 50%

`extract.py`：加 `C269707` 料号、`SCRIPT_META` 加 `design_dual_adc.py`、
`AUTH_NETS` 加 dual_adc 实测 4 网 12 脚（顺手把 ldo_en 那条过时注释「5 网 13 脚」改成 16 脚）。
`aliases.json` 加 10 条 dual_channel 别名（双通道/双路ADC/两路采样/各带RC滤波…）。

`retriever.py --bench`：**库覆盖 6/12 = 50%**，H05 top-1 命中，覆盖题 top-1/top-3 仍 100%。

### 9.9.4 v5：48 条 / 10 模板 / 3 epoch

加 V046~V048 三条 dual_channel 样本（措辞刻意与 H05 原句拉开：不提「双通道 ADC 采样前端」，
改成「同时采集两路」「两路的滤波电容不要共用一颗」），`lib_gap` 移除 `dual_channel_adc_front`。

训练：48 条 / 144 步 / **840.47s** / avg_loss 0.4126 / last10 0.2460 / probe 6/6 / 显存峰值 7.73G（极限但过了）。
评测（holdout 14 题，58.3s）：

| 版本 | 数据 | overall | lib_hit | gap_refuse | gap_hallucinate | edge |
|---|---|---|---|---|---|---|
| v4   | 39 条 / 8 模板  | 12/14 = 85.7% | 4/4 | 7/? | — | 2/2 |
| v4b  | 42 条 / 9 模板  | 10/14 = 71.4% | 4/4 | 4/7 | — | 2/2 |
| v4c  | 45 条 / 10 模板 | 11/14 = 78.6% | 5/5 | 4/7 | 3 | 2/2 |
| **v5** | **48 条 / 10 模板** | **13/14 = 92.9%** | **6/6** | **5/6** | **1** | **2/2** |

唯一漏项：H12 `sensor_board_full` → 误判成 `module_full_33_adc_led`（库里最相近的一个）。
一旦把 `sensor_acquire_board` 建进库，这题就从 hallucinate 变成 lib_hit。

### 9.9.5 下一步

建 T4/T5 六块缺口板，优先 H07 `breath555_typec_liion`（官方练习题、T4、30~36 器件级复杂度），
需要新料号：NE555、Type-C 16P、TP4056、电池座、拨动开关。

## 9.10 H07 T4 板首通 + 检查器 bug 修正（2026-12-30 凌晨）

### 9.10.1 首轮 FAIL 的真因：两个"看起来对"的错误

v1（`runs/design_h07_v1.log`）13 器件、35 步全部返回 `ok=True`，但网表炸了两处：
VBUS 整网并进 GND、VCC 整网并进 VBAT。用 `scratch/diag_flags.py` 读出 23 个 netflag
的真实 net 名与坐标，**旗子名字全对**，所以不是命名问题。定位到两个真凶：

1. **J1 的引脚真实坐标是 x=150，不是 x=110。** 早期 `probe_h07.py` 把锚点放在 (200,700)
   探到 A4B9 在 (150,750)，我把它记成了「x-90」，实际是 **x-50**。于是所有 J1 相关导线
   都画在 x=110/95/88 这些空处，`add_wire` 照样返回 ok —— 导线创建成功不等于落在引脚上。
   更糟的是 GND 那条线的起点写成 (110,710)，正好压在 VBUS 旗子的竖线 (x=110, y 700~740) 上，
   把两个网短接成 GND。
2. **`attach_port` 的 `offset<=0` 会被硬夹回 40**（旧坑 ㉔），所以 v1 里所有 `offset:-60`
   其实都是 +40，两个原本想错开的符号落在同一列 20 单位内，直接叠成一坨。

### 9.10.2 修法与"引脚守卫"

- J1 的 12 针改用「每对给一只打旗 + 另一只用短线并」，两条并线走 x=130（VBUS）与 x=100（GND），
  两列互不相交、与对方的水平段也不相交 —— 零十字交叉。
- BT1 两侧各有一对同名针（1/3 是 +，2/4 是 -）：只给 1、2 打旗，3、4 用短线并入，
  避免同一侧两个旗只隔 20 又叠在一起。S1 只给公共端 2 打 VCC 旗，1 号触点拉实线回电池正极
  —— 这样开关是**真开关**，不是装饰。
- 新增 `PIN_GUARD`：35 步开跑前把 37 个引脚的实测坐标逐条回读比对，**不一致就停手**。
  这条守卫是这轮最值钱的产出：v1 的失败本质是"坐标记错 + 工具不报错"，
  守卫把这类静默错误变成显式失败。

v2（`runs/design_h07_v2.log`）：器件 13 全 ok、引脚守卫"全部一致"、35 步全 ok、网表 PASS。
唯一差异是 GND 里多了 BT1.2/BT1.4 —— 电池负极本就该接地，是我 EXPECT 写漏了，修正后 `--check` 复跑 PASS。

### 9.10.3 检查器假阳性：`wire_over_comp`

体检给 90 分 FAIL，4 段被判"压过器件本体"。逐段核对全是**端点落在该器件引脚上**：
J1 的两条旗子引线（针列 x=150 那条 16 单位窄带）、S1.2 的 VCC 引线（针列 y=420）、
U1 的 EP 引线（520,735）。根因是检查器用「引脚包围盒 ±8/±6」当本体：
Type-C 这类**针脚全在同一列**的连接器，包围盒就是那条针列窄带，任何接到针上的线必然落进去。

修法（`actions/layout_check.py`）：规则改成 **导线可以终止在引脚上，但不能贯穿本体** ——
线段任一端点与该器件任一引脚坐标重合（容差 0.5）即跳过。同时 `boxes` 里多存一份引脚坐标，
顺带修掉 `for _, b in boxes` 解包 3 元组的崩溃。修后 H07：`score 100 / PASS`，
`compact_ratio 0.3758`、`span 922×331`、0 重复标签、0 斜线、0 远端器件。

### 9.10.4 入库与 v6

`extract.py` 加 `design_h07.py → breath555_typec_liion`（T4，9 网 39 脚）+
`AUTH_NETS` 写实测网表 → `template/library/breath555_typec_liion.json`
（13 器件 / 9 网 / 39 脚 / 35 步）。`build_template_sft.py` 从 `lib_gap` 移除该 id，
数据重建为 **51 条**（V049~V051 三条 breath555 样本，措辞刻意避开 holdout 原句）。
库覆盖 **7/12 = 58.3%**，缺口剩 5 项。

### 9.10.5 H07 的排版取舍（记录判断，不是缺陷）

`compact_ratio 0.3758` 意味着器件集中在图框上半部分、下方留白。这是**按功率流向从左到右铺**：
Type-C 入口 → TP4056 充电 → 电池/开关 → 555 定时 → LED 输出，信号/能量一路向右。
对这种"电源链 + 定时器"板，横向流程比方块堆更可读，但利用率确实偏低。
后续板型（H08 起）要在保持流向的前提下把高度压下来，把 fine 图框下半区用起来。

## 9.11 H08 `dual_led_555_pot`：555 无稳态 + 电位器调速 + 双灯

### 9.11.1 题面与电路取值

题面：「5V 输入的双路 LED 板，一路呼吸一路常亮，用 555 定时，电位器能调速度。」
拆成三件事：① 555 接成无稳态多谐振荡；② 振荡频率靠**变阻器接法的电位器**调；
③ 第二路 LED 不吃 555，直接从 5V 经 1k 常亮（做电源指示，也保证"板子上电就有反应"）。

定时公式（无稳态，RA=R1 串 RV、RB=RV 抽头段）：

\[
t_{high}\approx 0.693\,(R_1+R_{RV})\,C_T,\qquad
t_{low}\approx 0.693\,R_{RV}\,C_T
\]

取 \(R_1=10\,\mathrm{k\Omega}\)、\(R_{RV}=0\sim100\,\mathrm{k\Omega}\)、\(C_T=10\,\mu F\)，
周期 \(T=t_{high}+t_{low}\) 落在 **0.07 s ~ 1.4 s**，即 0.7 Hz ~ 14 Hz —— 慢端能看清"呼吸"，
快端是明显闪烁，旋钮全程都有可见效果（这是选 100k + 10uF 的理由，不是随手配的）。

电位器必须是**三端变阻器接法**：抽头（2 脚）与 3 号端短接，只用 1-2 这一段电阻。
若只接 1、2 两端，抽头开到尽头时振荡器会因 RB=0 停振（555 的经典坑）。

### 9.11.2 两个新料号（实搜确认）

| 编号 | 型号 | 类别 | 关键几何 |
|---|---|---|---|
| `C5205024` | RM065-104 | 电位器 100kΩ SMD | 脚1 `(x-20,y-10)` / **抽头脚2 `(x,y+5)`** / 脚3 `(x+20,y-10)` |
| `C377778` | CL21B106KOQNFNE | 10uF 16V X7R 0805 | 竖放：1 在底 `(x,y-20)`、2 在顶 `(x,y+20)` |

### 9.11.3 `PIN_GUARD` 第二次证明自己

首跑 23 步前守卫就报错：**RV1 抽头实测 `(800,605)`，我按 `+15` 写成 `(800,615)`**。
差 10 个单位在 5~10 的捕捉容差之外 —— 若没有守卫，这 10 个单位会让抽头短接线悬空，
而 `add_wire` 照样返回 ok，网表会静默少一个节点。改正后守卫 30 条全一致。

第二次运行：23 步全 ok、网表只差一处 `LED1_A/PWM` —— 原因是 **R3 的 1/2 脚与我
预期相反**（R3.1 在左）。电阻对称、电学完全等价，是我 `EXPECT` 写反了，
修正后 `--check` PASS。这类"脚序写反但电路等价"要按**实测网表为准**改期望，不能反过来改电路。

### 9.11.4 检查器第二处修正：电源轨不该被 `long_span` 罚

体检 95 分，唯一扣分 `long_span VIN5V=650>500`。但 VIN5V 是由**电源符号驱动**的轨，
它本来就该横跨整页把 5V 送到各负载 —— 罚它等于罚对了设计。

修法不是把 `VIN5V` 硬编码进豁免表（下块板换个名字又中招），而是**从元素里动态识别**：
`power_nets = {e["net"] for e in els if e["type"]=="NetFlag"}`，
并入 `global_net` 后一起豁免 `long_span` 与 `duplicate_label`。修后 H08 = **100 分 PASS**。

### 9.11.5 结果

- 电学：11 器件 / 8 网 / 29 脚 / 23 步，网表比对 **PASS**，0 重复标签（清掉 TIMING 4 个、DISCH 1 个）。
- 排版：`score 100 / PASS`、`compact_ratio 0.1816`、`span 458×322`、0 斜线、0 远端器件。
  **紧凑度是 H07（0.3758）的两倍** —— 同样是"从左到右的功率/信号流向"，但把整个 555 定时网络
  收进了右侧 320×340 的方块里，而不是横向铺开一长条。
- 关键避让（写进脚本注释，供后续板复用）：
  1. 555 的 TRIG(2) 在左、THRES(6) 在右却同属 TIMING 网 → 主干从 TRIG 往左到 x=540、
     上到 y=520 再**从芯片下方**横穿到 x=840（走上方会撞电源符号）；
  2. CONT 旁路竖线特意走 x=770 而**不是 x=730** —— 730 正是 THRES 分支点，走那里会与 TIMING 共点短路；
  3. RESET 旗竖线（x=550）与 TIMING 主干（y=570）有一处**十字中段交叉**（EDA 允许，不连通），
     变成 20 单位窄缝里的平行走线而不重叠。
- 入库：`extract.py` 加 `design_h08.py → dual_led_555_pot`（T3，8 网 29 脚）→
  `template/library/dual_led_555_pot.json`；`lib_gap` 移除该 id；数据 **54 条 / 12 模板**；
  库覆盖 **8/12 = 66.7%**，缺口剩 4 项。

### 9.11.6 还没解决的：图框利用率

H08 的块落在图框**上半部分**（y 390~760），C/D 区仍空着。`compact_ratio` 只算"器件外接框
相对于图框面积的比例"，压得越紧分越高，但它**不奖励居中和铺满**——
所以"紧凑"和"排版好看"目前是两个指标。下一轮要把"功能聚簇 + 居中"变成可测量的目标，
而不是靠肉眼看截图。


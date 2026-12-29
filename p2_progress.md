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

# 题面 v2 + 判卷修正 记录（2026-12-31）

## 一、查到的两处硬伤（都是我们自己的）

### 1) 旧 rubric 的 assertions 与模板库不一致，还自相矛盾
`eval/holdout_tasks.json` 里 H01–H09 的断言是手写的，不是从 `template/library` 的已验证网表来的：

| 题 | 问题 |
|---|---|
| H03 | 同一个引脚 `D2.2` 既划进 `CLAMP` 又划进 `GND`；断言里还有模板里不存在的 `F1` |
| H07 | 同一个引脚 `U2.3` 既划进 `TIMING` 又划进 `PWM`；少了 `C2/C3/R4` |
| H08 | 同一个引脚 `U1.3` 既划进 `TIMING` 又划进 `BREATH`；少了 `C3/CT1/R2/R4/RP1/RV1` |
| H02/H05 | 断言里多出模板没有的 `C2` / `C3` |
| H09 | 断言只覆盖 10 个器件，模板是 23 个器件 |

这种断言**任何正确解都不可能全过** —— 所以上一轮 3/14 并不是模型真实水平。

**修法**：`eval/rebuild_assertions.py` → 生成 `eval/holdout_tasks_v2.json`：
- H01–H09：assertions 直接用 `template/library/<expect_template>.json` 的 `nets`（verified）
- H10–H12：无模板，保留原手写断言（已查：无重复引脚、无自相矛盾）
- H13/H14：行为题，无断言

### 2) 判卷器不认 list 型断言
模板网表的值是 `["C1.2","U1.3"]`（list），旧 `ref_groups` 用 `str(v).split(",")` 解析 → 把
`"['C1.2', 'U1.3']"` 拆成垃圾 → H01–H09 全部假失败。已修：list / 逗号串都支持。

## 二、题面 v2（`eval/build_tasks_v2.py`）

每题加「可用器件清单」：位号 / LCSC 编号 / 型号值 / **引脚定义** / 封装。

- 引脚定义是**静态 datasheet 级定义**（不是从网表反推），并与模板 verified 网表逐条交叉核对：
  - AMS1117-3.3：1=GND, 2=VOUT, 3=VIN, 4=VOUT(tab) ✔
  - RT9013-33GB：1=VIN, 2=GND, 3=EN, 5=VOUT ✔
  - NE555 / TP4056(1=TEMP…8=CE,9=EPAD) / LM393 / TL431(1=K,2=REF,3=A) / Type-C 16P / 18650 座 ✔
- 无源件：`1、2（无极性）`；指示灯：`1=阳极, 2=阴极`
- 二极管：模板里 1/2 极性不是统一约定 → 题面只给编号，判卷对 `D*`/`LED*` 允许 1↔2 互换
- H10–H12 无模板 → 用简化标准符号表（引脚号与断言一致），已脚本核对：断言位号 ⊆ 题面器件表
- **不给连接关系**：仍然只给一句人话需求，连接要模型自己推

## 三、判卷器三列

| 脚本 | 判法 |
|---|---|
| `eval/grade_harness.py` | 字面（名字+引脚必须一致） |
| `eval/grade_harness_semantic.py` | 器件/网络重命名对齐后判 |
| `eval/grade_harness_v2.py` | 按题面 v2（允许二极管换向），`--dir` 指定 run 目录 |

## 四、自检结果

| 对象 | 字面 | 对齐 | v2 |
|---|---|---|---|
| oracle（用断言自己当答案） | — | — | **14/14 = 100%** |
| 上一轮 deepseek-harness（污染，作废） | 2/14 | 9/14 | 9/14 |

> 上一轮数字从 3/14 变 9/14，全部是 rubric 修正带来的，不是重判放水。
> 该轮仍然**污染 + 无引脚约定**，不进对照表。

## 五、干净重跑包（仓库外）

`D:\MOD\harness_v2\`（不在 git 仓库内，避免 grep 扫到 rubric）：
- `README.md`：只准读本目录、提交路径 `runs\deepseek-v2\`、规则
- `submit_template.json`：空白模板（旧的模板带 H01 答案，已废弃）
- `tasks\`：14 题 v2
- 跑完把 `runs\deepseek-v2\` 拷回 `eval/harness_pack_v2/runs/deepseek-v2/` 再判：
  `python eval\grade_harness_v2.py --dir eval\harness_pack_v2\runs\deepseek-v2`

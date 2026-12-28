# 原理图 DRC / 悬空判定实测结论（V4.1.140）

本文记录 `eda.sch_Drc.check` 在嘉立创EDA专业版 V4.1.140 上的真实行为。全部结论来自 8 组对照实验，
每组都在隔离工程 `LCEDA-AI-TEST-PCB` 里通过 API 重新搭电路 + 回读 DRC 得到，不是推测。

## 1. 实验方法

- DRC 调用：`eda.sch_Drc.check(strict, false, includeVerboseError)`，返回数组，每项含 `type`、`rule`。
- 观测到的 `rule` 只有四种：`SHOWDANDLING`、`CHECKFLOATPIN`、`ONENETNAME`、`SHOWFLOATING`。
- 每组实验前清空板框以外所有原理图图元，只改一个变量（是否加标签、导线形状、放置顺序、旋转角度）。

## 2. 八组对照结果

| # | 电路形态 | DRC 结果 |
|---|----------|----------|
| 1 | 单点导线（两端都不接引脚） | `SHOWFLOATING` |
| 2 | 引脚↔引脚直线 | 只有 `CHECKFLOATPIN`（其余脚悬空），无 `SHOWDANDLING` |
| 3 | 引脚↔引脚 L 形（带 1 个拐角） | 同上，拐角本身不报 |
| 4 | 引脚↔引脚 Z 形（2 个拐角） | 同上 |
| 5 | 导线端点落在电源标识上（4 种旋转） | **必然 `SHOWDANDLING`** |
| 6 | 导线端点落在网络标签上（4 种旋转、先放标签/先放导线、导线拆成多段） | **必然 `SHOWDANDLING`** |
| 7 | 电源标识/网络标签直接压在引脚上、无导线 | 仍然 `SHOWDANDLING` |
| 8 | 引脚间导线 + 标签压在引脚上命名 + 跨块标签放导线中段 | 网表正确；DRC 只剩 2 条 `SHOWDANDLING`（两条标签辅助线） |

## 3. 根因

`add_net_label` 在 (380,500) 放标签时，会额外生成一条 30 单位引出线到 (350,500)；
`add_power_port` 会生成一条零长度线（`line:[420,500,420,500]`）。这条辅助短线没有引脚相连，
官方 DRC 就按"悬空导线"记 `SHOWDANDLING`。

尝试过的规避手段（均无效，属于"没找到解法"，不是"已证明不可能"）：
`createNetFlag` 第 6 个参数传 `false` / `true` / `undefined`；标签旋转 0/90/180/270；
先放导线再放标签；把导线拆成多条两点线；标签与引脚之间留 0 距离或留间隙。

## 4. 对验证器的处理

因此在 `schematic_verifier.py` 里把 DRC 拆成两个独立结论：

- `sch_drc_errors`：非 `SHOWDANDLING` 的项（真实 `CHECKFLOATPIN` 等）→ 不通过。
- `sch_drc_dangling_known_issue`：`SHOWDANDLING` → 只报 warn，并在 finding 的 detail 里写明
  "API 创建的标签/电源标识自带辅助短线，工具链已知问题"。

真实悬空引脚不看 DRC，看网表：`read_schematic_netlist` 里未连接引脚的 `net` 是空字符串，
这条信息不受辅助短线干扰，所以 `sch_dangling_pins` 以网表 + 几何贴合为权威来源。

## 5. 推荐画法（实测网表正确）

```
R1(400,500) + D1(700,500,rot=180)
label VCC  @ (380,500)      # 压在 R1.1 引脚上
label GND  @ (720,500)      # 压在 D1.2 引脚上
wire [[420,500],[680,500]] net LED_NET   # 引脚到引脚的直线
label LED_NET @ (550,500)   # 标签落在导线中段，命名整条网络
```

回读网表：`R1.1=VCC, R1.2=LED_NET, D1.1=LED_NET, D1.2=GND`。
DRC：2 条 `SHOWDANDLING`（两条标签辅助线），其余干净。

## 6. 已知遗留

- `SHOWDANDLING` 在当前 API 下无法彻底消除，若要"官方 DRC 严格归零"，需要等 LCEDA 开放
  不带辅助线的标签 API，或者在导出网表后绕过官方 DRC 做自建检查。
- `data/build_samples.py` 生成的训练样本仍用旧的"电源标识 + 拐角导线"画法，会被判
  `SHOWDANDLING`，后续需按第 5 节画法更新。

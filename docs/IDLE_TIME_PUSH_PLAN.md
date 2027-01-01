# 采集空闲时段三线并行推进方案与执行复盘（2027-01-01）

> 背景：用户在桌面 EDA 被后台补数据 worker 占用期间，要求利用空闲资源推进核心短板，且必须“先定计划、按优先度执行、每步改动验证复盘、不停留在一句话走一步”。

## 一、总体排期与自动接力闭环

1. **10:23 ~ 11:13（50 分钟采集冲刺）**
   - 后台补数据 worker（PID 34076）继续按高多层优先队列 + 专业版未剖队列高速剖解，每 100 块自动落盘统计快照，支持断点续跑。
   - 采集稳定性改造已生效：`safe_invoke`（Popen 文件重定向 + 超时杀整棵子进程树）根治 CLI 挂死；`pcb_stats_v4b.js` 不再逐页打开原理图，单块均速降至 **约 61~63s**，本轮成功率由修复前约 **22% 提升到 97.5%**（本轮前 41 块：40 成功 / 1 失败）。
2. **11:13 自动切入 GPU QLoRA 训练窗口**（由 `scratch/auto_train_after_collect.py` 守护，PID 38408）
   - 写 `scratch/STOP_RELOGIN.flag` 优雅停采集（150s 未退才按精确 PID 结束 worker）；
   - 调桌面会话 `pcb_Document.save()` 保存当前文档，再对所有标题含“嘉立创EDA”的可见窗口发 `WM_CLOSE` 温和退出（**绝不关闭豆包**，不硬杀 EDA 进程避免损坏工程）；
   - 确认空闲物理内存 ≥5.5GB 后启动 4B QLoRA（`train_qwen3vl4b_qlora.py`）：
     - 数据：`data/pcb_mix_4b_v2/{train,val}.jsonl`（train 1566 / val 23）
     - 参数：4bit NF4、`r=8`、`max_len=1280`、冻结 ViT、`steps=160`、`grad_accum=4`、`lr=1e-4`、`LCEDA_TOKEN_BUDGET=1800`
     - 输出：`artifacts/lceda_4b_mix_v2`；报告：`reports/mix_v2_train_report.json`
   - 若 11:13 时采集 worker 已自然停（1020 全局 ok 自停机制），守护提前进入训练窗口。

## 二、线 2 训练数据与评测集（已完成并 CPU 验证）

- `data/pcb_mix_4b_v2`：1566 train / 23 val，经训练器 `encode_sample` 预检 **0 跳过**，最大 1253 token（< 1280）。其中新增开源板 PCB 问答 545 条、铺铜缝合孔/层叠规划/狗骨过孔/槽孔避障专项样本 33 条。
- `eval/holdout_layered_48.json`：48 题按 2 层 / 4 层 / 6 层以上各 16 题配额。
  - 诚实区分：**35 题为严格干净留出集（未进训练池）**，另 **13 题为分层规则/构造题**；对外汇报时必须保留这一口径区分。47 个 holdout 工程 UUID 已从训练池锁定排除。
- 训练与推理共用紧凑提示词：`actions/template_prompt_compact.py`（884 tokens system）与 `actions/pcb_prompt.py`。

## 三、线 3 Track B 纯自写布线“飞线/压盘”根因复盘与隔离沙箱验证

### 1. 昨夜真机失败的 5 处根因（源码 + DRC 明细 + 离线快照交叉核对）
1. **假 `alt` 分支丢 MST 子树**：`route_v3_ripup.py` 中 `a→b` 走不通改连 `a→c` 后，把 `p` 标记为成功且不记失败，但原 MST 边 `b` 侧子树失去接入点，离线 `failedCount` 极小而真机产生多组飞线。
2. **回拉死墙放弃接焊盘**：`_seg_hits_foreign_pad` 膨胀矩形重叠检测与终端格搜索范围不当，导致从远端自由格向焊盘中心回拉被判撞后放弃（`attach=[]` 或清空 `attach`），线头停在距焊盘几十 mil 处形成空气缝。
3. **写线器硬伤（已修复 `pcb/apply_route.js`）**：
   - 原脚本吞掉异常原因、写死桌面 `PCB2` UUID、坐标带浮点尾巴（如 `-2018.3000000000002`）导致 `pcb_PrimitiveLine.create` 抛“对象参数不正确”；
   - **沙箱重大发现：该异常存在“假失败真落盘”**——抛错时部分线段已被底层画进画布（证据：异常返回后画布 `getAll` 数量与 DRC 间距数同步增长）。因此新版写线器对失败段**先按几何坐标查重（容差 1mil）**，已存在则记为 `phantomCreated` 而不重复画，未存在才延时重试（最多 2 轮），并对所有坐标做 `round(v*10)/10` 清洗、剔除 `<2mil` 超短段。
4. **离线状态漏自由焊盘与单位混用（已修复新增 `pcb/state_normalize.py`）**：
   - 独立放置的焊盘不在 `Component.getAllPins()` 里（如沙箱板自由焊盘 `e313`），漏掉后离线判 0 未连、真机 DRC 报非 GND 未连；空网络焊盘也必须保留作避障障碍（昨夜 VBUS 撞 J1_B5 教训）。
   - `pad` 尺寸数组存在 mm 与 mil 混用（如 `['ELLIPSE', 1.524, 60]`，1.524mm 即 60mil，60 本身也是 mil），`state_normalize.py` 统一换算为 mil 并合并自由焊盘（单元测试通过）。
5. **离线几何连通与 EDA 电气 DRC 判定不同步**：T 型共线中点交叉、非精确端点接触时纯几何并查集会误判连通；验收必须以 `eda.pcb_Drc.checkDetailed` 的非 GND/GND No Connection 为准。

### 2. 物理隔离沙箱验证（不碰桌面 `PCB2`）
- 建立原生 `.eprj2` 本地副本沙箱方法：从 `C:\Users\tandu\Documents\LCEDA-Pro\example-projects\示例工程_快速入门.eprj2` 复制副本到 `runs/sandbox_proj/sb_demo.eprj2`（不修改原目录文件），`lceda-pro open --path ... --no-headless --mode half_offline` 原生打开。沙箱全程未 save，实验后已关闭沙箱窗口并释放约 1.3GB 内存（空闲内存回升至 5.66GB）。
- **实测最佳自写候选**：原版 `pcb/route.py` + `normalize_routes` 规范化（232 段 + 1 过孔，离线精确分层并查集 0 未连，耗时仅 2.5s），真机铺 GND 直连铜 + 放置 **28 颗缝合孔（0 回滚、0 盘中孔）** 后：
  - **非 GND 未连 = 0、GND 未连 = 0**（沙箱内实现双零飞线，缝合孔后未引入 GND 未连）。
  - 遗留说明：该示例教学板封装内嵌了 84 颗内置泪滴铜块（非任何独立图元，`getAll` / `pcb_Primitive.getPrimitiveByPrimitiveId` 均不可寻址），重铺铜后产生 `Copper Region(Filled)/TearDrop` 间距提示；此现象为示例封装自带铜块特性，昨夜电源板 Track A/B 测试未出现此类泪滴项。另 1 条 `Schematic Netlist vs PCB Netlist` 为原板固有提示（baseline 同样为 1）。
  - 注意：`pcb_PrimitivePour.create` 第 3 参必须传 `eda.pcb_MathPolygon.createPolygon` 返回的标准多边形对象，且矩形 `['R', x, y, w, h, 0, 0]` 的 `(x,y)` 为**左上角**、板坐标 y 向上为正（负坐标区域上边 y 更大，须传 `y_top`）。

## 四、后续动作（训练结束后自动/下一轮接续）
- 检查 `reports/mix_v2_train_report.json` 与 `artifacts/lceda_4b_mix_v2` adapter 权重是否产出；
- 用 `eval/holdout_layered_48.json` 跑训练后 adapter 评测并与 mix_v1 / 未训练底座对比（严格区分 35 干净留出与 13 规则题）；
- 采集 worker 重启与后续向 1000+ 块目标扩容（当前全局含 PCB 成功去重板已超 760 块，其中 4 层 174 块、6 层 15 块，较本轮开始持续增长）。

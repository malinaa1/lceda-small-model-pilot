# P0 逐步截图检查复盘日志（2026-12-31）

## 工作铁律更新（用户明确要求）
> “你没做一步截图一次检查复盘。”
> 此后所有 EDA 画布任务执行硬流程：**一个小步骤 → 原生导出 PNG / 全屏截图 → 肉眼 Read 检查 + API 回读核对 → 确认本步无误才进入下一步；本步有问题当场停在这一步修，不带病往下跑。**

## 第 0 步：清理 A3 残留框与文字
- 操作：按原生图元类型清理原理图上的 `sch_PrimitiveRectangle` 与 `sch_PrimitiveText`。
- 回读：`delR=3, delT=6`，删后 `rectsAfter=0, txtsAfter=0`。
- 截图：`reports/screenshots/step0_clean_schematic.png`（原生导出 PNG）。
- 复盘：残留的正是 A3 画错的 3 个虚线框和 6 段文字；电路本体干净，C1/U1/C2/R1/D1/C5/C6 共 7 个 part 完好。

## 第 1 步：单框坐标标定测试（只画 U1 一个框）
- 标定前根因：A3 混用了“y 向下为正”的错误假设，写了 `topLeftY = min(ys) - pad`，导致矩形往 y 负方向画到图底部。
- 标定实测：`sch_PrimitiveRectangle` 的 `topLeftY` 是**框顶 y**，坐标系 **y 向上为正**；`sch_PrimitiveText` `alignMode=1` 的 `(x,y)` 是文字左上角。
- 操作：给 U1(600,500) 画 `x0=525, topLeftY=582, w=150, h=137` 测试框。
- 截图：`reports/screenshots/step1_test_u1_box.png`。
- 复盘：测试框严丝合缝包住 U1 含型号文字，标题在框内左上角不压线，参数在框正下方清晰可读。坐标公式验证通过。

## 第 1.5 步：全量器件清点（不凭肉眼猜电容数量）
- 发现：之前过滤 `if (d)` 以为只有 7 个器件、上面还有 2 个电容；拉全部 `getAll()`（共 19 项）后发现 `type: part` 真实器件就是 7 个（16 引脚，与网表 16/16 对应），另外 12 个是 `type: netflag` 的电源/地旗子（V3V3/VIN5V/GND）。
- 同时拉取 14 根导线的 `getState_Line` 真实顶点，发现 U1 下方有一条回环导线（`x=460→760, y=380`）。框边界必须同时避开旗子占位和这条回环导线。

## 第 2 步：四分区框初画
- 离线预检：4 框两两矩形不相交（assert 通过）。
- 截图：`reports/screenshots/step2_four_boxes_sch.png`。
- 复盘（肉眼逐项检查）：
  - 通过项：4 框均正确套住对应器件与旗子，上沿水平对齐（y=606），互不重叠，ERC=0。
  - 瑕疵 1：② 框左沿 `x0=470` 距左侧回环绿竖线 `x=460` 只有 10 单位，屏幕上几乎与绿线贴在一起。
  - 瑕疵 2：③ 框底部参数文字 `LED 限流电阻按 Vf 计算` 下方离 `y=380` 回环横绿线太近。

## 第 3 步：微调后最终确认（通过）
- 修改：② 框左沿改 `x0=476`（拉开与绿竖线间距），③ 参数文字改放框内右下角空白处（`x=918, y=438`），② 参数文字居中在框内底部（`x=552, y=438`）。
- 回读：ERC `count=0`，`read_schematic_netlist` ok=True。
- 最终截图：`reports/screenshots/final_sch_style_single_ldo.png`。
- 复盘结论：A3 原理图美学分区样板闭环通过；坐标公式与防重叠/避线规则固化至 `sch/decorate.py`。

## 附：PCB 第一轮 A2 失真根因复盘（结果作废）
1. 混用两套不同板框的坐标：器件取 `v6b` 大板坐标（原框 4100×2900，BT1 通孔 y 到 -2645），板框却画成 `floorplan` 小板框（3300×2400，底边 -2400），导致电池座通孔出框、铺铜区域观感异常。
2. 手工 `lib_Device` 放封装 + 按容差 12mil 猜焊盘挂 `setState_Net`：80 焊盘漏挂 15 个网络，且手动改 net 未必同步原生布线器内部网络关系，导致原生 `startAutoRouting` 3.2s completed 却 0 走线。
3. DRC 传 `strict=false` 漏检间距违规，A/B 都返回一样的 3 条非走线错误，失去区分度。
4. 截图用全屏屏幕抓取且未缩放视图，EDA 窗口右半边被豆包遮挡、器件挤在下边缘，无法据此判断布局质量。
5. 后续正确做法：PCB 一律用原生 `eda.pcb_ManufactureData.getPngFile({resolution:{width:2400}})` 导出无遮挡整板 PNG 逐步检查；器件与网络通过原理图官方 `import_netlist`（`importChanges`）原生导入；板框与器件布局配套自洽；DRC 用 `strict=true`。

## 第 5 步：Track B GND 铺铜直连闭环 + 盘中孔清零整改（2026-12-31 深夜，已亲眼截图复核）
- **GND 铺铜直连 API 突破**：铺铜焊盘连接方式在器件焊盘的 `heatWelding` 上，不在 `pour.create` 参数中。实测有效写法 `const ap = p.toAsync(); ap.setState_HeatWelding({connectionMethod: 'Direct-connected'}); await ap.done();`（21 个 GND 焊盘全部成功）。枚举值必须 `'Direct-connected'`，传 `'DIRECT'` 无效会反弹回 GND 未连 21。
  - 客户端坑：`getState_HeatWelding()` 回读因客户端取值映射笔误返回空对象 `{}`，验证直连只能看铺铜渲染与 `checkDetailed` 的 GND 未连数。
  - 铺铜对象：`GND_TOP`（layer 1）、`GND_BOT`（layer 2），`'solid'` 实心、`preserveSilos=false`、轮廓取 11 层板框 Polygon，`rebuildAllCopperRegions()` 重建。
- **Track B + 铺铜中期验收**：`reports/trackB_v6_final_drc.json`（213 段/24 孔/17887mil，45° 比 0.9812）——GND 未连 0（21→0），非 GND 未连 5（VBAT 3：U1_5/BT1_3/S1_1；CHRG 2：U1_7/D3_2），间距违规仅 2 条 J1 封装固有槽孔临界项（自写新增 0）。截图 `reports/screenshots/final_trackB_v6_gnd_pour.png` 已 Read。
- **盘中孔整改（用户指出“过孔怎么挖到焊盘上了”）**：
  - 全量扫描 24 个过孔，查出有且仅有 2 个 GND 过孔落在贴片焊盘铜面内：`(547.5,675)`（C1_1 中心）和 `(488,801)`（J1_A1B12 内）。其余 22 个信号过孔无压盘。
  - 另一次底层桥接试验（把起点孔放 U1_5/U1_7 焊盘中心且离线误用 10mil 间距）虽让非 GND 未连一度归零，但带来 9 条间距违规（本板真实铜间距规则为 `0.59843mm` ≈ 23.56mil，非 10mil）。已按写入前 ID 快照精确回滚 35 线 + 4 孔，DRC 恢复干净基线。
  - 正式整改：删除 C1_1 中心盘中孔，改为焊盘外狗骨过孔 `(545.4, 635.1)` + 16mil 短颈引线 `(547.5,675)->(545.4,635.1)`；删除 J1_A1B12 内 `(488,801)` 多余盘中孔（rebuild 铺铜后该焊盘直接通过顶层 GND 铺铜自然连通，无需补孔）。
- **当前画布最终干净状态（已 save）**：
  - **盘中孔 = 0**；GND 未连 = 0；非 GND 未连 = 5（VBAT 3 + CHRG 2）；间距违规仅 J1 封装固有 2 条，自写新增 0。UI DRC 面板总计 7 条与 API 完全一致。
  - 几何快照：`runs/trackB_v6_dogbone_pour_clean.json`（214 线/23 过孔/2 铺铜）；最终截图：`reports/screenshots/dogbone_fix_full.png`（已 Read 亲眼确认 C1_1 与 J1_A1B12 焊盘中心无孔，板面 DRC 共 7 条）。
- **剩余 5 个非 GND 未连的工艺约束与下一步路线**：
  - `U1_5/U1_7` 在顶层被既有自写 VBUS 走廊（铜间距 23.56mil 规则）围死，不动原线则焊盘外狗骨引线无合法路径；绝不再用盘中孔或违规挤线凑 0。
  - 候选干净路线：A（首选，不动原线语义、升级自写算法本身）在 `pcb/route.py` 中提高 VBAT/CHRG 布线优先级并强制最小 24mil 铜净距、禁压槽孔与禁盘中孔，重出全板 Track B 再接本套已验证 GND 铺铜直连；B 仅局部让位 2~3 段自写 VBUS 走廊做狗骨桥（需用户认可局部让位）。

## 第 6 步：局部补布清零剩余 5 根非 GND 飞线（最终全连通闭环）
- **起因**：用户在嘉立创窗口亲眼看到仍有蓝色飞线（对应剩余 VBAT 3 + CHRG 2 非 GND 断连），要求板子真正布通而不是只看铺铜和盘中孔指标。
- **方法**：保留自写 Track B 的既有 213 段走线与 GND 铺铜直连结果不动，调用官方常规自动布线（非极速引擎，支持按网络局部布线）：
  `startAutoRouting({RoutingNets: ['VBAT','CHRG'], ignoreNets: ['GND'], optimization: 1 (COMPLETION), existingPrimitiveMode: 'keep'})`，作业 `autoroute-2` 10.6s `completed`（100%）。
- **验收（API + 截图双闭环）**：
  - `checkDetailed`（`reports/trackB_after_local_route_drc.json`）：非 GND 未连 **0**，GND 未连 **0**，间距/其它违规 **2（仅 J1 封装固有槽孔 0.151/0.15mm vs 0.152mm，新增违规 0）**，278 段 / 26 过孔 / 24246mil，45° 比 **0.982**。
  - 盘中孔全量扫描 `inPad=[]`（**0 个盘中孔**），仅新增 3 个焊盘外过孔。
  - 截图 `reports/screenshots/after_local_route_check.png` 已 Read 亲眼确认：画布上蓝色飞线全部消失，底部 DRC 面板「总计 2 条」且无连接性错误。文档已 save。
  - 几何存档：`runs/trackB_hybrid_all_connected_clean.json`。
- **经验沉淀**：自写 A* 在密脚 Type-C 局部走廊容易把长跨度电源/充电网络留成死结；在双轨对比中应把「纯自写 Track B 布通率（非 GND 未连 5）」与「自写为主 + 原生局部消尾差后的全连通成品」如实分开记录，不混淆口径。

---

## 第 7 步：通宵无人值守优先级方案与总控流水线启动（2027-01-01 00:08）

### 7.1 方案与架构落地
- 方案文档：`docs/OVERNIGHT_PLAN_20261231.md`。按项目优先度划分 P0-A（自写 Track B 全布通攻关 + Track A 同尺铺铜公平基准）、P0-B（1000+ 工程数据基底持续扩容与全要素剖解）、P1（GPU 训练冻结、内存看门狗、画布安全恢复、网页实时进度看板）。
- 后台独立总控：`scratch/overnight_master.py`（PID 8532，DETACHED_PROCESS 运行，目标运行至 2027-01-01 08:30，或检测 `scratch/STOP_OVERNIGHT.flag` 优雅停止）。
  - 主线程独占桌面画布 `PROTECT_SID`，每次实验通过 `scratch/night_trial_runner.py` 独立子进程运行（带墙钟超时），`finally` 块强制调用 `night_board_ops.restore_best_board` 恢复 `runs/trackB_hybrid_all_connected_clean.json` 最优全连通板 + GND 实心直连铺铜 + checkDetailed 复核 + 截图 + save。
  - 采集子进程 `scratch/night_dataset_worker.py`（PID 32496）走 `lceda-pro.exe` CLI + 独立 headless 会话（绝不 close `PROTECT_SID`），与桌面 HTTP invoke 通道物理隔离。
- 进度网页：`reports/overnight_dashboard.html`（15 秒自动刷新），桌面快捷方式 `LCEDA-PILOT通宵进度看板.url`。
- 数据抓取来源突破：发现公开 API `POST /api/search/data`（`type='project'`，返回含 `origin='pro'/'std'` 字段，可精确筛选专业版）与 `GET /api/collections/random/projects`，替代了 explore 页假分页参数，6 页搜索即拉到 185 个全新专业版 uuid。

### 7.2 首轮实测与截图复盘（亲眼核对截图）
1. **Track A 官方原生 + GND 铺铜直连同尺基准**（`night_trackA_pour_baseline_r1`）：
   - 实测：195 段 / 18 过孔 / 总长 27066mil / 45° 比 **1.0**，非 GND 未连 **0**、GND 未连 **0**、间距违规 **2**（仅 J1 固有槽孔项）、盘中孔 **0**；原生自动布线耗时 42.6s。截图 `night_trackA_pour_baseline_r1.png`。
   - 如实记录：官方原生在这块小板上 45° 纯度、过孔数与线长表现很好，作为对标基准。
2. **自写 v3（局部拆线重布 rip-up & retry，`pcb/route_v3_ripup.py`）首版真机验证**（`self_v3_first_offline1`）：
   - 离线曾达 `failed=1`（CHRG 1），但真机实测 `noConnNonGnd=6`（VBUS 2 / CHRG 2 / TAP 2）、`spacingCount=6`、`inPadCount=0`（0 盘中孔）。
   - 截图与 DRC 明细复盘出三条根因（未掩盖、未吹全通）：
     - 原版 `_attach_pad_endpoint` 直接替换端点不查异网焊盘，线端回拉斜穿 `J1_B5`（实测间距 8.2mil，要求 23.56mil）；
     - 原版 `build_obstacles` 判槽孔长轴未考虑 `rot=-90°`（把横向槽画成竖向禁区），导致 `Track(VBAT)` 压 `Slot Region`（minDistance=0）；
     - 离线用 MST 边失败计数，未按真实导线-焊盘连通分量算未连。
   - 三项修复已热更新进 v3（`build_obstacles_v3` 按 `(-sinθ,cosθ)` 精确打槽孔禁区、`safe_segments_from_path` 真实铜面几何校验回拉、`predict_unconn_non_gnd` 离线并查集连通预测），后续轮次子进程自动加载迭代验证。
3. **自动恢复画布闭环验证**：实验完成后恢复最优板，截图 `night_trackA_pour_baseline_r1_restored_1.png` / `night_self_v3_first_offline1_restored_1.png` 均确认无飞线、无盘中孔、非 GND 0 断连、GND 0 断连，画布安全承诺有效。

### 7.3 采集扩容初始进展
- 新文件 `data/oshwhub/fingerprints_overnight.jsonl` 独立落盘（覆盖 PCB 图元、焊盘、层叠、原理图网表），前 31 块成功率 100%，以 2 层板为主兼顾多层板；每满 100 块自动写统计快照 `reports/dissect_100_snapshots.md`，权限失败单独入 `overnight_failed_queue.json` 待补。

## 第 8 步：缝合孔（stitching vias）接入与闭环自净复盘（2027-01-01 00:31）

1. 现象与 DRC 明细定位（截图 + checkDetailed 双重证据）：
   - 首版缝合孔仅按 Pad 中心/简单矩形过滤，出现 18 个孔全部创建但恢复最优板 GND 未连变为 8、间距违规变 10。
   - DRC JSON 实锤：8 条 `Via(GND) vs Slot Region dist_mm=0`，坐标均在 x≈630/2837, y=315/1035 的封装内部挖槽区域；根因是电池盒/定位封装内的挖槽属于封装自带 Slot Region（不挂在单个 Pad 的 getState_Hole() 上），且多层焊盘 getState_Pad() 返回 w/h 单位混用（mm 与 mil 混、w=0.001 占位），导致几何预筛漏判槽孔禁区。
2. 根因修复（写入 scratch/night_board_ops.py 的 place_stitching_vias）：
   - 多层焊盘用 getState_Layer()===12 判定，焊盘中心 85mil 圆域全部禁放缝合孔（远超 1.18mm=46.5mil 槽孔净距规则）；SMD 铜面外 12mil 内禁放（0 盘中孔）；避开非 GND 走线 ≥26mil 净距。
   - 增加官方 DRC 闭环自净：打孔并 rebuild 后运行 checkDetailed，按官方报出的违规精确坐标 pos（单位 mil）反向定位，距新增违规点 ≤26mil 的缝合孔立即删除（排除 J1 固有的 (453, 560.9)/(453, 789.1) 两处固有项）；若复查 GND 未连或间距违规仍高于放孔前基线，整批回滚全部新增缝合孔，保证绝不把干净板子弄脏。
   - 首版还验证了“不检查铺铜连通就直接保留孔”的后果：部分缝合孔落在被走线切碎的铜皮孤岛边缘，导致过孔自身报 GND 未连。闭环版已彻底杜绝此问题。
3. 实测验收（live_stitching_verified，一次恢复成功）：
   - 过孔总数 40（原有 22 + 新打缝合孔 18 全部合规保留），非 GND 未连 0、GND 未连 0、盘中孔 0、45° 比 0.9809。
   - DRC 仅剩 J1 封装固有 2 条（面板原文：“同封装内间距错误：贴片焊盘到挖槽区域，距离 0.151/0.15mm 应 >=0.152mm”），0 外部新增违规，0 飞线。
   - 已保存文档，后续夜间所有 trial 子进程（实验铺铜与最优基线恢复铺铜）均自动执行带闭环自净的缝合孔流程。
   - 截图工具改进：改用 EDA 进程 PID 精确锁定 lceda-pro 窗口并配合 PrintWindow 抓句柄（避免误抓 Edge 浏览器标题含“嘉立创EDA”的页面或被豆包窗口遮挡），截图文件 reports/screenshots/stitching_verified_full_clean.png。

- 第 9 步（01:32 完成）：Qwen3-VL-4B 首轮多任务 QLoRA（严格 r=8 / max_len 1280 / 4bit NF4 / 冻结 ViT）完成 160 steps（778 micro 样本，15.9 分钟纯训练）。未训验证集 16 题同题 greedy 对照：JSON 可解析 2/12→8/12，期望字段结构命中率 0/16→8/16。修复 sft_v5 纯文本脱节（滤 1850 图片样本+支持多轮 tool mask）与 WDDM 换页卡死（token 预算 1800 + 超 8.5GB 自动清缓存）。训后守护自动重启 EDA、恢复带 18 缝合孔最优板（0/0/固有2/0盘中孔）并重启唯一通宵总控继续跑至 08:30。详见 docs/QLORA_4B_MIX_V1_REPORT.md。


## 第 10 步（2027-01-01 09:10-09:24）：网页抓取风控检测 + 换回复用桌面登录会话补剖解
- 状态检测：09:08 实测网页搜索接口 `POST /api/search/data` 连续 3 页仍全部 HTTP 418（反爬风控未解除），按用户“不行就换回来”指令立即停用该接口，不再触发风控。
- 找到夜间 525 块失败根因：517 块报错为“尚未登录”。实测 CLI `open --headless true/false` 新开的会话 `getUserInfo()` 均为 `{"user":{}}`（不继承桌面登录态），而桌面主窗口会话已登录 `tangfljw`。
- 换回来的方案：复用桌面已登录会话跑 `openProject` + `pcb_stats_v4b.js` 只读剖解，跑完自动关闭外来标签页并切回 PCB2，外来工程绝不 save。
- 排障与优化：① 补上单块最多 3 次重试救回加载慢导致的瞬时失败（如 `USB充电器5V2A` 重试后 165 线成功）；② 修复 `pcb_stats_v4b.js` 中 `getNetlist()` 返回空字符串导致 `JSON.parse("")` 抛 SyntaxError 的 bug（改为 `JSON.parse((raw||"").trim() || "{}")`）；③ 加全局去重成功数达 **1020** 自动达标停机制。
- 当前进度：全局去重成功工程数从 723 升至 729（目标 1000+），后台 worker（relogin_dissect_worker.py）持续运行，实时状态见 `reports/relogin_worker_status.json`，每满 100 块自动落盘统计快照至 `reports/dissect_100_snapshots.md`。

## 第 11 步（2027-01-01 09:10-09:42）：采集空闲时段三线并行推进
- **线1 采集提速与多层板纠偏**：离线解析本地 13 个 `.epro2` 工程真实层叠（庐山派K230=6层、泰山派3M=10层、X86主板/黄山派=4层），落盘 `fingerprints_local_epro2.jsonl`；把 `night_pro_queue` 从未剖解的 378 块并入补跑队列，56 块高多层候选置顶。
- **根治批跑卡死（关键复盘）**：09:31 发现 worker 卡死在 4 层板 `T113` 超过 6 分钟、CPU 仅 0.98s。PrintWindow 截图 + 读源码确认根因：① `pcb_stats_v4b.js` 读完 PCB 几何后循环打开最多 12 页原理图并导出网表，在只读多页 GPL 工程上 Promise 挂起；② `executor.invoke` 底层 `subprocess.run(timeout=...)` 超时杀外层 CLI 后因子进程继承 stdout 管道句柄，`communicate()` 永久阻塞。
- **修复**：重写 `pcb_stats_v4b.js` 为纯 PCB 只读（不逐页开原理图、所有 await 包 `Promise.race` 硬超时，保留原版 tracks/vias/pads/pours/45°/线宽/copper_layers 全口径，并取消 `stackup` 260 字符截断）；worker 新增 `safe_invoke`（stdout/stderr 重定向文件 + Popen.poll 超时 `taskkill /F /T` 杀整棵 CLI 树）。
- **实测效果**：重启后 4/4 成功，4 层板 `Duet3` 12.3s 剖出 2435 线/1580 孔，8 层板 `Avaota A1`（10477 线）超时自动重试后成功，不再卡死。
- **线2 下一轮 4B 训练包 v2 与 48 题分层评测集**：新增 `actions/template_prompt_compact.py`（紧凑模板 system 884 tokens，训推共用，把 v1 全跳过的模板 67 条救回）；v2 数据 `data/pcb_mix_4b_v2` 共 1566 train + 23 val，CPU `encode_sample` 1589 条候选 **0 跳过**（含模板 66、夜间真机策略 66、新增铺铜缝合孔自净/狗骨过孔/槽孔避让/真实多层板层叠闭环 33 条）；48 题分层评测集 `eval/holdout_layered_48.json`（L2/L4/L6+ 严格 16/16/16，35 道干净未训板题 + 13 道多层板层叠/规则题），47 个 holdout uuid 锁入训练黑名单。

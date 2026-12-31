# 通宵无人值守连续执行方案（2026-12-31 夜 → 2027-01-01 08:30）

## 0. 总目标与当前基线
- 当前 PCB2 画布已处于用户认可并保存的全连通干净状态：非 GND 未连 0、GND 未连 0、盘中孔 0、间距违规仅 J1 封装固有 2 条，45° 比 0.982（存档 `runs/trackB_hybrid_all_connected_clean.json`，278 线 / 26 过孔）。
- 当前成果是自写布线为主 + 官方常规引擎局部补 VBAT/CHRG 尾差；**纯自写 `pcb/route.py` 单跑仍有 5 条非 GND 未连**（VBAT 3 + CHRG 2）。这是夜间算法攻关的主靶子。
- 数据基底：已入库成功指纹 `fingerprints_v4.jsonl` 505 块 + `fingerprints_std_v4.jsonl` 132 块（未完全去重），距 **1000+ 工程全量剖解**目标尚缺约 350~450 块新工程；`pending_v4_types.json` 中直开专业版只剩 7 个尾项。

## 1. 优先级排序（按项目优先度）
### P0-A（主线程，独占桌面画布串行执行）：纯自写 Track B 全布通攻关 + Track A 同尺铺铜基准
1. **Track A 官方原生 + GND 铺铜直连同尺基准**（仅首轮跑一次）：当前布局与板框下清场跑官方常规自动布线，再做与 Track B 完全同规格的 GND 实心铺铜（板框同大、正反面、`Direct-connected`），测 DRC、过孔数、线长、45° 比、盘中孔数并截图，存入 `reports/night_pcb_trials.jsonl`，补齐公平双轨对比表。
2. **纯自写布线器 v3（`pcb/route_v3_ripup.py`）**：新增**局部拆线重布（rip-up & retry）**能力，不改原 `route.py`：
   - 思路：某网络 MST 边 A* 失败时，在仅含静态焊盘障碍的干净网格上求该边的理想路径，定位理想路径穿过的已布异网网络（阻挡者 Top-K），把**目标网络与阻挡网络子集**从干净静态网格重布（未被拆网络按原路径重放占格，几何完全不变），若失败边净减少则提交，否则回滚换下一组阻挡者。
   - 硬约束：铜净距 `CLEAR≥24mil`（本板真实规则 23.56mil）、槽孔禁区已计入 `build_obstacles`、焊盘逃逸区默认禁斜切、电源优先序可调。
3. **离线搜参 → 真机精选验证闭环**：
   - CPU 离线多组参数搜索（电源顺序、K、VIA_COST、TURN_COST 等），只把离线 `failed=0`（或未连数显著减少）的 Top 候选送进真机 EDA 验证，避免频繁无效折腾画布。
   - 真机验证每次独立子进程、墙钟超时 360s；**无论成功/失败/异常，`finally` 块强制把画布恢复到 `trackB_hybrid_all_connected_clean.json` 最优全连通成品板**（重写 278 线/26 孔 + GND 直连铺铜 + checkDetailed 复核 + 截图 + save），确保白天打开画布看到的永远是干净成品。
4. **训练数据滚动沉淀**：把夜间每轮真实布线结果（参数配置 → 非 GND 未连 / DRC / 45° 比 / 过孔数，含纯自写全通样本与失败对照样本）整理成 `data/overnight_sft/` 训练候选 JSONL。

### P0-B（并行子进程，走 `lceda-pro.exe` CLI + 独立 headless 会话，与桌面 HTTP invoke 通道物理隔离）：1000+ 工程持续扩容与全量剖解
1. **候选抓取**：从 `https://oshwhub.com/explore?page=N` 持续翻页提取工程链接 slug，多线程拉详情页精确提取 `"data":{"uuid":...,"name":...,"path":...}`，并用 `detail_(std|pro)__` 标签区分专业版/标准版；游标 `data/oshwhub/explore_page_cursor.txt` 持久化防重复翻页。
2. **专业版新工程 headless 直开剖解**：复用 `batch_v4_pro` 的 `open_project.js` + `pcb_stats_v4b.js`（含 PCB 图元、焊盘、层叠、原理图网表），独立 headless 会话与 `PROTECT_SID` 严格隔离，**任何 close 操作都显式跳过 `PROTECT_SID`**。
   - 输出独立文件 `data/oshwhub/fingerprints_overnight.jsonl`（不污染白天成果），按 uuid 断点续跑。
   - **每完成 100 块自动统计**：45° 均值/中位、过孔密度、层数分布、器件/网络数分布、线长分位等写入 `reports/dissect_100_snapshots.md`，并刷新网页看板。
   - 权限失败（open 失败/未登录/无权限）记入 `data/oshwhub/overnight_failed_queue.json` 分类排队，不阻塞其它工程；会话异常（SESSION_DEAD / 尚未登录）自动重开 headless 会话重试一次。
   - 新工程 UUID 若后续枯竭，自动转入对已入库 600+ 块指纹的深度规律挖掘与统计报告（`reports/engineer_patterns_overnight.md`），不空转。

### P1（约束护栏与监控）
- **GPU 训练冻结**：当前可用物理内存约 4GB（硬约束要求训练可用内存 ≥8GB），通宵期间**绝不启动 GPU/QLoRA 训练**。
- **内存看门狗**：headless 每次只开 1 个会话，每 6 块或 360s 重启一次防内存泄漏；采集循环每块前检查可用物理内存，<2.2GB 时暂停 45s 等内存回落。
- **进程安全**：绝不关闭豆包；绝不杀 `std_helper.py`；绝不关闭 `PROTECT_SID`（`e5d77ea3-5b96-47a3-99b1-09d025a2ea26`）可见 EDA 会话；所有子进程墙钟超时隔离。
- **实时网页进度看板**：`reports/overnight_dashboard.html`（15 秒自动刷新），汇总当前运行阶段、已运行时长、PCB 自写攻关版本指标与真机 DRC 对比表、数据集累计成功数（目标 1000+）/本夜新增/每 100 块快照状态、训练包样本计数和实时日志尾部。
- **优雅停止**：总控运行至次日 08:30 自动收尾；运行期间如需提前停止，创建空文件 `scratch/STOP_OVERNIGHT.flag` 即可触发停止信号，总控在 1 分钟内让子任务收尾、恢复最优画布后退出。

## 2. 验收口径（防自欺）
- 纯自写达标：自写 `route_v3_ripup` 独立生成全部非 GND 走线（`failed=0`）+ 相同 GND 铺铜直连 → 真机 `checkDetailed` 非 GND 未连=0、GND 未连=0、新增间距违规=0（仅 J1 固有 2 条）、SMD 盘中孔=0，附画布截图路径；网页与报告明确标注是否含外部引擎补线。
- 数据扩容达标：按所有 `fingerprints*.jsonl` 中 `ok=True` 的 uuid 全局去重统计累计成功工程数，如实报告向 1000+ 推进的增量，失败与权限受限项单独记账。

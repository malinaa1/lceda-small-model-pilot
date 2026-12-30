# PCB 设计知识与约束库（用于小模型训练 + 每次实操）

> 本文件是"硬约束 + 方法 + EDA 事实 + 排错结论"的唯一索引。
> 每次改板前先读本文件；每次新增发现，直接追加到对应小节，并在 `p2_progress.md` 记时间线。
> 这些条目要**进入训练数据**：约束进 system prompt、方法进轨迹的动作选择、EDA 事实进工具 schema 说明、排错的"错误→根因→修法"进负样本/修正轨迹。

---

## 1. 用户硬约束（违反即返工，优先级最高）

| # | 约束 | 来源/原因 |
|---|---|---|
| C1 | 板框按板上最大通孔器件（18650 电池座）收紧：**4 个通孔焊盘落在板框四角**，其余器件全部集中到中间 | 通孔是打穿的，器件/走线压上去=穿过板子，是明确设计错误 |
| C2 | **禁止**任何器件焊盘、走线、过孔落在电池座通孔焊盘上或穿过其挖孔/挖槽（Slot Region） | 同上；DRC 里表现为 `Safe Spacing ... vs Slot Region` 距离 0 |
| C3 | 板框不得比电池座大出一截，也不得小到让器件/走线穿通孔 | 用户两次强调 |
| C4 | 器件按**功能分区成组**（电源/电量计/采样/LED/电池），先成组、再整体按板框摆放，摆放时为布线让位 | 工程师范式，用户原话 |
| C5 | 布线要像工程师：45° 折线、多轮优化、**不许贪吃蛇/一上一下抖动** | 用户核心不满点 |
| C6 | GND 铺铜：与板框同尺寸（受 DRC 板边间距限制时取可接受最小内缩）、**正反两面整体铺**、GND 焊盘**直接包裹**（不要辐条/桥式），**只连 GND 焊盘**，其它网络焊盘保留隔离缝 | 用户原话，多次强调 |
| C7 | 每做一步必须**截图 + 自己看**，不能用"工具返回 ok"当成功 | 用户反复要求 |
| C8 | 只用云端测试工程，**禁止改用户真实工程** | 安全边界 |
| C9 | Type-C 口朝板框外侧、焊盘不朝板边；电池座不占正面（可考虑背面） | 用户明确否决过的方向 |
| C10 | 训练/跑任务时不能吃满内存、不能关豆包；GPU 8G / 内存 16G 约束 | 工程硬约束 |

## 2. 工程师布局方法论（可执行顺序）

1. **量真值**：从封装源数据拿本体丝印框与焊盘包围盒
   `eda.lib_Footprint.getDocumentSource(footprintUuid, libraryUuid)` → 解析 layer 3 丝印外框、焊盘坐标。
   BK-18650-PC4：本体 3059×1583mil（77.7×40.2mm），4 个 TH 焊盘只在 ±1435/±380（包围盒 2870×760）。
2. **定板框**：按 C1 取焊盘四角 + 四周余量（45~50mil），一次定死，后面只动器件不动板框。
3. **成组**：按网络关系把器件分成功能区（zones），组内先靠拢、组间按信号流排序。
4. **整体落位**：把每组当刚体摆进板框，优先贴边对齐、统一栅格（50mil）。
5. **为布线让位**：先跑一次布线，把"失败边/长绕行边"的器件旋转 180°/换层/微移，直到布线失败=0。
6. **核验**：出框=0、落在通孔 130mil 内=0、同层重叠=0、槽区冲突=0。
7. **多轮拾取**：布线参数（`LCEDA_TURN_COST` / `EDGE_MARGIN` / 优先级）扫参，按评分取最优（见 §4）。

## 3. EDA API 事实（实测，写错就白干）

- 板框：`pcb_PrimitivePolyline.create(..., 11, ['R',x0,y0,x1,y1,0,0], 5, false)`，**两对角点语义**；写错会做出怪异薄板框并使 `getAll()` 全崩（用 `scratch\_open2.py` 重开工程可救）。
- `pcb_MathPolygon.createPolygon` 只吃 `['R',x,y,w,h,rot,r]`（左上角 + 宽高）或 `['CIRCLE',x,y,r]`；**铺铜的 `'R'` 语义与板框不同**，务必回读核对。
- `pcb_PrimitivePour` 只有 PrimitiveType/PrimitiveId/Net/Layer/ComplexPolygon/PourFillMethod/PreserveSilos/PourName/PourPriority/LineWidth/PrimitiveLock + `getCopperRegion`；**没有 getState()**。
- `pcb_PrimitivePoured.getAll()` 是判断"是否真灌出铜"的唯一可靠依据（`pouredCount`）；半透明灰区≠已灌铜。
- **`convertToFill()` 禁止使用**：会生成整板 PrimitiveFill 盖住所有焊盘（用户明确骂过）。
- `setState_ComplexPolygon` 对 GUI 建的铺铜**写入无效**（回读不变）。
- 铺铜多边形离板边必须 ≥ DRC 板边间距（46mil）；内缩 25mil → 0 填充，内缩 50mil 时曾成功 `pouredCount=2`。
- 设计规则 `copperRegion`：「导线」行只有 直连/无连接，没有发散；焊盘行才是 发散/直连/无连接/N/A。
- 桌面 GUI：`omni_device_use` 坐标是 0~1000 归一化；`app.click` 必须传数组 `[x,y]`；菜单被点歪会穿透到画布。
- 脚本桥：`scratch\runjs.py <SID> <js>`，JS 必须顶层 `return`，`await` 所有 getState_*，返回 >6k 字符会被截断。
- EDA 重启后会话 SID 变化，需 `executor.list_sessions()` 重新取；随后 `open_project` + `open_pcb`。

## 4. 布线器（自研，可解释、可打分）

- 入口：`pcb\run_route.py`（读 state + place → 出 route json）、`pcb\apply_route.py`（写回）、`scratch\sweep_route.py`（扫参打分）。
- 避障：A* 网格 + 45° 折角成本 `TURN_COST`、边缘间距 `EDGE_MARGIN`、跨层打孔、封装/挖槽当障碍；器件占位 >200000mil² 时必须对 battery holder 层豁免，否则整板封死。
- 评分：`失败×5000 + 过孔×12 + 碎段(<40mil)×6 + 拐角×1.5 + 长度/400`，取最小分。
- 已知最优：`turn6 + VREF/TAP 提前` → 0 失败 / 536.9 分（`runs\pcb_route_best.json`）。
- 后续可探索（已收集方向，待实验）：RRT*/PRM 做粗通道、拆线重布（rip-up & reroute）、按网络类分层、借鉴立创开源广场的布线风格统计（线宽/间距/过孔分布）。

## 5. 排错档案（错误现象 → 根因 → 修法）

| 现象 | 根因 | 修法 |
|---|---|---|
| 画布红铜盖住全板所有焊盘 | `convertToFill()` 留下整板 PrimitiveFill | 删 Fill（`scratch\del_fills.js`），改用 Pour |
| 铺铜"灰区"但没铜 | 只是未填充显示 | 回读 `pouredCount`，用铺铜管理器重建 |
| 重建后 `pouredCount=0` | ①多边形离板边 <46mil ②文档铜皮缓存被反复 create/delete + 无效 setState 写坏 | ①内缩 50mil ②**换新的 PCB 文档重建**（2026-12-30 实锤：杀掉重开 EDA 也救不回来） |
| DRC 344 条"板边间距" | 板框收紧后走线离边只剩 25mil | `EDGE_MARGIN=55` + 铺铜内缩 50mil |
| 器件/走线压在电池座挖孔上 | 只居中没让槽区 | 把槽区当禁区；器件重新成组落位 |
| GND 全断（20 条 No Connection） | GND 没布线，全靠铺铜 | 铺铜必须真的灌出来，否则改 GND 走线兜底 |

## 6. 训练怎么用这些记录

- **system prompt**：§1 十条约约束 + §2 七步流程，作为"工程师范式"固定前缀。
- **动作空间**：§3 的 API 事实写进工具 schema 说明（每个工具一句"什么时候用/参数语义/如何回读验证"）。
- **正样本轨迹**：§2 的顺序（量真值→定框→成组→落位→让位→核验→拾取）+ 每步截图回读 → 一条完整 trajectory。
- **负样本/修正轨迹**：§5 每行做一条"错误状态 → 模型提议 → 确定性检查报错 → 修正动作"，奖励只给"回读验证通过"。
- **评分器**：用 §4 的评分公式 + DRC 条数 + 出框/槽区冲突计数，作为 RL 的可验证奖励（代码裁决，模型只提议）。
- **数据落盘**：`data\`（数据集）、`eval\`（评测集）、`runs\`（每版 state/route/drc 快照）、`docs\`（本文件与方法论文档）。

## 7. 模型与训练现状（记录，随进展更新）

- 底座：Qwen3-VL-4B（早期 3B 已弃）；画面理解靠冻结 ViT，只训动作头/语言侧。
- 训练：QLoRA（r=8、max_len 1280、冻结 ViT），显存 8G / 内存 16G 上限，训练时保留豆包进程。
- 已产出：`docs\baseline_report.md`（底座未训练基线）、`docs\adapter_v2_report.md`（v2 adapter 36 题对照）、`docs\toolcall_dataset.md`（SFT 轨迹数据集说明）、`docs\layout_four_ways.md`（移动/旋转180°/层翻转/封装变更四种布局手段）。
- 评测口径：先评测不训练（holdout 永不见训练），`eval\` 内留出集；合成分数只能做参考，不能当训练回滚依据。

### 补充（2026-12-30，来自 10.13 的实测）
- 铺铜填充失效是**环境级**：新建空 PCB、默认规则、默认叠层，`重建所有` 后 `pouredCount` 仍为 0。→ 任何"换文档/换几何/换规则"的尝试都是无效动作，训练轨迹里不要把它们当修复手段。
- 新建 PCB 后 `Alt+I` 导入变更会弹"原理图和 PCB 需在同一板子下"，**必须选已有 `Schematic1.Board1`**；选"新建原理图并置于同一板子下"会让新板脱离原原理图。
- GND 兜底方案：去掉 `LCEDA_SKIP_NETS=GND` 让布线器布 GND，可让 DRC 连通性归零（代价是没铺铜）。

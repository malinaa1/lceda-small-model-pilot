# PCB 侧并发写入取证（2026-12-30 09:05–09:15）

## 结论先说

**这块板（LCEDA-AI-TEST-PCB / Board1）在同一时间被两个自动化流程写。**
所以"DRC 总数 74 / 148 / 190"这种跳变不是我们的代码不稳定，而是两次读数之间板子已经被别人改过。
在这一条被解决之前，任何"这版 DRC 到 X 条"的说法都不能作为回归依据。

## 证据（都是可复现的事实，不是推测）

1. **停手观测**（`scratch/idle_watch.py`，我们什么都不做，每 20s 取一次快照）：

   ```
   [0] lines=0    vias=0   drc=74   outline=3300×2400  same
   [1] lines=0    vias=0   drc=74   outline=3300×2400  same
   [2] lines=540  vias=27  drc=182  outline=3300×2400  CHANGED
   [3] lines=540  vias=51  drc=182  outline=3300×2400  CHANGED
   [4] lines=540  vias=51  drc=148  outline=3300×2400  CHANGED
   ```

   我们没发任何写命令，铜从 0 → 540 线、51 孔，DRC 总数从 74 → 182 → 148。

2. **记号线测试**（`scratch/marker.js`，板外 (5000,-5000) 画一条孤立短线，连做 4 次、间隔 15s）：

   ```
   [0] markers=1  total=142
   [1] markers=1  total=541     ← 同一时刻凭空多出 399 条线
   [2] markers=1  total=541
   [3] markers=1  total=541
   ```

   记号线只有 1 条 → **我们自己的写命令没有被重放/重复执行**；
   但 total 从 142 跳到 541 → 是**别人**在这个窗口里落了一整版布线（540 段）。

3. **产物时间线**：`runs/` 里出现 `pcb_route_v30..v39.json`、`pcb_drc_v32..v39.json`、
   `pcb_stubs_v37.json`，命名与命令集合都不是本会话的（本会话只到 v12）；
   最新 `pcb_state_v39.json` 写于 09:12:48。

4. **git**：HEAD = `16c1d3b`「PCB: 布局重做 v2(3300×2400 三带六分区)+TIER布线序+双层GND铺铜+DRC结构化判据」
   于 09:13:58 提交，**把我这一轮改的文件一起带走**（audit.py / apply_and_drc.py /
   route.py 的 CLEAR=24、PAD_CLEAR=29 都在里面）。git status 干净 = 工作区被整树提交。

5. **EDA 会话本身也在自己重启**：`session list` 先后给出
   `a0258c72…` → `f02d75d4…`（`stop` 后新建）→ `1948124a…`（我们没再 stop，它又换了）；
   `getDocumentReadyState()` 在某一刻返回 `notLoaded`，但 `getAll()` 仍返回 23 个器件。

## 这轮里我验证过、可以直接用的东西

- **`pcb_Document.save()` 必须显式调用**：不 save，文档重载就回云端旧版
  （实测清铜报 349 线、紧接着回读 375 线、再下一次 0 线）。
  现在流程固定：改 → `pcb/save.js` → 回读 → 再量。
- **板框只能重建、且必须用 JS 字面量**：源串语义 `["R", 旋转, y0, 宽, 高, 0, 0]`，x 起点恒为 0；
  走 `--args` 传数字会被 /25.4 毁掉（老坑再现）。
- **DRC 的 `Common/No Connection` 是按对象逐条报的**：`obj1` 是 **primitiveId**
  （焊盘 = 器件Id+十六进制序号，如 `1a97b4d3c52982a9e14`）。
  用 `position` 对坐标是错的：实测 DRC 的 position 与 state 里的 `p.x/p.y`
  能差几十 mil（例：DRC 报 (665,-2120.1)，state 里 BT1 焊盘在 (530,-2165.1)）。
  已落 `pcb/nc_map.py`（按 id 对）与 `pcb/nc_check.py`（两种 dump 格式都吃）。
- **v39 的自研布线几何是闭合的**（独立复核，`pcb/audit.py`）：
  540 段、**悬空端点 0**。也就是说 EDA 报的 51 条 `No Connection`（全是 Track 型）
  不是"我们端点没压上焊盘"这一类问题，得换方向查（下一节）。

## 还没解释清的一件事（下一步就从这里入手）

v39 的 51 条 `No Connection` 全部是 `obj1Type = Track`，`layerIds` 为 [1] 或 [2]，
坐标落在 (2295,-745)、(2430,-610)、(2575,-475) 一带；同一版还有 88 条
`copperThickness1oz / Safe Spacing / Track`。
两种可能，必须先用数据分清：

- (a) 这些 Track 属于**铺铜区域**（`pcb_PrimitiveFill`）撞出来的边界对象，不是我们画的线；
- (b) 铺铜把同网焊盘"短接"到别的对象上，EDA 反向把附近 Track 判成未连接。

查法：`pcb_PrimitiveLine.getAll()` 里是否存在这些 obj1 id；
再 `pcb_PrimitiveFill.getAll()` 看铺铜多边形边界，量它和这些 Track 的关系。
**在分清之前，不要动铺铜参数。**

## 纪律（写给下一次的自己）

1. 每次量 DRC 之前先跑 `scratch/whoami.js` + `scratch/snapshot.js`，
   前后两次快照不一致就**丢弃这次读数**，不要拿它做结论。
2. 不要在没有确认"只有我一个写者"的情况下清铜 —— 清掉的是别人的成果。

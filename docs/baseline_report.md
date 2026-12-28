# 未训练底座基线评测报告（Qwen2.5-VL-3B-Instruct）

日期：2026-12-28　会话：`7d4707fc-1a49-4122-b741-f1cfd0afecd8`（可见 GUI 会话，真实 EDA）
任务集：`eval/baseline_tasks.json`，36 题，10 类，全部在真实嘉立创EDA专业版里回放+回读验收
产物：`runs/baseline_base.json`（首跑，解析器过严）、`runs/baseline_base_rescored.json`（宽松解析复算，**以此为准**）

## 0. 先更正我自己的评测 bug（重要，不许含糊）

首跑脚本 `parse_actions` 只认 JSON **数组**（`re.search(r"\[.*\]")`），而底座 22/36 次输出的是
**单个对象** `{"action":...,"arguments":{...}}`——语义完全正确，却被判成"没输出工具调用"。
所以首跑的 `parse_rate=0.361` 是**假阴性**。

已修：`parse_actions` 现在依次尝试 代码围栏 → 整段 → 首个数组 → 首个对象（自动包成数组）。
修复后用 `eval/rescore.py` 对**同一批原始输出**重算（不重新推理，但动作仍在真实 EDA 回放验收）：

| 指标 | 首跑（解析器过严） | 复算（修正后，真实值） |
| --- | --- | --- |
| 会不会发工具调用 parse | 0.361 | **0.972（35/36）** |
| 参数 schema 合规 | 0.111 | **0.611（22/36）** |
| 动作命中预期 | 0.111 | **0.639（23/36）** |
| 真实回读通过 | 0.056 | **0.556（20/36）** |

## 1. 一句话结论

底座**能发工具调用**（97%），**参数常错**（61%），**多步与几何类任务几乎全崩**（闭环 56%）。
你说"会聊天但不会稳定调工具"要修正一半：聊天问题已被 prompt 压住；真正的短板是
**① 工具名/schema 幻觉 ② 多步轨迹 ③ 布线几何**。

## 2. 分类结果

| 类别 | n | parse | schema | 命中 | 回读 |
| --- | --- | --- | --- | --- | --- |
| query（查询回读） | 5 | 1.00 | 1.00 | 1.00 | **1.00** |
| pcb_board（板框） | 2 | 1.00 | 1.00 | 1.00 | **1.00** |
| sch_place（原理图放件） | 3 | 1.00 | 1.00 | 1.00 | **1.00** |
| check（DRC） | 3 | 1.00 | 1.00 | 0.67 | **1.00** |
| export（导出） | 3 | 1.00 | 0.67 | 1.00 | 0.67 |
| pcb_layout（布局） | 7 | 1.00 | 0.71 | 0.57 | 0.57 |
| pcb_route（布线） | 4 | 1.00 | **0.00** | 0.50 | **0.00** |
| sch_wire（原理图连线） | 5 | 1.00 | **0.20** | 0.20 | 0.20 |
| sch_composite（多步建图） | 2 | 0.50 | 0.00 | 0.00 | 0.00 |
| e2e（端到端） | 2 | 1.00 | 0.50 | 0.50 | 0.00 |

单步原子任务（查询/板框/放件/DRC）已经能用；**布线 0%、多步 0%** 是硬缺口。

## 3. 四类失败，带原始证据

### ① 幻觉工具名（最致命，schema 级）
- b26「加一个过孔」→ 输出 `place_via`，真实工具名是 **`add_via`**。
- b20/b30/b32 → 输出 `open_pcb` / `open_schematic`。

### ② 多步任务里乱切文档、乱关会话
b12/b13/b15/b16/b20/b23 都把 `open_schematic`、`close_session` 塞进动作序列：
```
b13 → ["open_schematic", "get_schematic_components", "add_wire", "close_session"]
b23 → ["open_schematic","place_symbol","close_session","open_schematic","place_symbol","close_session"]
```
`close_session` 在评测里是**禁止动作**（会关掉用户的 EDA）。底座把"先看看/用完收尾"
的对话习惯带进了工具序列。这是必须用负样本压死的。

### ③ 布线几何：会写 net/width/layer，但不会给点列
```
b24 → {"action":"route_path","arguments":{"net_name":"LED_NET","width":10,"layer":1}}
b25 → {"action":"route_path","arguments":{"net":"LED_NET","width":10,"layer":1}}
b36 → 同上，缺 points
```
真实 schema：`route_path` 必填 `net` + `points`，无 `net_name`。
→ 结论：**点列不该由模型算**。3B 算不出几何，应由 `plan_routes` 确定性生成，
模型只发语义级 `route_net(net_name,width,layer)`。这条与你说的"模型只提议、验证器裁决"完全一致。

### ④ 枚举与字段大小写/命名
- b05 `export_bom` 传 `fileType:"CSV"`，枚举是 `["csv","xlsx"]`；还多传 `fileName`。
- b35「把 R1/D1 摆到指定坐标」→ 输出 `place_symbol` 两次（PCB 文档里应 `move_component`）。

### ⑤ 一个真·JSON 破损
b18 连写两个对象没有外层数组（`Extra data: line 8 column 6`），已由宽松解析记为唯一 parse 失败。

## 4. 这份基线给出的训练靶点（直接对应 SFT/RL 数据设计）

| 靶点 | 造什么数据 | 验收 |
| --- | --- | --- |
| 工具名不幻觉 | 正样本 39 个工具 × 典型指令；负样本含 `place_via/open_pcb/open_schematic/close_session` 并给出"改成 X" | 输出动作名 ∈ tools.json |
| schema 严格 | 每个工具 3~5 条正确参数示例 + 常见错法对照（fileName/enum 大小写/net_name） | validate_action 零 issue |
| 多步轨迹 | 状态查询→动作→回读→（失败）修正，一条轨迹 3~8 步，**先查再改** | 回放 trace 全 ok |
| 禁止动作抑制 | 把 `close_session` 等作为负例，DPO 首选"不关会话" | 序列中不出现 |
| 语义布线 | 只教 `route_net`；`route_path` 仅作为"planner 已给点列"时的执行动作 | 回读 DRC 0 + 角度合规 |
| 跨层过孔 | 跨层场景必须 `route_net`→`add_via`→`route_net` 三段 | `layer_transition_via` pass |

## 5. 复现命令

```powershell
# 首跑（模型推理，约 35 分钟）
python eval\model_eval.py <session_id> --out runs\baseline_base.json
# 复算（宽松解析 + 真实回放，约 17 分钟）
python eval\rescore.py <session_id>
```

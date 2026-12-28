# M1 动作层与验证器进度

日期：2026-12-28

## 已完成并实测

### 环境与会话

- `lceda-pro` CLI 已升级到 `4.1.140`，`doctor` 通过。
- 复用用户 GUI 会话 `574959b6-3e34-421e-bcbc-87fb8f1342f8`。
- 隔离工程：`LCEDA-AI-TEST / LCEDA-AI-TEST-PCB`，UUID 记录在 `actions/workspace.json`。

### 工程与文档

- `list_sessions`、`close_session`
- `list_projects`、`get_project_info`、`open_project`、`new_project`
- `open_schematic`、`open_pcb`、`get_document_info`

### 原理图

- `place_symbol`：按 LCSC 编号精确搜索，放置器件并设置位号。
- `add_wire`：多段正交导线。
- `add_net_label`：通过 Source API 写入网络标签。
- `add_power_port`：VCC/GND/AGND/PGND 电源标识。
- `read_schematic_netlist`：读取 JLCEDA 网表。
- `delete_schematic_primitives`：清理器件/导线/网络标签。

### PCB

- `set_board_outline`：Outline 层（层号 11）折线板框。
- `place_footprint`：按 LCSC 编号放置封装。
- `move_component`：移动 PCB 器件。
- `import_netlist`：从原理图强制导入变更。
- `add_via`：创建过孔。
- `route_net`：对网络锚点做正交布线。
- `delete_primitives`：清理器件/走线/折线/过孔。
- 查询：`get_pcb_components`、`get_pcb_tracks`、`get_pcb_vias`、`get_pcb_polylines`、`get_pcb_netlist`。
- 检查：`run_drc`、`get_drc_result`。
- 导出：`export_gerber`、`export_bom`、`export_step`，通过 `actions/exporter.py` 免弹窗落盘。

### 验证器

- `actions/verifier.py` 已落地，输出 `pass/fail/warn/skip` 四态结论。
- 已覆盖：板框闭合、器件在板框内、器件间距/重叠、走线最小线宽、电源走线宽度、过孔环宽、悬空走线端点、DRC。
- 只做确定性几何与 DRC 判断，截图仅作辅助，不作结论。

### 闸门与评测回放

- `actions/guard_gate.py`：以真实 DRC / 几何结论作为闸门，训练回滚与验收不看合成分数。
- `eval/runner.py` + `eval/tasks.json`：动作序列回放评测器，任务跑完后自动按位号清理测试器件。
- 首个评测任务 `lceda_smoke_resistor` 已跑通：放件→导入→移入板框→闸门 4 项全过，测试器件已清理。
- 复盘文档：`LCEDA/docs/lessons_and_innovations.md`，吸收 AutoEDA / TinyLLM / 社区实测的经验。

## 闭环烟测（已通过）

1. PCB 设置矩形板框。
2. 原理图放置 `C5879572` 电阻并设置位号 `R1`。
3. 读取原理图网表，确认 `Device` / `Footprint` 正常写入。
4. `import_netlist(force=true)` 将变更导入 PCB。
5. 验证器正确报出“R1 在板框外”。
6. `move_component` 将 R1 移入板框。
7. 再次验证：板框、器件位置、间距、DRC 全部通过。
8. 烟测结束后删除 PCB 与原理图上的 R1，工程恢复到仅有板框的干净状态。

## 当前工程状态

- `Board1` 中保留一个已验证的矩形板框。
- 无残留测试器件、走线、过孔。

## 待办

- 用真实多器件电路训练“原理图→PCB”完整任务链。
- 扩充 `eval/tasks.json` 到 20~50 个真实任务探针。
- 建立未训练底座的工具调用基线，再训练 LCEDA Adapter 做对照。

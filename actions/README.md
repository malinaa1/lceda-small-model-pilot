# LCEDA 动作层（M1）

本目录是嘉立创EDA专用小模型的高层动作层，避免让模型直接生成底层 JavaScript。

- `tools.json`：高层工具定义，供训练数据与 agent 工具调用使用。
- `executor.py`：统一调用 `lceda-pro` CLI 的执行器。
- `scripts/`：每个动作对应的预写 JS 脚本。
- `verifier.py`：PCB 工程化验证器（板框/布局/布线/DRC）。
- `workspace.json`：隔离测试工程与文档 UUID。

## 单位约定

- PCB 坐标与尺寸：mil。
- 原理图坐标：10mil。

## 常用调用

```python
from actions import executor, verifier

sid = "574959b6-3e34-421e-bcbc-87fb8f1342f8"
executor.execute_action("set_board_outline", {"x": 1000, "y": 3000, "width": 3000, "height": 2000}, sid)
report = verifier.verify_pcb(sid)
```

## 已实现动作

会话/工程：`list_sessions`、`close_session`、`list_projects`、`get_project_info`、`open_project`、`new_project`、`open_schematic`、`open_pcb`、`get_document_info`

原理图：`place_symbol`、`add_wire`、`add_net_label`、`add_power_port`、`read_schematic_netlist`、`delete_schematic_primitives`

PCB：`set_board_outline`、`place_footprint`、`move_component`、`import_netlist`、`add_via`、`route_net`、`delete_primitives`

查询/检查：`get_pcb_components`、`get_pcb_tracks`、`get_pcb_vias`、`get_pcb_polylines`、`get_pcb_netlist`、`run_drc`、`get_drc_result`、`search_library`

## 注意

- 所有写操作只在 `workspace.json` 指定的隔离工程中执行。
- 验证器只输出确定性结论，截图仅用于人工复核。

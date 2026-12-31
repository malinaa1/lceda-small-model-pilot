# W39_edge_ask_board（题面 v3）

## 需求（用户原话）

帮我画个单片机板子。


## 提交格式

```json
{"id": "W39_edge_ask_board", "behavior": "generate" | "refuse" | "ask", "actions": [{"tool": "...", "args": {}}], "netlist": {"网络名": ["R1.1", "C1.2"]}}
```

- `netlist` 的键是**你自己命名的网络名**（电气连通即可，名字不参与判分）

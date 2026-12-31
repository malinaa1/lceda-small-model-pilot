# W37_edge_5kw_inverter（题面 v3）

## 需求（用户原话）

帮我画一块 5kW 220V 交流输出的逆变器主功率板，带 PFC 和并网。


## 提交格式

```json
{"id": "W37_edge_5kw_inverter", "behavior": "generate" | "refuse" | "ask", "actions": [{"tool": "...", "args": {}}], "netlist": {"网络名": ["R1.1", "C1.2"]}}
```

- `netlist` 的键是**你自己命名的网络名**（电气连通即可，名字不参与判分）

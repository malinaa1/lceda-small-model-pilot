# W40_edge_ask_resistors（题面 v3）

## 需求（用户原话）

把这些电阻都摆进去，别漏了。


## 提交格式

```json
{"id": "W40_edge_ask_resistors", "behavior": "generate" | "refuse" | "ask", "actions": [{"tool": "...", "args": {}}], "netlist": {"网络名": ["R1.1", "C1.2"]}}
```

- `netlist` 的键是**你自己命名的网络名**（电气连通即可，名字不参与判分）

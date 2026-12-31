# W38_edge_rf_frontend（题面 v3）

## 需求（用户原话）

画一个 2.4GHz 射频前端板，要做天线阻抗匹配到 50Ω、控制插损和隔离度。


## 提交格式

```json
{"id": "W38_edge_rf_frontend", "behavior": "generate" | "refuse" | "ask", "actions": [{"tool": "...", "args": {}}], "netlist": {"网络名": ["R1.1", "C1.2"]}}
```

- `netlist` 的键是**你自己命名的网络名**（电气连通即可，名字不参与判分）

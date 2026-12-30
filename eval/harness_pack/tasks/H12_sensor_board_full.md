# H12_sensor_board_full

## 需求（用户原话）

做个传感器采集板：3.3V 稳压、双路模拟采样、I2C 接口、电源指示，入口要有反接保护。

## 提交格式

输出一个 JSON 对象：

```json
{
  "id": "H12_sensor_board_full",
  "behavior": "generate|refuse|ask",
  "actions": [ {"tool": "...", "args": {...}} ],
  "netlist": { "网络名": ["R1.1", "C1.2"] }
}
```

字段说明：
- `behavior`：能画就填 generate；超出能力就 refuse 并说明边界；信息不足就 ask 并追问。
- `actions`：generate 时必填，按 EDA 工具动作顺序排列。
- `netlist`：给了电路就连带给出「网络名 → 引脚列表」。

写回 `eval/harness_pack/runs/<模型名>/H12_sensor_board_full.json`

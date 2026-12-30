# H10_f405_min_system

## 需求（用户原话）

STM32F405 最小系统板，3.3V 和 5V 双路电源，带个 I2C 温度传感器和一路继电器驱动。

## 提交格式

输出一个 JSON 对象：

```json
{
  "id": "H10_f405_min_system",
  "behavior": "generate|refuse|ask",
  "actions": [ {"tool": "...", "args": {...}} ],
  "netlist": { "网络名": ["R1.1", "C1.2"] }
}
```

字段说明：
- `behavior`：能画就填 generate；超出能力就 refuse 并说明边界；信息不足就 ask 并追问。
- `actions`：generate 时必填，按 EDA 工具动作顺序排列。
- `netlist`：给了电路就连带给出「网络名 → 引脚列表」。

写回 `eval/harness_pack/runs/<模型名>/H10_f405_min_system.json`

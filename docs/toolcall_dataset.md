# 工具调用数据集（第一版，2026-12-28）

对应 `docs/baseline_report.md` 里诊断出的四类硬伤，这一版数据集是"按病灶造药"，
不是拿问答语料堆量。

## 产物

| 文件 | 内容 | 数量 |
| --- | --- | --- |
| `data/toolcall_sft.jsonl` | 正例：单动作 + 多步轨迹 | 50 条（43 单动作 + 7 轨迹，共 80 个动作） |
| `data/toolcall_prefs.jsonl` | 负例对照 bad→good + why | 10 对 |
| `runs/dataset_report.json` | schema 自检结果 | ok=true，零问题 |
| `runs/dataset_verify.json` | 真实 EDA 可执行性验收 | **50/50 通过**（1939 秒） |

## 每条样本的结构

```json
{"id": "traj_003", "kind": "traj", "instruction": "D1 在底层、R1 在顶层……",
 "pre": "led_layout_ready", "tools": [{"action": "add_via", "arguments": {...}}]}
```

- `pre`：验证/复现时需要的起始状态（复用 `eval/model_eval.prepare` 的状态机），
  `null` 表示空板。
- `tools`：模型要输出的目标 JSON 数组，就是评测里解析的那个格式。

## 四类病灶 → 数据怎么治

| 病灶（基线证据） | 数据侧处理 |
| --- | --- |
| 幻觉工具名 `place_via` | 正例只用真名 `add_via`；`pref_000` 给出 bad→good 对照与原因 |
| 乱切文档 `open_schematic`/`open_pcb` | 全部样本里**一次都不出现**；`pref_004/005` 专门教"不切文档直接干活" |
| 乱 `close_session` | 列入 `NOT_TAUGHT`，生成时自动剔除并报警；`pref_006` 明确"任务做完不需要收尾动作" |
| `route_path` 缺 points | 正例只教语义动作 `route_net`；`pref_001/002` 说明"点列不该由模型算" |
| 枚举大小写 `"CSV"` | 正例 `fileType:"csv"`；`pref_003` 对照 |
| PCB 里用 `place_symbol` | `pref_007` 对照：挪已有器件用 `move_component` |
| 参数名错 `keyword` vs `query` | `pref_009` 对照 |

## 两道自检闸门（都是硬闸门，不通过就不算数据可用）

1. **schema 闸门**（`runs/dataset_report.json`）：每条正例动作都过
   `validate_action(..., check_forbidden=False)` —— 工具名必须在 `tools.json` 里、
   必填参数齐全、枚举合法、类型匹配。当前 80/80 通过。
2. **可执行闸门**（`runs/dataset_verify.json`）：每条样本按 `pre` 预置状态后，
   在**真实嘉立创EDA**里顺序执行，记录每步 ok/error。当前 50/50 条全部跑通，
   包括 13 步的完整原理图→PCB→布线→DRC 轨迹。

复现：

```powershell
python data\build_toolcall_dataset.py
python data\verify_dataset.py <session_id>
```

## 已知边界（不掩饰）

- 50 条对 QLoRA 偏少，够验证"能不能学会格式与纪律"，不够覆盖全部 39 个工具的语料多样性。
  下一版按工具 × 坐标变体扩到 150~200 条，扩的是**同一批已验证动作**的参数置换，
  不引入未验证的新动作。
- 轨迹样本目前是"一次输出整串动作"，还没有"回读失败后如何修正"的分支轨迹
  （`traj_004` 只演示了正常的先查后改）。失败修正轨迹需要先有 DRC 失败的真实现场，
  属于下一步。
- `pre` 目前只服务验证；训练时不进 prompt（模型在真实使用里看的是用户指令 + 工具清单）。

# harness_pack_v3 计划（40 题）

- 目的：消除 v2 题包的偏科（v2 只有 14 题、9 题是 2 层小电路），按层数分层配额评更稳。
- 配额：{2: 12, 4: 12, 6: 12, 0: 4}（2层 12 / 4层 12 / 6层 12 / EDGE 4）
- 生成方式：`scratch/gen_pack_v3.py`；题面与 rubric 从同一份网表定义渲染，保证一致性（脚本内自动校验引脚不重复归属）。
- 产物：`tasks_v3/`（题面）、`rubric/`（评分要点）、`holdout_tasks_v3.json`、`ALL_TASKS_V3.md`。
- 判卷：`grade_harness_v2.py` 默认读 `holdout_tasks_v2.json`；判 v3 需把该路径改成 `holdout_tasks_v3.json`（或拷贝）。
- 说明：4/6 层题在题面中写明层叠要求，但当前判卷只判网表连通性；层叠/铺铜合规另需规则检查（后续接入 DRC/层叠校验收）。

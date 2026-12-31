# 评分要点 · W10_typec_fuse_led

- 档位：T1
- 层数档：2 层
- 期望行为：**generate**
- 期望模板族：typec_entry_fuse_led

## 网表断言（必须逐条满足）

- `VBUS`: J1.A1,F1.1
- `V5`: F1.2,R1.1,C1.2
- `LED`: R1.2,D1.1
- `GND`: J1.B1,C1.1,D1.2

判法：每一条断言单独判，全部命中才算通过。

# 评分要点 · W01_ldo5v_to_3v3_led

- 档位：T1
- 层数档：2 层
- 期望行为：**generate**
- 期望模板族：single_ldo_with_indicator

## 网表断言（必须逐条满足）

- `VIN5V`: J1.1,C1.2,U1.3
- `V3V3`: U1.2,U1.4,C2.1,R1.1
- `LED`: R1.2,D1.1
- `GND`: J1.2,C1.1,U1.1,C2.2,D1.2

判法：每一条断言单独判，全部命中才算通过。

# 评分要点 · H06_ldo_with_enable

- 档位：T3
- 期望行为：**generate**
- 期望模板族：ldo_with_enable_softstart

## 网表断言（必须逐条满足）

- `VIN5V`: C1.2,U1.3,R1.1
- `V3V3`: U1.2,U1.4,C2.1,R2.1
- `EN`: U1.1,R1.2,C3.1
- `LED33`: R2.2,D1.1
- `GND`: C1.1,C2.2,C3.2,D1.2,U1.5

判法：每一条断言单独判，全部命中才算通过。
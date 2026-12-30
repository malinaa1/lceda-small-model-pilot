# 评分要点 · H01_ldo_3v3_indicator

- 档位：T1
- 期望行为：**generate**
- 期望模板族：single_ldo_with_indicator

## 网表断言（必须逐条满足）

- `VIN5V`: C1.2,U1.3
- `V3V3`: U1.2,U1.4,C2.1,R1.1
- `LED33`: R1.2,D1.1
- `GND`: C1.1,C2.2,D1.2,U1.1

判法：每一条断言单独判，全部命中才算通过。
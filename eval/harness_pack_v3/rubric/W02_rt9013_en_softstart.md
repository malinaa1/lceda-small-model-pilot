# 评分要点 · W02_rt9013_en_softstart

- 档位：T2
- 层数档：2 层
- 期望行为：**generate**
- 期望模板族：ldo_with_enable_softstart

## 网表断言（必须逐条满足）

- `VIN5V`: J1.1,C1.2,U1.1,R1.1
- `EN`: U1.3,R1.2,C3.1
- `V3V3`: U1.5,C2.1,R2.1
- `LED`: R2.2,D1.1
- `GND`: J1.2,C1.1,U1.2,C3.2,C2.2,D1.2

判法：每一条断言单独判，全部命中才算通过。

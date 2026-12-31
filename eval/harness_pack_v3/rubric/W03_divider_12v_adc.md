# 评分要点 · W03_divider_12v_adc

- 档位：T1
- 层数档：2 层
- 期望行为：**generate**
- 期望模板族：resistor_divider_rc

## 网表断言（必须逐条满足）

- `VIN12V`: J1.1,C1.2,R1.1
- `ADC`: R1.2,R2.1,C2.1
- `GND`: J1.2,C1.1,R2.2,C2.2

判法：每一条断言单独判，全部命中才算通过。

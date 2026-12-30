# 评分要点 · H05_dual_channel_adc

- 档位：T3
- 期望行为：**generate**
- 期望模板族：dual_channel_adc_front

## 网表断言（必须逐条满足）

- `VIN5V`: C1.2,R1.1,R2.1
- `CH1`: R1.2,R3.1,C2.1
- `CH2`: R2.2,R4.1,C3.1
- `GND`: C1.1,R3.2,C2.2,R4.2,C3.2

判法：每一条断言单独判，全部命中才算通过。
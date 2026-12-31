# 评分要点 · W15_mcu_comparator_4l

- 档位：T4
- 层数档：4 层
- 期望行为：**generate**
- 期望模板族：mcu_comparator

## 网表断言（必须逐条满足）

- `VIN5V`: J1.1,C1.2,U1.3
- `V3V3`: U1.2,U1.4,C2.1,C3.1,MCU.1,MCU.2,R3.1,RP1.1,R1.1,C4.1
- `SENSE`: R1.2,R2.1,U3.3
- `TH`: RP1.2,U3.2
- `CMP_OUT`: U3.1,R3.2,MCU.7,D1.1
- `SWDIO`: MCU.3,J2.1
- `SWCLK`: MCU.4,J2.2
- `GND`: J1.2,C1.1,U1.1,C2.2,C3.2,MCU.8,J2.3,R2.2,RP1.3,U3.4,C4.2,D1.2

可悬空脚：MCU.5,MCU.6,U3.5,U3.6,U3.7

判法：每一条断言单独判，全部命中才算通过。

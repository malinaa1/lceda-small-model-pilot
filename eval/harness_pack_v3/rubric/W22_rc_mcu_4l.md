# 评分要点 · W22_rc_mcu_4l

- 档位：T4
- 层数档：4 层
- 期望行为：**generate**
- 期望模板族：mcu_rc_filter

## 网表断言（必须逐条满足）

- `V5`: J1.1,R1.1,C1.2
- `RC_MID`: R1.2,C1.1,R2.1
- `VIN_LDO`: R2.2,C2.1,U1.3
- `V3V3`: U1.2,U1.4,C3.1,C4.1,MCU.1,MCU.2,R4.2,R5.2
- `SWDIO`: MCU.3,J2.1
- `SWCLK`: MCU.4,J2.2
- `SCL`: MCU.5,R4.1,U3.4
- `SDA`: MCU.6,R5.1,U3.5
- `GND`: J1.2,C2.2,U1.1,C3.2,C4.2,MCU.8,J2.3,U3.1

可悬空脚：MCU.7

判法：每一条断言单独判，全部命中才算通过。

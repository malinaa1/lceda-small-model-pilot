# 评分要点 · W34_mcu_12v_sense_6l

- 档位：T4
- 层数档：6 层
- 期望行为：**generate**
- 期望模板族：industrial_sense_6l

## 网表断言（必须逐条满足）

- `VIN5V`: J1.1,C1.2,U1.3
- `V3V3`: U1.2,U1.4,C2.1,C3.1,MCU.1,MCU.2,RP1.1,R3.1
- `SENSE`: R1.2,R2.1,C4.1,MCU.7
- `WIPER`: RP1.2
- `RELAY_DRV`: R3.2,R6.1
- `RELAY_OPT`: R6.2,U4.1
- `SWDIO`: MCU.3,J2.1
- `SWCLK`: MCU.4,J2.2
- `GND`: J1.2,C1.1,U1.1,C2.2,C3.2,R2.2,C4.2,MCU.8,J2.3,RP1.3,U4.2,U5.2

可悬空脚：MCU.5,MCU.6

判法：每一条断言单独判，全部命中才算通过。

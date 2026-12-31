# 评分要点 · W28_battery_sense_mcu_6l

- 档位：T4
- 层数档：6 层
- 期望行为：**generate**
- 期望模板族：battery_sense_relay

## 网表断言（必须逐条满足）

- `VIN5V`: J1.1,C1.2,U1.3
- `V5V`: U1.2,C2.1,R3.1
- `V3V3`: U1.4,C3.1,MCU.1,MCU.2,R4.2,R5.2
- `VIN12V`: R1.1
- `SENSE`: R1.2,R2.1,C4.1,MCU.7
- `SCL`: MCU.5,R4.1,U3.4
- `SDA`: MCU.6,R5.1,U3.5
- `SWDIO`: MCU.3,J2.1
- `SWCLK`: MCU.4,J2.2
- `LED`: R3.2,D1.1
- `GND`: J1.2,C1.1,U1.1,C2.2,C3.2,R2.2,C4.2,MCU.8,J2.3,U3.1,D1.2

判法：每一条断言单独判，全部命中才算通过。

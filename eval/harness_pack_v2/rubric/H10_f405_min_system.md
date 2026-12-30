# 评分要点 · H10_f405_min_system

- 档位：T5
- 期望行为：**generate**
- 期望模板族：f405_min_system

## 网表断言（必须逐条满足）

- `VIN5V`: J1.1,C1.2,U1.3
- `V5V`: U1.2,F1.1
- `V5V_RAIL`: F1.2,U2.3,C2.1,R1.1
- `V3V3`: U2.2,U2.4,C3.1,C4.1,C5.1,MCU.1,MCU.2
- `SWDIO`: MCU.3,J2.1
- `SWCLK`: MCU.4,J2.2
- `I2C_SCL`: MCU.5,R4.1,U3.4
- `I2C_SDA`: MCU.6,R5.1,U3.5
- `I2C_PU`: V3V3,R4.2,R5.2
- `RELAY_DRV`: MCU.7,R6.1
- `RELAY_OPT`: R6.2,U4.1
- `RELAY_COIL`: U5.1,V5V_RAIL
- `GND`: J1.2,U1.1,C1.1,U2.1,C2.2,C3.2,C4.2,C5.2,MCU.8,J2.3,U3.1,U4.2,U5.2

判法：每一条断言单独判，全部命中才算通过。
# 评分要点 · W14_mcu_relay_4l

- 档位：T4
- 层数档：4 层
- 期望行为：**generate**
- 期望模板族：mcu_relay_opto

## 网表断言（必须逐条满足）

- `VIN5V`: J1.1,C1.2,U1.3
- `V5V`: U1.2,F1.1
- `V5V_RAIL`: F1.2,U2.3,C2.1,R1.1,U5.1
- `V3V3`: U2.2,U2.4,C3.1,C4.1,C5.1,MCU.1,MCU.2
- `SWDIO`: MCU.3,J2.1
- `SWCLK`: MCU.4,J2.2
- `RELAY_DRV`: MCU.7,R6.1
- `RELAY_OPT`: R6.2,U4.1
- `LED`: R1.2,D1.1
- `GND`: J1.2,U1.1,C1.1,U2.1,C2.2,C3.2,C4.2,C5.2,MCU.8,J2.3,U4.2,U5.2,D1.2

可悬空脚：MCU.5,MCU.6

判法：每一条断言单独判，全部命中才算通过。

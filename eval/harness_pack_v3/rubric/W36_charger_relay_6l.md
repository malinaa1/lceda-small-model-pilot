# 评分要点 · W36_charger_relay_6l

- 档位：T5
- 层数档：6 层
- 期望行为：**generate**
- 期望模板族：charger_relay_board_6l

## 网表断言（必须逐条满足）

- `VBUS`: J1.A1,C1.2,U1.4,U1.8
- `VBAT`: U1.5,BT1.1,BT1.3,C2.1,U2.3
- `PROG`: U1.2,R1.1
- `CHRG`: U1.7,R2.1
- `LED_CHG`: R2.2,D1.1
- `V3V3`: U2.2,U2.4,C3.1,C4.1,MCU.1,MCU.2,R3.1
- `RELAY_DRV`: MCU.7,R6.1
- `RELAY_OPT`: R6.2,U4.1
- `SWDIO`: MCU.3,J2.1
- `SWCLK`: MCU.4,J2.2
- `LED_PWR`: R3.2,D2.1
- `GND`: J1.B1,C1.1,U1.1,U1.3,U1.9,BT1.2,BT1.4,C2.2,D1.2,R1.2,U2.1,C3.2,C4.2,MCU.8,J2.3,U4.2,U5.2,D2.2

可悬空脚：U1.6,MCU.5,MCU.6

判法：每一条断言单独判，全部命中才算通过。

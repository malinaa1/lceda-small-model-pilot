# 评分要点 · W07_tp4056_charger

- 档位：T3
- 层数档：2 层
- 期望行为：**generate**
- 期望模板族：liion_charger_led

## 网表断言（必须逐条满足）

- `VBUS`: J1.A1,C1.2,U1.4,U1.8
- `BAT`: U1.5,BT1.1,BT1.3,C2.1
- `PROG`: U1.2,R1.1
- `CHRG`: U1.7,R2.1
- `LED_CHG`: R2.2,D1.1
- `GND`: J1.B1,C1.1,U1.1,U1.3,U1.9,BT1.2,BT1.4,C2.2,D1.2,R1.2

可悬空脚：U1.6

判法：每一条断言单独判，全部命中才算通过。

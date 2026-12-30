# 评分要点 · H09_battery_3v3_charger_guard

- 档位：T4
- 期望行为：**generate**
- 期望模板族：liion_charger_3v3_guard

## 网表断言（必须逐条满足）

- `VBUS`: J1.1,U1.1
- `VBAT`: U1.2,BT1.1,U3.1
- `VBAT_PROT`: U3.2,U2.3,R1.1
- `V3V3`: U2.2,U2.4,C2.1,R2.1
- `LED_CHG`: R1.2,D1.1
- `LED_PWR`: R2.2,D2.1
- `GND`: J1.2,U1.3,BT1.2,U3.3,C2.2,D1.2,D2.2,U2.1

判法：每一条断言单独判，全部命中才算通过。
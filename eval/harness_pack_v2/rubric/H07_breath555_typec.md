# 评分要点 · H07_breath555_typec

- 档位：T4
- 期望行为：**generate**
- 期望模板族：breath555_typec_liion

## 网表断言（必须逐条满足）

- `VBUS`: J1.A1,U1.1
- `VBAT`: U1.2,BT1.1,S1.1
- `VCC`: S1.2,U2.8,U2.4,R1.1
- `TIMING`: U2.3,R1.2,R2.1,C1.1
- `DISCHARGE`: U2.7,R2.2
- `PWM`: U2.3,R3.1
- `LED_A`: R3.2,D1.1
- `GND`: J1.B1,U1.3,BT1.2,C1.2,U2.1,D1.2

判法：每一条断言单独判，全部命中才算通过。
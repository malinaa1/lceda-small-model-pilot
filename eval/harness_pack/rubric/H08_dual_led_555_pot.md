# 评分要点 · H08_dual_led_555_pot

- 档位：T4
- 期望行为：**generate**
- 期望模板族：dual_led_555_pot

## 网表断言（必须逐条满足）

- `VIN5V`: C1.2,U1.8,U1.4,R1.1
- `TIMING`: U1.3,R1.2,RP1.1,C2.1
- `DISCHARGE`: U1.7,RP1.2
- `WIPER`: RP1.3,C2.2
- `BREATH`: U1.3,R2.1
- `BREATH_LED`: R2.2,D1.1
- `STEADY_LED`: R3.2,D2.1
- `GND`: C1.1,U1.1,C2.3,D1.2,D2.2,R3.1

判法：每一条断言单独判，全部命中才算通过。
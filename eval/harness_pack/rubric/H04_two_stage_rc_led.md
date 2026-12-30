# 评分要点 · H04_two_stage_rc_led

- 档位：T2
- 期望行为：**generate**
- 期望模板族：two_stage_rc_lowpass

## 网表断言（必须逐条满足）

- `VIN`: R1.1,C1.2
- `N1`: R1.2,R2.1,C1.1
- `N2`: R2.2,R3.1,C2.1
- `N3`: R3.2,C2.2,D1.1
- `GND`: D1.2

判法：每一条断言单独判，全部命中才算通过。
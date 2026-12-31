# 评分要点 · W08_lm393_comparator_led

- 档位：T2
- 层数档：2 层
- 期望行为：**generate**
- 期望模板族：comparator_pot_led

## 网表断言（必须逐条满足）

- `VCC`: J1.1,C1.2,U1.8,R3.1,RP1.1,R1.1
- `SENSE`: R1.2,R2.1,U1.3
- `TH`: RP1.2,U1.2
- `OUT`: U1.1,R3.2,R4.1
- `LED`: R4.2,D1.1
- `GND`: J1.2,C1.1,R2.2,RP1.3,U1.4,D1.2

可悬空脚：U1.5,U1.6,U1.7

判法：每一条断言单独判，全部命中才算通过。

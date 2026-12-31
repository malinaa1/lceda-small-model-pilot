# 评分要点 · W09_switch_opto_relay

- 档位：T2
- 层数档：2 层
- 期望行为：**generate**
- 期望模板族：switch_opto_relay

## 网表断言（必须逐条满足）

- `V5`: J1.1,C1.2,S1.1,U3.1,R3.1
- `SW_OUT`: S1.2,R1.1
- `OPTO_A`: R1.2,U2.1
- `IND`: R3.2,D1.1
- `GND`: J1.2,C1.1,U2.2,U3.2,D1.2

可悬空脚：S1.3

判法：每一条断言单独判，全部命中才算通过。

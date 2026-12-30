# 评分要点 · H11_relay_board_mcu

- 档位：T5
- 期望行为：**generate**
- 期望模板族：mcu_dual_relay_isolation

## 网表断言（必须逐条满足）

- `VIN5V`: J1.1,C1.2,U1.3
- `V5V`: U1.2,C2.1,U2.1,U3.1
- `V3V3`: U1.4,C3.1,MCU.1
- `DRV1`: R1.2,U4.1
- `DRV2`: R2.2,U5.1
- `OPTO1`: R3.2,U4.2
- `OPTO2`: R4.2,U5.2
- `STATUS`: R5.2,LED1.1,R6.2,LED2.1
- `GND`: J1.2,U1.1,C1.1,C2.2,C3.2,MCU.2,U4.3,U5.3,LED1.2,LED2.2

判法：每一条断言单独判，全部命中才算通过。
# 评分要点 · W35_mcu_dual_rail_sensor_led_6l

- 档位：T5
- 层数档：6 层
- 期望行为：**generate**
- 期望模板族：core_ctrl_board_6l

## 网表断言（必须逐条满足）

- `V5_IN`: J1.1,C1.2,F1.1
- `VIN5V`: F1.2,U1.3
- `V5V`: U1.2,C2.1,U5.1,R7.1
- `V3V3`: U1.4,C3.1,MCU.1,MCU.2,R4.2,R5.2
- `SWDIO`: MCU.3,J2.1
- `SWCLK`: MCU.4,J2.2
- `SCL`: MCU.5,R4.1,U3.4
- `SDA`: MCU.6,R5.1,U3.5
- `RELAY_DRV`: MCU.7,R6.1
- `RELAY_OPT`: R6.2,U4.1
- `LED`: R7.2,D1.1
- `GND`: J1.2,C1.1,C2.2,U1.1,C3.2,MCU.8,J2.3,U3.1,U4.2,U5.2,D1.2

判法：每一条断言单独判，全部命中才算通过。

# 评分要点 · H12_sensor_board_full

- 档位：T5
- 期望行为：**generate**
- 期望模板族：sensor_acquire_board

## 网表断言（必须逐条满足）

- `VIN_RAW`: J1.1,D1.1
- `VIN_PROT`: D1.2,C1.2,U1.3
- `V3V3`: U1.2,U1.4,C2.1,R1.1,MCU.1,R3.1,R4.1
- `A1`: R1.2,R2.1,C3.1,MCU.2
- `A2`: R3.2,R4.2,C4.1,MCU.3
- `I2C_SCL`: MCU.4,R5.1
- `I2C_SDA`: MCU.5,R6.1
- `PWR_LED`: R7.2,D2.1
- `GND`: J1.2,C1.1,U1.1,C2.2,R2.2,C3.2,C4.2,MCU.6,R5.2,R6.2,D2.2

判法：每一条断言单独判，全部命中才算通过。
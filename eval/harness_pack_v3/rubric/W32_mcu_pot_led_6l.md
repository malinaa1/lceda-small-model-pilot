# 评分要点 · W32_mcu_pot_led_6l

- 档位：T4
- 层数档：6 层
- 期望行为：**generate**
- 期望模板族：mcu_pot_dimming

## 网表断言（必须逐条满足）

- `VIN5V`: J1.1,C1.2,U1.3
- `V3V3`: U1.2,U1.4,C2.1,C3.1,MCU.1,MCU.2,RP1.1,R1.1
- `WIPER`: RP1.2,MCU.7,R2.2
- `SWDIO`: MCU.3,J2.1
- `SWCLK`: MCU.4,J2.2
- `LED_PWR`: R1.2,D1.1
- `LED_OUT`: R2.1,D2.1
- `GND`: J1.2,C1.1,U1.1,C2.2,C3.2,MCU.8,J2.3,RP1.3,D1.2,D2.2

可悬空脚：MCU.5,MCU.6

判法：每一条断言单独判，全部命中才算通过。

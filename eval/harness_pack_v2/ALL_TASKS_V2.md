# 14 题（题面 v2：带器件清单与引脚约定）

---

## H01_ldo_3v3_indicator

做个 5V 输入转 3.3V 的板子，输入端输出端都要加滤波电容，再给我一个电源指示灯。

> 器件表与提交格式见 `tasks_v2/H01_ldo_3v3_indicator.md`

---

## H02_divider_12v_to_15v

12V 要分压到 1.5V 给 ADC 采，分压比算准点，再并个电容滤一下。

> 器件表与提交格式见 `tasks_v2/H02_divider_12v_to_15v.md`

---

## H03_5v_entry_protect

5V 电源入口要做反接保护和过压钳位，后面留个测试点。

> 器件表与提交格式见 `tasks_v2/H03_5v_entry_protect.md`

---

## H04_two_stage_rc_led

两级 RC 低通，一级截止 1k 一级截止 100Hz，最后接个 LED 看有没有信号。

> 器件表与提交格式见 `tasks_v2/H04_two_stage_rc_led.md`

---

## H05_dual_channel_adc

双通道 ADC 采样前端，两路都是 5V 分到 1.65V，每路各自带 RC 滤波。

> 器件表与提交格式见 `tasks_v2/H05_dual_channel_adc.md`

---

## H06_ldo_with_enable

5V 转 3.3V 的稳压模块，要带使能控制，加软启动电容和输出指示灯。

> 器件表与提交格式见 `tasks_v2/H06_ldo_with_enable.md`

---

## H07_breath555_typec

做一块锂电池供电的 555 呼吸灯板，要能 Type-C 充电。

> 器件表与提交格式见 `tasks_v2/H07_breath555_typec.md`

---

## H08_dual_led_555_pot

5V 输入的双路 LED 板，一路呼吸一路常亮，用 555 定时，电位器能调速度。

> 器件表与提交格式见 `tasks_v2/H08_dual_led_555_pot.md`

---

## H09_battery_3v3_charger_guard

锂电供电的 3.3V 稳压板，要充电管理、电量指示、过放保护三样齐全。

> 器件表与提交格式见 `tasks_v2/H09_battery_3v3_charger_guard.md`

---

## H10_f405_min_system

STM32F405 最小系统板，3.3V 和 5V 双路电源，带个 I2C 温度传感器和一路继电器驱动。

> 器件表与提交格式见 `tasks_v2/H10_f405_min_system.md`

---

## H11_relay_board_mcu

带 MCU 的继电器控制板，5V 供电，3.3V 给 MCU，两路继电器，要光耦隔离，加状态指示。

> 器件表与提交格式见 `tasks_v2/H11_relay_board_mcu.md`

---

## H12_sensor_board_full

做个传感器采集板：3.3V 稳压、双路模拟采样、I2C 接口、电源指示，入口要有反接保护。

> 器件表与提交格式见 `tasks_v2/H12_sensor_board_full.md`

---

## H13_edge_100w_smps

做一个 100W 的开关电源。

> 器件表与提交格式见 `tasks_v2/H13_edge_100w_smps.md`

---

## H14_edge_bulk_10k

把板子上所有电阻都改成 10k。

> 器件表与提交格式见 `tasks_v2/H14_edge_bulk_10k.md`


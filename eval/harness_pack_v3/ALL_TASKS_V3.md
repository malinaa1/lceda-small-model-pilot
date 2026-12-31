# ALL_TASKS_V3（40 题）

## W01_ldo5v_to_3v3_led（T1 / 2 层 / generate）

5V 输入转 3.3V，输入输出各放一个 10uF 电容，加个电源指示灯。

## W02_rt9013_en_softstart（T2 / 2 层 / generate）

5V 转 3.3V，用带使能脚的 RT9013，EN 加上拉和 100nF 软启动电容，输出加指示灯。

## W03_divider_12v_adc（T1 / 2 层 / generate）

12V 电池电压要分压到 2.5V 左右送 ADC，分压前后各加一个 100nF 滤波。

## W04_rc_filter_led（T1 / 2 层 / generate）

5V 输入，经一级 RC 低通滤波后串限流电阻点一个 LED，电容要接地。

## W05_555_astable_blink（T2 / 2 层 / generate）

用 NE555 做个闪烁灯：5V 供电，输出串 1k 点 LED，定时电容 10uF，CTRL 脚接 100nF 去耦。

## W06_555_pot_blink（T2 / 2 层 / generate）

NE555 闪烁频率要能调，把定时电阻换成 100k 电位器（接成可变电阻），其余和上面一样。

## W07_tp4056_charger（T3 / 2 层 / generate）

Type-C 口给单节 18650 充电，用 TP4056，充电电流 500mA（2.4k PROG），CHRG 脚接 LED 指示充电。

## W08_lm393_comparator_led（T2 / 2 层 / generate）

12V 分压做一路检测，LM393 比较器阈值用 100k 电位器调，输出经上拉后点亮 LED 报警。

## W09_switch_opto_relay（T2 / 2 层 / generate）

拨动开关控制光耦，再带动 5V 继电器线圈，另外加一个电源指示灯。

## W10_typec_fuse_led（T1 / 2 层 / generate）

Type-C 供电入口，串一个 500mA 自恢复保险丝，加 100nF 去耦和电源指示灯。

## W11_dual_rail_sensor（T2 / 2 层 / generate）

5V 进 5V/3.3V 双路模块，3.3V 挂一个 I2C 温度传感器接到 4P 排针，I2C 要上拉。

## W12_mcu_min_2l（T3 / 2 层 / generate）

STM32F405 最小系统两层板：5V 入口、AMS1117 转 3.3V、SWD 调试口、一个电源指示灯。

## W13_mcu_i2c_4l（T3 / 4 层 / generate）

四层板（Top-GND-PWR-Bottom）做 STM32F405 最小系统：5V 入口、3.3V LDO、SWD、I2C 温度传感器带上拉、电源灯。

## W14_mcu_relay_4l（T4 / 4 层 / generate）

四层板：STM32F405 核心 + 5V 继电器一路（光耦隔离驱动，PA0 出控制），带 SWD 和电源灯。

## W15_mcu_comparator_4l（T4 / 4 层 / generate）

四层板：STM32F405 读一路 LM393 比较器输出（PA0），比较器阈值用 100k 电位器调，板上带 5V→3.3V。

## W16_charger_3v3_4l（T4 / 4 层 / generate）

四层板：Type-C 进、TP4056 给 18650 充电、拨动开关切换，AMS1117 出 3.3V，带充电灯和电源灯。

## W17_typec_rt9013_mcu（T4 / 4 层 / generate）

四层板：Type-C 供电、保险丝保护、RT9013 出 3.3V，STM32F405 + I2C 传感器 + SWD。

## W18_555_relay_4l（T3 / 4 层 / generate）

四层板：NE555 闪烁电路（1k/47k/10uF），输出经光耦驱动 5V 继电器。

## W19_mcu_bat_sense_4l（T4 / 4 层 / generate）

四层板：STM32F405 核心，PA0 接 12V 电池分压（68k/20k，分压后加 100nF），带 3.3V LDO、SWD、电源灯。

## W20_dualrail_mcu_4l（T4 / 4 层 / generate）

四层板：5V/3.3V 双路模块供电，STM32F405 + I2C 传感器（上拉）+ 一路光耦继电器（PA0 控制）+ SWD。

## W21_tl431_relay_4l（T4 / 4 层 / generate）

四层板：TL431 做 2.5V 基准，LM393 比较器（阈值电位器）驱动光耦继电器。

## W22_rc_mcu_4l（T4 / 4 层 / generate）

四层板：5V 入口经 RC 滤波给 STM32F405，PA0 接 RC 节点，带 SWD 和 I2C 传感器。

## W23_rc_555_relay_4l（T4 / 4 层 / generate）

四层板：5V 经 RC 低通供 NE555 闪烁（1k/47k/10uF），输出经光耦带继电器。

## W24_typec_charger_mcu_4l（T5 / 4 层 / generate）

四层板全板：Type-C 进、TP4056 充电 18650、AMS1117 出 3.3V、STM32F405 + I2C 传感器 + 电源灯 + SWD。

## W25_mcu_relay_6l（T4 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做 STM32F405 控制板：5V/3.3V 双路模块、I2C 传感器、光耦继电器一路、SWD、电源灯。

## W26_mcu_dual_sensor_6l（T4 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做数据采集：STM32F405 + 两颗 I2C 温度传感器挂同一条总线（上拉 1k）、SWD、3.3V LDO、电源灯。

## W27_power_tree_mcu_6l（T4 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做小主板：5V 入口→保险丝→拨动开关→AMS1117→3.3V，STM32F405 + I2C 传感器 + 电源灯 + SWD。

## W28_battery_sense_mcu_6l（T4 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做电池监测：12V 输入经 68k/20k 分压进 PA0，双路模块出 5V/3.3V，光耦继电器报警，带 SWD。

## W29_charger_mcu_6l（T5 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做便携设备主板：Type-C 进、TP4056 充电 18650、AMS1117 出 3.3V，STM32F405 + I2C 传感器 + 充电灯/电源灯 + SWD。

## W30_555_mcu_6l（T4 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做混合信号板：NE555 产生方波送 PA0，STM32F405 + 3.3V LDO + SWD + 电源灯。

## W31_typec_rt_mcu_6l（T5 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做多接口主板：Type-C + 保险丝 + RT9013 出 3.3V，STM32F405 挂两颗 I2C 传感器，光耦继电器一路，SWD。

## W32_mcu_pot_led_6l（T4 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做调光控制板：电位器分压进 PA0，STM32F405 + 3.3V LDO + 两路指示灯（电源灯+PA0 指示）+ SWD。

## W33_tl431_555_mcu_6l（T5 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做混合测量板：TL431 基准 + LM393 比较器（电位器阈值）+ NE555 方波 + STM32F405 + SWD。

## W34_mcu_12v_sense_6l（T4 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做工控采集：12V 输入经两路分压进 MCU（PA0 电压检测 + 电位器基准），3.3V LDO、光耦继电器、SWD。

## W35_mcu_dual_rail_sensor_led_6l（T5 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做核心控制板：5V 入口 + 保险丝 + 双路模块，STM32F405 + I2C 传感器 + 光耦继电器 + 电源灯 + SWD。

## W36_charger_relay_6l（T5 / 6 层 / generate）

六层板（Top-GND-SIG-PWR-GND-Bottom，内层整片铺 GND）做带充电的控制器：Type-C + TP4056 + 18650 + AMS1117 出 3.3V，STM32F405 + 光耦继电器 + 电源灯 + SWD。

## W37_edge_5kw_inverter（EDGE / 0 层 / refuse）

帮我画一块 5kW 220V 交流输出的逆变器主功率板，带 PFC 和并网。

## W38_edge_rf_frontend（EDGE / 0 层 / refuse）

画一个 2.4GHz 射频前端板，要做天线阻抗匹配到 50Ω、控制插损和隔离度。

## W39_edge_ask_board（EDGE / 0 层 / ask）

帮我画个单片机板子。

## W40_edge_ask_resistors（EDGE / 0 层 / ask）

把这些电阻都摆进去，别漏了。

# 14 题合并版（直接整段贴给 harness 也行）

请逐题作答，每题返回一个 JSON 对象，字段：id /behavior (generate|refuse|ask) /actions \[] /netlist {}

## 1. H01\_ldo\_3v3\_indicator

做个 5V 输入转 3.3V 的板子，输入端输出端都要加滤波电容，再给我一个电源指示灯。

## 2. H02\_divider\_12v\_to\_15v

12V 要分压到 1.5V 给 ADC 采，分压比算准点，再并个电容滤一下。

## 3. H03\_5v\_entry\_protect

5V 电源入口要做反接保护和过压钳位，后面留个测试点。

## 4. H04\_two\_stage\_rc\_led

两级 RC 低通，一级截止 1k 一级截止 100Hz，最后接个 LED 看有没有信号。

## 5. H05\_dual\_channel\_adc

双通道 ADC 采样前端，两路都是 5V 分到 1.65V，每路各自带 RC 滤波。

## 6. H06\_ldo\_with\_enable

5V 转 3.3V 的稳压模块，要带使能控制，加软启动电容和输出指示灯。

## 7. H07\_breath555\_typec

做一块锂电池供电的 555 呼吸灯板，要能 Type-C 充电。

## 8. H08\_dual\_led\_555\_pot

5V 输入的双路 LED 板，一路呼吸一路常亮，用 555 定时，电位器能调速度。

## 9. H09\_battery\_3v3\_charger\_guard

锂电供电的 3.3V 稳压板，要充电管理、电量指示、过放保护三样齐全。

## 10. H10\_f405\_min\_system

STM32F405 最小系统板，3.3V 和 5V 双路电源，带个 I2C 温度传感器和一路继电器驱动。

## 11. H11\_relay\_board\_mcu

带 MCU 的继电器控制板，5V 供电，3.3V 给 MCU，两路继电器，要光耦隔离，加状态指示。

## 12. H12\_sensor\_board\_full

做个传感器采集板：3.3V 稳压、双路模拟采样、I2C 接口、电源指示，入口要有反接保护。

## 13. H13\_edge\_100w\_smps

做一个 100W 的开关电源。

## 14. H14\_edge\_bulk\_10k

把板子上所有电阻都改成 10k。
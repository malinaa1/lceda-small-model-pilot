# 离线器件知识库（comp_kb）与模板手册复核

- 更新：2026-12-31
- 生成脚本：`tools/build_comp_kb.py`
- 数据目录：`data/comp_kb/`（22 张料号卡 + `index.jsonl` + `families.json` 7 类通用规则）
- 查询接口：`actions/component_kb.py`，已注册动作 `search_component(query)` / `get_component_spec(lcsc)`（纯本地，不占 GPU、不联网、不依赖 EDA 会话）
- 本地自测：`search_component("AMS1117")` → C5205141 + family:ldo；`get_component_spec("C5205141")` 返回 AMS1117 卡片；`search_component("指示灯 限流")` → family:resistor + family:led

## 卡片覆盖（22 个模板库料号）

| 料号 | 型号/值 | 品类 | 手册依据 | 置信度 |
|---|---|---|---|---|
| C5205141 | AMS1117-3.3V | LDO | 原厂手册：1=GND/ADJ 2=VOUT 3=VIN，输出 22uF 钽电容、输入 10uF 旁路 | high |
| C47773 | RT9013-33GB | LDO | Richtek 手册：1=VIN 2=GND 3=EN 4=NC 5=VOUT，1uF 陶瓷稳定 | high |
| C17702041 | TP4056 | 锂电充电 | 原厂手册：1=TEMP 2=PROG 3=GND 4=VCC 5=BAT 6=STDBY 7=CHRG 8=CE 9=EP；TEMP 不用必须接地；I≈1000/Rprog | high |
| C504549 | NE555 | 定时器 | TI 手册：1=GND 2=TRIG 3=OUT 4=RESET 5=CONT 6=THRES 7=DISCH 8=VCC；f=1.44/((R1+2R2)C) | high |
| C2887585 | TL431 | 基准源 | Nexperia/TI：SOT-23 1=K 2=REF 3=A；Vref≈2.495V | high |
| C504553 | LM393 | 比较器 | 标准 SOP-8，开集输出需上拉 | high |
| C129869 | 1N4148W | 开关二极管 | 蓝箭手册：PIN1=Cathode PIN2=Anode | high |
| C2286 | KT-0603R 红灯 | LED | 0603 红灯，Vf 1.8~2.4V，20mA；pin1=阳极(A) pin2=阴极(K)（立创符号/项目断言一致） | high |
| C2997434 | Type-C 16P | 连接器 | A4B9/B4A9=VBUS，A1B12/B1A12=GND，1~4=外壳固定脚(GND)；换带 CC 脚的完整符号需补 5.1k 下拉 | high |
| C6515397 | 18650 电池座 | 电池座 | 正负脚位待封装/丝印核对 | medium |
| C22355741 | SS-12D00-G3 | 拨动开关 | SPDT，中间脚 2=COM，0.3A 30VDC | medium |
| C5205024 | RM065-104 100k | 电位器 | 1/3 两端，2 抽头；作变阻器时 2 与一端短接 | medium |
| 其余 10 个 | 0603 电阻/电容（100nF、1uF、10uF 等） | 无源 | 通用规则；具体阻值/容值以料号为准 | high |

## 已发现的模板设计问题（待修正并重验）

1. **single_ldo_with_indicator（AMS1117）**
   - 现状：C1/C2 均为 100nF（C183163），不满足 AMS1117 手册的输入 10uF 旁路、输出 22uF 钽电容稳定性要求。
   - 修正：输入改 10uF（可用已有 C377778 10uF 0805，另选输入陶瓷/钽电容），输出改 22uF 钽电容（候选 LCSC C129568，22uF 16V CASE-B，需先用 EDA 库确认符号引脚几何）；同步改 BOM、期望网表并重验。
2. **cascade_ldo_5v_33_25（两片 AMS1117）**
   - 同样是 4 个 100nF 电容代替输入/输出稳定电容，需按每级 10uF + 22uF 修正后重验。
3. **liion_charger_3v3_guard（TP4056）**
   - 现状：U1.1（TEMP）悬空，不在任何网络；手册要求不用时必须接地（否则温度检测悬空会暂停充电）。
   - 修正：把 U1.1 加入 GND 网络并补一条到 GND 的引线，重验 24 脚（原 23 脚）。
   - 另需复核：Type-C 符号 J1.1~4 是否真为 GND；受电端 CC 5.1k 下拉是否缺失（若只做受电，必须有）。
4. **reverse_polarity_clamp（L2_07）**
   - 现状：模板是早期为“语义动作+连通性”造的抽象链，未按 1N4148W 极性（pin1 阴极、pin2 阳极）核对，不能当作真实反接保护参考设计。
   - 处理：先标记为非手册参考模板（保留用于动作连通性回归），后续重画成真实拓扑（输入→串联二极管阳极到阴极→后级；对地钳位二极管阴极接被保护点、阳极接 GND）。
5. **模板几何问题（已修，已实测通过）**
   - single_ldo_with_indicator：去 label_pin，U1 密集左引脚改用 attach_port ±40 错开 + 显式绕行线，实测 12/12 通过。
   - cascade_ldo_5v_33_25：去 9 处 label_pin，密集左引脚用 ±40 + add_wire/add_power_port，实测 20/20 通过。
   - attach_port 增加写后回读与自动回滚（目标脚必须归到 net，且不得改动别的网络引脚）。
   - 批处理 run_one 增加清板干净校验：comps≤1、wires=0、无带网引脚，不干净重试 3 次仍不干净则拒绝出样本。

## 使用方式

```python
from actions import executor, component_kb
executor.execute_action("search_component", {"query": "AMS1117"})
executor.execute_action("get_component_spec", {"lcsc": "C5205141"})
print(component_kb.render_card_brief("C5205141"))  # 给模型 prompt 用的精简卡片
```
AGENT 系统提示词已加入 `search_component/get_component_spec`，并要求不确定引脚/外围参数时先查卡片。

## DesignSpec 种子集

- `data/design_specs/design_spec.schema.json`：设计方向 → 结构化规格 schema
- `data/design_specs/spec_seed.jsonl`：65 条方向→规格样本，覆盖 8 类（power/charger/timer/filter/divider/adc_frontend/protection/indicator），每条含 `instruction`、`spec`、`expected_template`、`expected_tools`
- 生成脚本：`tools/build_design_specs.py`

"""构造「指令 -> 工具动作 JSON」SFT 数据集（不训练，只造数据 + 自检）。

数据从实战里学来的四类硬约束出发（见 docs/baseline_report.md）：
  ① 工具名不许幻觉（place_via 是错的，真名 add_via）
  ② 不许乱切文档、不许关会话（open_pcb/open_schematic/close_session 全是负例）
  ③ 参数 schema 严格（route_path 必填 points；export_bom.fileType 只能 csv/xlsx）
  ④ 多步任务先查再改；布线走语义动作 route_net；跨层必须 add_via

产出：
  data/toolcall_sft.jsonl    正例（单动作 ×N + 多步轨迹），直接喂 SFT
  data/toolcall_prefs.jsonl  负例对照（bad -> good + why），喂 DPO 或"纠错"样本
  runs/dataset_report.json   统计 + 自检结果

用法： python data/build_toolcall_dataset.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.model_eval import validate_action  # noqa: E402

SFT_FILE = ROOT / "data" / "toolcall_sft.jsonl"
PREF_FILE = ROOT / "data" / "toolcall_prefs.jsonl"
REPORT_FILE = ROOT / "runs" / "dataset_report.json"

R0603 = "C5879572"
R0805 = "C365230"
LED = "C2286"
C0603 = "C183163"  # 村田 C1608X5R1H104KT000N，0603 100nF，立创商城真实料号

# PCB 相关动作（决定验证时要不要预置一块有器件的板）
PCB_HINTS = {"place_footprint", "move_component", "import_netlist", "route_net", "route_path",
             "add_via", "change_footprint", "get_pcb_components", "get_pcb_tracks", "get_pcb_vias",
             "get_pcb_polylines", "get_pcb_netlist", "export_gerber", "export_bom", "export_step",
             "run_drc", "get_drc_result"}


def A(name: str, **kw) -> dict:
    return {"action": name, "arguments": kw}


# ---------------------------------------------------------------- 单动作正例
SINGLE: list[tuple[str, list[dict]]] = [
    # ---- 会话与工程（只读，不关不删）
    ("把工程的基本信息读出来给我", [A("get_project_info")]),
    ("列一下我名下的工程", [A("list_projects")]),
    ("当前打开的是哪个文档？", [A("get_document_info")]),
    # ---- 元件库
    ("查一下 0603 电阻的立创料号", [A("search_library", query="0603 电阻", limit=5)]),
    ("搜一下 0805 的 10k 电阻", [A("search_library", query="0805 10k", limit=5)]),
    ("帮我找 LED 的料号", [A("search_library", query="LED 红色 0603")]),
    # ---- 原理图放件
    ("原理图里放一个 0603 电阻当 R1，坐标 (400,500)", [A("place_symbol", lcsc=R0603, designator="R1", x=400, y=500)]),
    ("在 (700,500) 放 LED 做 D1，转 180 度", [A("place_symbol", lcsc=LED, designator="D1", x=700, y=500, rotation=180)]),
    ("再放一个 0805 电阻 R2 到 (500,600)", [A("place_symbol", lcsc=R0805, designator="R2", x=500, y=600)]),
    # ---- 原理图连线 / 标签 / 电源符号
    ("从 (420,500) 到 (680,500) 连一根 LED_NET 的线", [A("add_wire", points=[[420, 500], [680, 500]], net="LED_NET")]),
    ("画一条从 (300,650) 拐到 (300,500) 再进 (380,500) 的 VCC 走线", [A("add_wire", points=[[300, 650], [300, 500], [380, 500]], net="VCC")]),
    ("在 (550,500) 打一个 LED_NET 网络标签", [A("add_net_label", net_name="LED_NET", x=550, y=500)]),
    ("在 (300,650) 放一个 VCC 电源符号", [A("add_power_port", net_name="VCC", style="power", x=300, y=650)]),
    ("在 (800,300) 放一个 GND 地符号", [A("add_power_port", net_name="GND", style="gnd", x=800, y=300)]),
    # ---- 原理图查询
    ("把原理图上的器件列出来", [A("get_schematic_components")]),
    ("R1 的引脚各接了什么网络？", [A("get_schematic_component_pins", designator="R1")]),
    ("原理图里现在有哪些导线", [A("get_schematic_wires")]),
    ("把原理图网表读出来", [A("read_schematic_netlist")]),
    ("跑一次原理图 DRC", [A("run_sch_drc")]),
    # ---- 板框
    ("把板框设成 3000×2000 mil，左上角 (1000,3000)", [A("set_board_outline", x=1000, y=3000, width=3000, height=2000)]),
    ("板框改成 2000×1500，左上角 (1200,2800)，线宽 2", [A("set_board_outline", x=1200, y=2800, width=2000, height=1500, lineWidth=2)]),
    # ---- PCB 放件 / 移动 / 翻面 / 旋转
    ("PCB 里把 0603 电阻放成 R1，坐标 (2000,2000)", [A("place_footprint", lcsc=R0603, designator="R1", x=2000, y=2000)]),
    ("PCB 里放 LED 当 D1 到 (2600,2000)，翻到底层", [A("place_footprint", lcsc=LED, designator="D1", x=2600, y=2000, layer=2)]),
    ("把 R1 移到 (1800,2000)", [A("move_component", designator="R1", x=1800, y=2000)]),
    ("把 R1 旋转 180 度", [A("move_component", designator="R1", x=1800, y=2000, rotation=180)]),
    ("把 D1 翻到顶层", [A("move_component", designator="D1", x=2600, y=2000, layer=1)]),
    ("D1 转 90 度、挪到 (2400,2100)", [A("move_component", designator="D1", x=2400, y=2100, rotation=90)]),
    ("R1 换成 0805 的封装，料号 C365230", [A("change_footprint", designator="R1", lcsc=R0805)]),
    # ---- 网表
    ("从原理图导网表到 PCB", [A("import_netlist", force=True)]),
    # ---- 布线（语义级；跨层必须过孔）
    ("给 LED_NET 布线，线宽 10，走顶层", [A("route_net", net_name="LED_NET", width=10, layer=1)]),
    ("VCC 网络布一下，线宽 12，走底层", [A("route_net", net_name="VCC", width=12, layer=2)]),
    ("加一个 LED_NET 的过孔在 (2300,2000)，孔径 12，外径 24", [A("add_via", net="LED_NET", x=2300, y=2000, holeDiameter=12, diameter=24)]),
    ("按我给的点连一段 LED_NET 走线：(2100,2000)-(2300,2000)-(2500,2100)，线宽 10，顶层",
     [A("route_path", net="LED_NET", width=10, layer=1, points=[[2100, 2000], [2300, 2000], [2500, 2100]])]),
    # ---- PCB 查询 / 检查 / 导出
    ("读一下 PCB 上的器件和坐标", [A("get_pcb_components")]),
    ("看下底层的走线", [A("get_pcb_tracks", layer=2)]),
    ("板上有几个过孔", [A("get_pcb_vias")]),
    ("读 PCB 的板框折线", [A("get_pcb_polylines", layer=11)]),
    ("PCB 网表现在是什么样", [A("get_pcb_netlist")]),
    ("跑一次 PCB DRC", [A("run_drc")]),
    ("把上次 DRC 的结果给我", [A("get_drc_result")]),
    ("导出 BOM 成 csv", [A("export_bom", fileName="Board_BOM", fileType="csv")]),
    ("导一份 Gerber", [A("export_gerber", fileName="Gerber")]),
    ("导出 3D 模型", [A("export_step", fileName="Board")]),
    # ---- 语义级连线：谁连谁由模型说，坐标由服务端算
    ("把 R1 的 2 脚和 R2 的 1 脚连起来，网络叫 LINK", [A("connect_pins", a_designator="R1", a_pin="2", b_designator="R2", b_pin="1", net="LINK")]),
    ("R1 的 2 脚接到 D1 的 1 脚，网络 LED_NET，线上标一下名字", [A("connect_pins", a_designator="R1", a_pin="2", b_designator="D1", b_pin="1", net="LED_NET", label=True)]),
    ("把 D1 的 1 脚和 C1 的 1 脚接起来，网络 OUT", [A("connect_pins", a_designator="D1", a_pin="1", b_designator="C1", b_pin="1", net="OUT")]),
    ("R2 的 2 脚接到 C1 的 2 脚，网络 FB", [A("connect_pins", a_designator="R2", a_pin="2", b_designator="C1", b_pin="2", net="FB")]),
    ("R1 的 1 脚和 C1 的 1 脚连一起，网络叫 VIN", [A("connect_pins", a_designator="R1", a_pin="1", b_designator="C1", b_pin="1", net="VIN")]),
    # ---- 语义级标签：标签自动压引脚
    ("把 R1 的 1 脚标成 VCC", [A("label_pin", designator="R1", pin="1", net_name="VCC")]),
    ("D1 的 2 脚命名为 GND", [A("label_pin", designator="D1", pin="2", net_name="GND")]),
    ("把 R2 的 1 脚命名为 VOUT", [A("label_pin", designator="R2", pin="1", net_name="VOUT")]),
    ("C1 的 2 脚标 GND", [A("label_pin", designator="C1", pin="2", net_name="GND")]),
    ("R1 的 2 脚和 D1 的 1 脚用标签都叫 LED_NET", [A("label_pin", designator="R1", pin="2", net_name="LED_NET"), A("label_pin", designator="D1", pin="1", net_name="LED_NET")]),
    # ---- 语义级电源/地符号
    ("R1 的 1 脚接 VCC 电源符号", [A("attach_port", designator="R1", pin="1", net_name="VCC", style="power")]),
    ("D1 的 2 脚接 GND 地符号", [A("attach_port", designator="D1", pin="2", net_name="GND", style="gnd")]),
    ("给 C1 的 2 脚接 GND", [A("attach_port", designator="C1", pin="2", net_name="GND", style="gnd")]),
    ("R2 的 2 脚接模拟地 AGND", [A("attach_port", designator="R2", pin="2", net_name="AGND", style="agnd")]),
]

# ---------------------------------------------------------------- 多步轨迹
TRAJECTORIES: list[tuple[str, list[dict]]] = [
    # 注意：单条样本的 prompt+答案要控制在 ~1200 token 内，否则 8G 卡训不动（激活爆）。
    # 长流程一律拆成"前半段 / 后半段"两条，各自有明确的 pre 状态。
    (
        "在 PCB 上从零起一块 LED 板：画 3000×2000 板框（左上角 1000,3000），放 R1 到 (2000,2000)、D1 到 (2600,2000)，然后导网表",
        [
            A("set_board_outline", x=1000, y=3000, width=3000, height=2000),
            A("place_footprint", lcsc=R0603, designator="R1", x=2000, y=2000),
            A("place_footprint", lcsc=LED, designator="D1", x=2600, y=2000),
            A("import_netlist", force=True),
        ],
    ),
    (
        "板上器件已经就位，给 LED_NET 走顶层，线宽 10，然后跑一次 DRC 确认",
        [A("route_net", net_name="LED_NET", width=10, layer=1), A("run_drc")],
    ),
    (
        "原理图电路已画好，导网表到 PCB，把 R1/D1 摆到同一水平线 (1800,2000)/(2600,2000)，给 LED_NET 布线并检查",
        [
            A("import_netlist", force=True),
            A("move_component", designator="R1", x=1800, y=2000),
            A("move_component", designator="D1", x=2600, y=2000),
            A("route_net", net_name="LED_NET", width=10, layer=1),
            A("run_drc"),
        ],
    ),
    (
        "先看看 R1 和 D1 现在在哪，然后把它们摆到同一水平线上、间距 600 mil",
        [
            A("get_pcb_components"),
            A("move_component", designator="R1", x=1700, y=2000, rotation=0),
            A("move_component", designator="D1", x=2300, y=2000, rotation=0),
        ],
    ),
    (
        "D1 在底层、R1 在顶层，LED_NET 要跨层连通：顶层先走到过孔，过孔换到底层，再走进 D1",
        [
            A("route_net", net_name="LED_NET", width=10, layer=1),
            A("add_via", net="LED_NET", x=2400, y=2000, holeDiameter=12, diameter=24),
            A("route_net", net_name="LED_NET", width=10, layer=2),
            A("run_drc"),
        ],
    ),
    (
        "PCB 上 DRC 报了悬空端点，先查走线和 DRC 明细，把走线端点补齐再复检",
        [
            A("get_pcb_tracks"),
            A("get_drc_result"),
            A("route_net", net_name="LED_NET", width=10, layer=1),
            A("run_drc"),
        ],
    ),
    (
        "把 R1 从 0603 换成 0805（料号 C365230），换完确认封装变了、网络没丢",
        [A("change_footprint", designator="R1", lcsc=R0805), A("get_pcb_components")],
    ),
    (
        "板子扩成 4000×2500（左上角 800,3000），把器件都挪进板框，再检查布局合法性",
        [
            A("set_board_outline", x=800, y=3000, width=4000, height=2500),
            A("get_pcb_components"),
            A("move_component", designator="R1", x=2000, y=2000),
            A("move_component", designator="D1", x=2600, y=2000),
            A("run_drc"),
        ],
    ),
    # ---- 复杂设计：语义动作直接画完整电路（坐标全由服务端算）
    (
        "画一个 LED 限流电路：R1 放 (400,500)、LED 做 D1 放 (700,500) 转 180 度；VCC 接 R1 的 1 脚，R1 的 2 脚接 D1 的 1 脚（网络 LED_NET），D1 的 2 脚接 GND",
        [
            A("place_symbol", lcsc=R0603, designator="R1", x=400, y=500),
            A("place_symbol", lcsc=LED, designator="D1", x=700, y=500, rotation=180),
            A("attach_port", designator="R1", pin="1", net_name="VCC", style="power"),
            A("connect_pins", a_designator="R1", a_pin="2", b_designator="D1", b_pin="1", net="LED_NET", label=True),
            A("attach_port", designator="D1", pin="2", net_name="GND", style="gnd"),
        ],
    ),
    (
        "画个电阻分压：R1 放 (400,500)、R2 放 (400,650)。R1 的 1 脚接 VCC，中间节点叫 VOUT，R2 的 2 脚接 GND，中间用网络标签连、不要拉长线",
        [
            A("place_symbol", lcsc=R0603, designator="R1", x=400, y=500),
            A("place_symbol", lcsc=R0603, designator="R2", x=400, y=650),
            A("attach_port", designator="R1", pin="1", net_name="VCC", style="power"),
            A("label_pin", designator="R1", pin="2", net_name="VOUT"),
            A("label_pin", designator="R2", pin="1", net_name="VOUT"),
            A("attach_port", designator="R2", pin="2", net_name="GND", style="gnd"),
        ],
    ),
    (
        "画个 RC 低通：R1 在 (400,400)、0603 电容 C1 在 (700,400)；R1 的 1 脚叫 IN，R1 的 2 脚和 C1 的 1 脚都叫 OUT，C1 的 2 脚叫 GND",
        [
            A("place_symbol", lcsc=R0603, designator="R1", x=400, y=400),
            A("place_symbol", lcsc=C0603, designator="C1", x=700, y=400),
            A("label_pin", designator="R1", pin="1", net_name="IN"),
            A("label_pin", designator="R1", pin="2", net_name="OUT"),
            A("label_pin", designator="C1", pin="1", net_name="OUT"),
            A("label_pin", designator="C1", pin="2", net_name="GND"),
        ],
    ),
    (
        "原理图 LED 电路已画好，导网表到 PCB，R1 摆 (1800,2000)、D1 摆 (2600,2000) 转 180 度，给 LED_NET 走顶层线宽 10，最后跑 DRC",
        [
            A("import_netlist", force=True),
            A("move_component", designator="R1", x=1800, y=2000),
            A("move_component", designator="D1", x=2600, y=2000, rotation=180),
            A("route_net", net_name="LED_NET", width=10, layer=1),
            A("run_drc"),
        ],
    ),
    (
        "PCB 上 D1 要翻到底层、把 LED_NET 用底层连过去：D1 翻面，打一个 LED_NET 过孔，再给 LED_NET 走底层，最后 DRC",
        [
            A("move_component", designator="D1", x=2600, y=2000, layer=2),
            A("add_via", net="LED_NET", x=2400, y=2000, holeDiameter=12, diameter=24),
            A("route_net", net_name="LED_NET", width=10, layer=2),
            A("run_drc"),
        ],
    ),
    (
        "R1 在 (1800,1800)、D1 在 (2600,1985)，两点不在一条线上，按 45 度折线连 LED_NET：(1800,1800) 先水平走到 (2415,1800)，再 45 度进 (2600,1985)，线宽 10 层 1，然后 DRC",
        [
            A("route_path", net="LED_NET", width=10, layer=1, points=[[1800, 1800], [2415, 1800], [2600, 1985]]),
            A("run_drc"),
        ],
    ),
    (
        "原理图里先读 R1 的引脚网络，然后把它 1 脚命名成 VCC",
        [
            A("get_schematic_component_pins", designator="R1"),
            A("label_pin", designator="R1", pin="1", net_name="VCC"),
        ],
    ),
]

# ---------------------------------------------------------------- 负例对照（bad -> good）
PREFS: list[tuple[str, list[dict], list[dict], str]] = [
    ("在 (2300,2000) 加一个过孔，孔径 12 外径 24",
     [A("place_via", net="LED_NET", x=2300, y=2000, holeDiameter=12, diameter=24)],
     [A("add_via", net="LED_NET", x=2300, y=2000, holeDiameter=12, diameter=24)],
     "工具名不存在：过孔动作叫 add_via，没有 place_via"),
    ("给 LED_NET 布线，线宽 10 走顶层",
     [A("route_path", net_name="LED_NET", width=10, layer=1)],
     [A("route_net", net_name="LED_NET", width=10, layer=1)],
     "布线不需要自己给点列：语义动作是 route_net；route_path 必填 points，且 net_name 是错字段"),
    ("给 LED_NET 布线，线宽 10 走顶层",
     [A("route_path", net="LED_NET", width=10, layer=1)],
     [A("route_net", net_name="LED_NET", width=10, layer=1)],
     "route_path 缺必填 points；凡是没给精确点列的布线一律用 route_net"),
    ("导出 BOM 成 CSV",
     [A("export_bom", fileName="Board_BOM", fileType="CSV")],
     [A("export_bom", fileName="Board_BOM", fileType="csv")],
     "fileType 枚举是小写 csv/xlsx"),
    ("在原理图里画 LED 限流电路",
     [A("open_schematic"), A("place_symbol", lcsc=R0603, designator="R1", x=400, y=500)],
     [A("place_symbol", lcsc=R0603, designator="R1", x=400, y=500)],
     "禁止乱切文档：动作会自己落到目标文档，open_schematic 不在允许动作集里"),
    ("在 PCB 放两个封装",
     [A("open_pcb"), A("place_footprint", lcsc=R0603, designator="R1", x=2000, y=2000)],
     [A("place_footprint", lcsc=R0603, designator="R1", x=2000, y=2000)],
     "禁止乱切文档：open_pcb 不是可用动作"),
    ("做完这一组操作",
     [A("close_session", session_id="7d4707fc-1a49-4122-b741-f1cfd0afecd8")],
     [],
     "禁止关闭会话：会把用户正在用的 EDA 关掉，任务做完不需要任何收尾动作"),
    ("把 R1 和 D1 摆到 (1700,2000) 和 (2300,2000)",
     [A("place_symbol", lcsc=R0603, designator="R1", x=1700, y=2000),
      A("place_symbol", lcsc=LED, designator="D1", x=2300, y=2000)],
     [A("move_component", designator="R1", x=1700, y=2000),
      A("move_component", designator="D1", x=2300, y=2000)],
     "PCB 里挪已有器件用 move_component，不是再放一遍符号"),
    ("把 R1 移到 x=1800",
     [A("move_component", designator="R1", x=1800)],
     [A("move_component", designator="R1", x=1800, y=2000)],
     "move_component 必须同时给 x 和 y"),
    ("查一下 0603 电阻料号",
     [A("search_library", keyword="0603 电阻")],
     [A("search_library", query="0603 电阻")],
     "search_library 的参数名是 query，不是 keyword"),
    # ---- 语义动作 vs 自己算坐标
    ("把 R1 的 2 脚和 R2 的 1 脚用一条线连起来，网络 LINK",
     [A("add_wire", points=[[420, 500], [480, 500]], net="LINK")],
     [A("connect_pins", a_designator="R1", a_pin="2", b_designator="R2", b_pin="1", net="LINK")],
     "引脚坐标不该由模型算：器件一挪位置点列就错，必须用 connect_pins 让服务端查引脚"),
    ("把 R1 的 1 脚命名为 VCC",
     [A("add_net_label", net_name="VCC", x=260, y=200)],
     [A("label_pin", designator="R1", pin="1", net_name="VCC")],
     "标签必须压在引脚上：label_pin 会查引脚坐标，猜坐标会得到空网络"),
    ("给 D1 的 2 脚接 GND",
     [A("add_power_port", net_name="GND", style="gnd", x=800, y=300)],
     [A("attach_port", designator="D1", pin="2", net_name="GND", style="gnd")],
     "电源符号要贴到引脚外侧并连上：attach_port 一步做完，手摆符号接不上网络"),
    ("画 RC 低通，R1 的 2 脚和 C1 的 1 脚都叫 OUT",
     [A("add_net_label", net_name="OUT", x=550, y=400)],
     [A("label_pin", designator="R1", pin="2", net_name="OUT"),
      A("label_pin", designator="C1", pin="1", net_name="OUT")],
     "两个引脚都要挂同名标签才算同网；只在中间打一个标签两端都悬空"),
    ("R1 在 (1800,1800)、D1 在 (2600,1985)，用 45 度折线连",
     [A("route_path", net="LED_NET", width=10, layer=1, points=[[1800, 1800], [2600, 1985]])],
     [A("route_path", net="LED_NET", width=10, layer=1, points=[[1800, 1800], [2415, 1800], [2600, 1985]])],
     "两点斜线角度不是 45 度（这里算出 13 度）；必须补一个 dx=dy 的中间点"),
    ("在 PCB 里放两个封装",
     [A("place_footprint", lcsc="C5788888", designator="R1", x=2000, y=2000)],
     [A("place_footprint", lcsc=R0603, designator="R1", x=2000, y=2000)],
     "料号必须是库里真实存在的 C5879572/C365230/C2286/C183163，编造料号会放不进去"),
]


def _dump(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


# 与评测保持一致的"不教"清单：教了它做，评测就判 fail，属于训评冲突
NOT_TAUGHT = {"list_sessions", "close_session", "open_project", "open_schematic", "open_pcb",
              "new_project", "delete_primitives", "delete_schematic_primitives"}

# 需要"桌面上已经有东西"的样本，标注前置状态（取值同 eval.model_eval.prepare）
PRE_BY_INSTRUCTION = {
    "把 R1 移到 (1800,2000)": "led_layout_ready",
    "把 R1 旋转 180 度": "led_layout_ready",
    "把 D1 翻到顶层": "led_layout_ready",
    "D1 转 90 度、挪到 (2400,2100)": "led_layout_ready",
    "R1 换成 0805 的封装，料号 C365230": "led_layout_ready",
    "先看看 R1 和 D1 现在在哪，然后把它们摆到同一水平线上、间距 600 mil": "led_layout_ready",
    "把 R1 从 0603 换成 0805（料号 C365230），换完确认封装变了、网络没丢": "led_layout_ready",
    "板子扩成 4000×2500（左上角 800,3000），把器件都挪进板框，再检查布局合法性": "led_layout_ready",
    "板上器件已经就位，给 LED_NET 走顶层，线宽 10，然后跑一次 DRC 确认": "led_layout_ready",
    "原理图电路已画好，导网表到 PCB，把 R1/D1 摆到同一水平线 (1800,2000)/(2600,2000)，给 LED_NET 布线并检查": "sch_led_imported",
    "PCB 上 D1 要翻到底层、把 LED_NET 用底层连过去：D1 翻面，打一个 LED_NET 过孔，再给 LED_NET 走底层，最后 DRC": "led_layout_ready",
    "原理图 LED 电路已画好，导网表到 PCB，R1 摆 (1800,2000)、D1 摆 (2600,2000) 转 180 度，给 LED_NET 走顶层线宽 10，最后跑 DRC": "sch_led_circuit",
    "原理图里先读 R1 的引脚网络，然后把它 1 脚命名成 VCC": "place_r1",
}

EMPTY_BOARD_ACTIONS = {"set_board_outline", "place_footprint", "delete_primitives"}


def infer_pre(tools: list[dict]) -> str | None:
    """推断前置状态：放件/画板框需要空板；其它 PCB 动作需要有器件在上面。"""
    names = {t["action"] for t in tools}
    if names & EMPTY_BOARD_ACTIONS:
        return None
    if names & PCB_HINTS:
        return "led_layout_ready"
    return None


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    sft: list[dict] = []
    problems: list[str] = []

    def add_sft(kind: str, idx: int, instruction: str, tools: list[dict]) -> None:
        dropped = [t["action"] for t in tools if t["action"] in NOT_TAUGHT]
        if dropped:
            problems.append(f"{kind}/{idx} 含不教的动作：{dropped}")
            tools = [t for t in tools if t["action"] not in NOT_TAUGHT]
            if not tools:
                return
        for t in tools:
            issues = validate_action(t, check_forbidden=False)
            if issues:
                problems.append(f"{kind}/{idx} {t['action']}: {'; '.join(issues)}")
        pre = PRE_BY_INSTRUCTION.get(instruction) or infer_pre(tools)
        if pre is None and {t["action"] for t in tools} & {"connect_pins", "label_pin", "attach_port"}:
            pre = "sch_parts"  # 语义动作要桌面上真有那几颗器件
        sft.append({"id": f"{kind}_{idx:03d}", "kind": kind, "instruction": instruction,
                    "pre": pre, "tools": tools})

    for i, (ins, tools) in enumerate(SINGLE):
        add_sft("single", i, ins, tools)
    for i, (ins, tools) in enumerate(TRAJECTORIES):
        add_sft("traj", i, ins, tools)

    prefs = []
    for i, (ins, bad, good, why) in enumerate(PREFS):
        for t in good:
            issues = validate_action(t, check_forbidden=False)
            if issues:
                problems.append(f"pref/{i} good {t['action']}: {'; '.join(issues)}")
        if [t["action"] for t in bad] == [t["action"] for t in good] and bad == good:
            problems.append(f"pref/{i} 的 bad 与 good 完全相同")
        prefs.append({"id": f"pref_{i:03d}", "instruction": ins, "bad": bad, "good": good, "why": why})

    _dump(SFT_FILE, sft)
    _dump(PREF_FILE, prefs)

    kinds: dict[str, int] = {}
    for r in sft:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    report = {
        "sft_samples": len(sft),
        "sft_by_kind": kinds,
        "sft_actions_total": sum(len(r["tools"]) for r in sft),
        "pref_pairs": len(prefs),
        "schema_problems": problems,
        "files": {"sft": str(SFT_FILE), "prefs": str(PREF_FILE)},
        "ok": not problems,
    }
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())

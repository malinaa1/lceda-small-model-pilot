"""一次性修补 design_h09.py 的坐标（PowerShell 不支持 heredoc，所以走文件）。"""
import pathlib

p = pathlib.Path("scratch/design_h09.py")
s = p.read_text(encoding="utf-8")
n = 0


def rep(a: str, b: str) -> None:
    global s, n
    if a not in s:
        print("MISS:", a.strip()[:70])
        return
    s = s.replace(a, b)
    n += 1


# 1) R5 / R6 / D2 换位：保护簇收拢到比较器附近，LBO 包围盒从 751 压到 ~440
rep('("R5", R100K, 660, 420, 0),\n    ("R6", R1K, 700, 400, 180),     # 转 180° → 1(720,400) 2(680,400)\n    ("D2", LED, 620, 400, 0),       # 1(640,400) 2(600,400)',
    '("R5", R100K, 680, 340, 0),     # 1(660,340)=LBO 2(700,340)=VBATS\n'
    '    ("R6", R1K, 560, 400, 0),       # 1(540,400)=VBATS 2(580,400)\n'
    '    ("D2", LED, 620, 400, 180),     # 转 180° → 1=A(600,400) 2=K(640,400)')
rep('("R5", "1"): (640, 420), ("R5", "2"): (680, 420),\n    ("R6", "1"): (720, 400), ("R6", "2"): (680, 400),\n    ("D2", "1"): (640, 400), ("D2", "2"): (600, 400),',
    '("R5", "1"): (660, 340), ("R5", "2"): (700, 340),\n'
    '    ("R6", "1"): (540, 400), ("R6", "2"): (580, 400),\n'
    '    ("D2", "1"): (600, 400), ("D2", "2"): (640, 400),')

# 2) F 段整段重写
a = s.index('    # ============ F. 比较器与过放保护 ============')
b = s.index('    # ============ G. 3.3V 输出与指示灯 ============')
new_f = '''    # ============ F. 比较器与过放保护 ============
    ("attach_port", {"designator": "U3", "pin": "8", "net_name": "VBATS", "style": "power", "offset": 40}),
    # 4 脚 GND：往左下走 x=730（x=740 是 LBO 主干）
    ("add_wire", {"net": "GND", "points": [[760, 520], [730, 520], [730, 510]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 730, "y": 510}),
    # LBO 主干：x=740 从 y=380 到 y=570 一条竖线
    ("add_wire", {"net": "LBO", "points": [[760, 570], [740, 570], [740, 380]]}),
    # 主干 → 低电红灯 K(640,400)。本体在 632~648，横线必须整条落在外侧
    ("add_wire", {"net": "LBO", "points": [[740, 400], [640, 400]]}),
    # 主干底端 → R5.1(660,340) 上拉
    ("add_wire", {"net": "LBO", "points": [[740, 380], [660, 380], [660, 340]]}),
    # 主干 → R4.1(860,470) 迟滞回授：x=860 与 R4 本体（866~894）留 6 单位
    ("add_wire", {"net": "LBO", "points": [[740, 440], [860, 440], [860, 470]]}),
    # 继续 → EN(3)：绕 LDO 下方从 y=520 进（x=970 避开 R3 本体 926~954）
    ("add_wire", {"net": "LBO", "points": [[860, 440], [970, 440], [970, 520], [1015, 520], [1015, 540]]}),
    # 红灯串：R6.2(580,400) → D2.1 A(600,400)
    ("add_wire", {"net": "LEDR_A", "points": [[580, 400], [600, 400]]}),
    ("attach_port", {"designator": "R6", "pin": "1", "net_name": "VBATS", "style": "power", "offset": 40}),
    # R5.2 的 VBATS 往上出（往右会正对 LBO 主干底端，直接短路）
    ("add_wire", {"net": "VBATS", "points": [[700, 340], [700, 300]]}),
    ("add_power_port", {"net_name": "VBATS", "style": "power", "x": 700, "y": 300}),

'''
s = s[:a] + new_f + s[b:]
n += 1

# 3) R2 的 VBATS 不能落在 C2 的 GND 符号上
rep('    ("attach_port", {"designator": "R2", "pin": "1", "net_name": "VBATS", "style": "power", "offset": 80}),',
    '    # R2.1 的 VBATS 走 x=980 上、y=690 左，避开 C2 的 GND 符号(950,740)\n'
    '    ("add_wire", {"net": "VBATS", "points": [[980, 660], [980, 690], [940, 690]]}),\n'
    '    ("add_power_port", {"net_name": "VBATS", "style": "power", "x": 940, "y": 690}),')

# 4) TAP 主干让到 y=640（y=620 会穿过 U2.1 的 VBATS 符号脚）
rep('("add_wire", {"net": "TAP", "points": [[1020, 660], [1020, 620], [920, 620], [920, 560]]}),',
    '("add_wire", {"net": "TAP", "points": [[1020, 660], [1020, 640], [920, 640], [920, 560]]}),')

# 5) C2 挪到 (1010,700)；C3 的 GND 改走本体上方
rep('("C2", C1U, 920, 700, 0),       # 1(900,700) 2(940,700)',
    '("C2", C1U, 1010, 700, 0),      # 1(990,700) 2(1030,700)')
rep('("C2", "1"): (900, 700), ("C2", "2"): (940, 700),',
    '("C2", "1"): (990, 700), ("C2", "2"): (1030, 700),')
rep('    ("attach_port", {"designator": "C3", "pin": "1", "net_name": "GND", "style": "gnd"}),',
    '    ("add_wire", {"net": "GND", "points": [[1060, 700], [1060, 660]]}),\n'
    '    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 1060, "y": 660}),')

p.write_text(s, encoding="utf-8")
print("patched steps:", n)

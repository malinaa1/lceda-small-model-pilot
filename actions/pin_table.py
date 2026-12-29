"""确定性引脚几何表：按 LCSC 料号 + 器件旋转角，离线算出每个引脚端点坐标。

为什么需要它
------------
嘉立创EDA 的 `eda.sch_SourcePin.getGeometry` 在工程从云端重载后、以及部分会话里会直接抛
`INTERNAL_ERROR: Maximum call stack size exceeded`（实测 2026-12-29：连「本会话刚摆放」的
器件也一样崩，说明是文档/桥接层面的问题，不是我们传参错）。一旦它崩，
`get_schematic_component_pins` 只会静默返回 `pins: []`，所有依赖引脚的布线动作全部瘫痪，
而且**最阴险的是几何自检会变成"0 处冲突"的空探**。

所以这里用「实测脚位表 + 器件锚点/旋转」离线重建引脚坐标：
数据来源是 scratch/probe_*.py 打印的真实 getGeometry 结果与各设计脚本的实布验证，
每一条都对应一块真板（H05~H09）的网表 PASS。这不是猜测，是固化下来的实测值。

坐标约定：与 EDA 原理图画布一致（y 向上为正），偏移量相对器件锚点 (x, y)。
旋转只支持 0 / 180（H05~H09 全部板只用到这两个角度）；90/270 与镜像留空，
调用方拿到 None 时应回退到 API 或报错，绝不瞎猜。
"""

from __future__ import annotations

# 料号 -> {引脚号: (dx, dy)}，rotation = 0 时的实测偏移
PART_PINS: dict[str, dict[str, tuple[int, int]]] = {
    # ---- 电阻 0603（1 左 2 右）----
    "C5879572": {"1": (-20, 0), "2": (20, 0)},   # 10k
    "C269704": {"1": (-20, 0), "2": (20, 0)},    # 1k
    "C375512": {"1": (-20, 0), "2": (20, 0)},    # 47k 1%
    "C116674": {"1": (-20, 0), "2": (20, 0)},    # 100k 1%
    "C25993": {"1": (-20, 0), "2": (20, 0)},     # 2.4k 5%
    # ---- 电容 ----
    "C2762597": {"1": (-20, 0), "2": (20, 0)},   # 1uF 横放
    "C183163": {"1": (0, -20), "2": (0, 20)},    # 100nF 竖放
    # ---- LED C2286：1=A 在右、2=K 在左（rot180 会把 A/K 对调）----
    "C2286": {"1": (20, 0), "2": (-20, 0)},
    # ---- Type-C 16P C2997434 ----
    # 左列 x-50：A1B12(y+60) / A4B9(y+50) / B4A9(y-40) / B1A12(y-50)
    # 右列 x+40：壳脚 1(y-50) / 2(y-40) / 3(y+50) / 4(y+60)
    "C2997434": {
        "A1B12": (-50, 60), "A4B9": (-50, 50), "B4A9": (-50, -40), "B1A12": (-50, -50),
        "1": (40, -50), "2": (40, -40), "3": (40, 50), "4": (40, 60),
    },
    # ---- TP4056 ESOP-8 C17702041 ----
    "C17702041": {
        "1": (-45, 5), "2": (-45, -5), "3": (-45, -15), "4": (-45, 15),
        "5": (45, -15), "6": (45, -5), "7": (45, 5), "8": (45, 15),
        "9": (0, 35),   # EP 散热焊盘
    },
    # ---- RT9013-33GB C47773 ----
    "C47773": {"1": (-45, 20), "2": (-45, 0), "3": (-45, -20), "4": (45, -10), "5": (45, 10)},
    # ---- LM393 SOP-8 C504553（脚号非单调，实测）----
    "C504553": {
        "1": (-40, 30), "3": (-40, -10), "2": (-40, 0), "4": (-40, -20),
        "8": (40, 30), "7": (40, 20), "6": (40, -10), "5": (40, -20),
    },
    # ---- TL431 SOT-23-3 C2887585 ----
    "C2887585": {"1": (-55, 5), "2": (-55, -5), "3": (55, 0)},
    # ---- 18650 电池座 C6515397（1/3 正极，2/4 负极）----
    "C6515397": {"1": (-20, 10), "2": (20, 10), "3": (-20, -10), "4": (20, -10)},
    # ---- 拨动开关 SS-12D00-G3 C22355741（2 号是公共端）----
    "C22355741": {"1": (-20, -30), "2": (0, -30), "3": (20, -30)},
    # ---- NE555 SOP-8 C504549 ----
    "C504549": {
        "4": (-60, -10), "3": (-60, 0), "2": (-60, 10), "1": (-60, 20),
        "8": (50, 20), "7": (50, 10), "6": (50, 0), "5": (50, -10),
    },
    # ---- 电位器 RM065-104 C5205024（抽头在 2 号脚）----
    "C5205024": {"1": (-30, 0), "2": (0, -30), "3": (30, 0)},
}

# 引脚侧向：取 dx 的符号；dx=0 时取 dy 的符号（bottom / top）
def side_of(offset: tuple[int, int]) -> str:
    dx, dy = offset
    if dx < 0:
        return "left"
    if dx > 0:
        return "right"
    return "bottom" if dy < 0 else "top"


def transform(offset: tuple[int, int], rotation: int, mirror: bool = False) -> tuple[int, int] | None:
    """把 rotation=0 的偏移换算到实际朝向。只支持 0/180（无镜像）。"""
    dx, dy = offset
    if mirror:
        return None
    rot = int(rotation or 0) % 360
    if rot == 0:
        return dx, dy
    if rot == 180:
        return -dx, -dy
    return None


def has_part(lcsc: str) -> bool:
    return (lcsc or "").strip().upper() in PART_PINS


def pins_of(lcsc: str, x: int, y: int, rotation: int = 0, mirror: bool = False) -> list[dict] | None:
    """返回该器件的全部引脚 [{pinNumber, x, y, side}]；角度不支持时返回 None。

    side 必须按**旋转后的实际朝向**判定：rot180 会把左引脚变成右引脚，
    否则 attach_port 会朝反方向引线、直接穿过旁边器件的引脚（H09 v5 就死在这一点）。
    """
    table = PART_PINS.get((lcsc or "").strip().upper())
    if not table:
        return None
    out: list[dict] = []
    for num, off in table.items():
        d = transform(off, rotation, mirror)
        if d is None:
            return None
        out.append({"pinNumber": num, "x": int(x) + d[0], "y": int(y) + d[1], "side": side_of(d)})
    return out


def pin_xy(lcsc: str, x: int, y: int, rotation: int, pin_number: str, mirror: bool = False) -> dict | None:
    """返回单个引脚的 {x, y, side}；查不到或角度不支持返回 None。side 取旋转后的实际朝向。"""
    table = PART_PINS.get((lcsc or "").strip().upper())
    if not table:
        return None
    off = table.get(str(pin_number))
    if off is None:
        return None
    d = transform(off, rotation, mirror)
    if d is None:
        return None
    return {"x": int(x) + d[0], "y": int(y) + d[1], "side": side_of(d)}


if __name__ == "__main__":  # 自检：H09 的期望脚位必须能算出来
    checks = [
        ("C2997434", 170, 610, 0, "A4B9", (120, 660)),
        ("C2997434", 170, 610, 0, "1", (210, 560)),
        ("C2997434", 170, 610, 0, "4", (210, 670)),
        ("C17702041", 420, 620, 0, "9", (420, 655)),
        ("C17702041", 420, 620, 0, "7", (465, 625)),
        ("C504553", 800, 540, 0, "1", (760, 570)),
        ("C504553", 800, 540, 0, "4", (760, 520)),
        ("C2887585", 800, 700, 0, "1", (745, 705)),
        ("C6515397", 430, 470, 0, "1", (410, 480)),
        ("C22355741", 600, 470, 0, "2", (600, 440)),
        ("C2286", 620, 400, 180, "1", (600, 400)),
        ("C2286", 620, 400, 180, "2", (640, 400)),
        ("C2286", 490, 730, 0, "1", (510, 730)),
        ("C47773", 1060, 560, 0, "5", (1105, 570)),
        ("C183163", 1040, 450, 0, "1", (1040, 430)),
    ]
    ok = True
    for lcsc, x, y, rot, pin, want in checks:
        got = pin_xy(lcsc, x, y, rot, pin)
        good = got and (got["x"], got["y"]) == want
        ok &= bool(good)
        print(f"{'OK ' if good else 'BAD'} {lcsc}.{pin} @({x},{y},rot{rot}) -> {got} want {want}")
    print("ALL OK" if ok else "FAILED")

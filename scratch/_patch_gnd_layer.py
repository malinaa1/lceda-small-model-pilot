"""给 route.py 加"GND 优先走底层"，其余网络仍优先顶层。"""
import io

p = r"D:\MOD\LCEDA-PILOT\pcb\route.py"
t = io.open(p, encoding="utf-8").read()

old_pref = 'LAYER_PREF = {1: 0.0, 2: 0.6}  # 轻微偏好顶层（元件面），让底铜留给跳线'
new_pref = old_pref + """

CUR_NET = ""                     # 当前正在布的网络名（run_route 每换一个网就更新）
GND_LAYER = {1: 0.8, 2: 0.0}     # GND 反过来偏好底层：底层是地平面，顶层让给信号
"""
if "GND_LAYER" not in t:
    t = t.replace(old_pref, new_pref, 1)

old_cost = "            nd = d + pen + LAYER_PREF[L] * 0.05"
new_cost = ('            nd = d + pen + '
            '(GND_LAYER[L] if CUR_NET == "GND" else LAYER_PREF[L]) * 0.05')
if "GND_LAYER[L] if CUR_NET" not in t:
    assert old_cost in t
    t = t.replace(old_cost, new_cost, 1)

old_loop = "    for net in sorted(pads_by_net, key=prio):"
new_loop = ("    global CUR_NET\n"
            "    for net in sorted(pads_by_net, key=prio):\n"
            "        CUR_NET = net")
if "global CUR_NET" not in t:
    assert old_loop in t
    t = t.replace(old_loop, new_loop, 1)

io.open(p, "w", encoding="utf-8").write(t)
print("patched:", "GND_LAYER[L] if CUR_NET" in t, "| global:", "global CUR_NET" in t)

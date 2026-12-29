"""确定性几何内核单测：把本轮踩坑的真实坐标全部固化成回归用例。

跑法：python actions/tests_geometry.py
不依赖 EDA、不加载模型、不占显存，毫秒级。
"""

import sys

sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
from actions import geometry as g  # noqa: E402

fails: list[str] = []
total = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global total
    total += 1
    if not cond:
        fails.append(f"{name} {detail}")


# ---- 1. 外侧引出：引脚必须沿自己的朝向走，不能穿过器件本体
check("lead_left", g.lead_point({"x": 540, "y": 460, "side": "left"}) == [510, 460])
check("lead_right", g.lead_point({"x": 580, "y": 460, "side": "right"}) == [610, 460])
check("lead_top", g.lead_point({"x": 760, "y": 480, "side": "top"}) == [760, 510])
check("lead_bottom", g.lead_point({"x": 760, "y": 520, "side": "bottom"}) == [760, 490])
check("lead_noside", g.lead_point({"x": 1, "y": 2}) == [1, 2])

# ---- 2. 回归：R3.1(540,460,left) -> R2.1(400,620,left)
# 历史 bug A：中点拐弯 x=470 从右侧进左引脚，压过 R2.2(440,620)
# 历史 bug B：竖直段取中点 x=440，正好等于 R2.2 的坐标
a = {"x": 540, "y": 460, "side": "left"}
b = {"x": 400, "y": 620, "side": "left"}
p = g.ortho_path(a, b)
check("regress_path_starts_at_pin", p[0] == [540, 460])
check("regress_path_ends_at_pin", p[-1] == [400, 620])
xs = [pt[0] for pt in p]
check("regress_no_vertical_at_440", 440 not in xs, f"实际 x 序列={xs}")
check("regress_enter_from_left", p[-2][0] < 400, f"倒数第二点={p[-2]}")
check(
    "regress_no_conflict_with_r2_2",
    g.path_conflict(p, [(440, 620, "R2.2")], [], {"R3.1", "R2.1"}) is None,
    str(g.path_conflict(p, [(440, 620, "R2.2")], [], {"R3.1", "R2.1"})),
)

# ---- 3. 相交判定
check("seg_cross", g.seg_intersect((0, 0), (100, 0), (50, -50), (50, 50)))
check("seg_t_touch", g.seg_intersect((0, 0), (100, 0), (50, 0), (50, 50)))
check("seg_collinear", g.seg_intersect((0, 0), (100, 0), (40, 0), (60, 0)))
check("seg_parallel_apart", not g.seg_intersect((0, 0), (100, 0), (0, 10), (100, 10)))
check("seg_endpoint_touch", g.seg_intersect((0, 0), (100, 0), (100, 0), (100, 50)))

# ---- 4. 点在段上
check("pt_on_seg_mid", g.point_on_segment(50, 0, (0, 0), (100, 0)))
check("pt_off_seg_mid", not g.point_on_segment(50, 5, (0, 0), (100, 0)))
check("pt_beyond_seg", not g.point_on_segment(150, 0, (0, 0), (100, 0)))

# ---- 5. 路径冲突判定：与已有导线共线（L2_02 STEP 07/09 的真实场景）
# R1.1 已经有一条往左的水平线 (240,460)->(280,460)，再拉线到 R1.1 必然重叠
bad = [[980, 460], [950, 460], [250, 460], [280, 460]]
why = g.path_conflict(bad, [], [((240, 460), (280, 460))], {"D1.1", "R1.1"})
check("collinear_with_existing_blocked", why is not None, "共线应与已有导线冲突")

# ---- 6. 候选路径能给出至少一条干净解
cand, rejected = g.first_clean_path(a, b, [(440, 620, "R2.2")], [((440, 620), (480, 620))], {"R3.1", "R2.1"})
check("candidate_found", cand is not None, f"被拒={rejected}")

# ---- 7. 无可走路径时诚实返回 None（不许假装成功）
none_path, rej = g.first_clean_path(
    {"x": 100, "y": 100, "side": "left"},
    {"x": 300, "y": 100, "side": "left"},
    [(200, 100, "X.1")],
    [((0, 0), (400, 0)), ((0, 200), (400, 200)), ((0, 50), (400, 50)), ((0, 150), (400, 150))],
    {"A.1", "B.1"},
)
check("honest_none", none_path is None and len(rej) > 0, f"rejected={len(rej)}")

# ---- 8. 器件本体避障（L2_07 反接保护的真实场景）
# D1.2 在 (240,460)、D2.2 在 (380,460)，两者都在右侧，直连会横穿 D2 本体 (346..374, 452..468)
d2_body = ("D2", (346.0, 452.0, 374.0, 468.0))
why_body = g.path_conflict(
    [[240, 460], [270, 460], [300, 460], [410, 460], [380, 460]],
    [],
    [],
    {"D1.2", "D2.2"},
    [d2_body],
)
check("body_cross_blocked", why_body is not None, "直线穿过本体必须被拒")
check("body_cross_reason", why_body is not None and "本体" in why_body, f"实际={why_body}")

# 绕上方（y=550）应判干净
why_detour = g.path_conflict(
    [[240, 460], [270, 460], [270, 550], [410, 550], [410, 460], [380, 460]],
    [],
    [],
    {"D1.2", "D2.2"},
    [d2_body],
)
check("body_detour_clean", why_detour is None, f"绕行不该冲突：{why_detour}")

# 贴本体边界（y=468 正好是上边界）不算穿体
check("body_edge_ok", not g._seg_crosses_rect((270, 468), (410, 468), d2_body[1]), "贴边界不算穿体")

# 候选池必须真能选出绕行解，而不是全部被拒
cand2, rej2 = g.first_clean_path(
    {"x": 240, "y": 460, "side": "right"},
    {"x": 380, "y": 460, "side": "right"},
    [],
    [],
    {"D1.2", "D2.2"},
    [d2_body],
)
check("body_detour_found", cand2 is not None, f"被拒={rej2}")

# --- T 接（接入已有网络）与穿越的区分 ---
# 已有 VPROT 干线：(445,460)->(540,460)
trunk = [((445.0, 460.0), (540.0, 460.0))]
# C2.1 从下方引到干线中段：接入点 (510,460) 落在已有段内部，属于合法 T 接，必须放行
why_t = g.path_conflict(
    [[490, 560], [490, 530], [510, 530], [510, 460]],
    [],
    trunk,
    {"C2.1", "R1.1"},
)
check("t_join_mid_segment_ok", why_t is None, f"干线中段 T 接被误判为穿越：{why_t}")

# 反面：新线的中段横穿已有干线（两端都不在干线上），这是真短路，必须拒
why_cross = g.path_conflict(
    [[500, 560], [500, 420]],
    [],
    trunk,
    {"X.1", "X.2"},
)
check("cross_through_trunk_blocked", why_cross is not None, "横穿干线应判冲突")

# 端点之一落在干线端点上（最常见接法）也必须放行
why_end = g.path_conflict(
    [[445, 560], [445, 460]],
    [],
    trunk,
    {"C3.1", "D3.2"},
)
check("t_join_at_endpoint_ok", why_end is None, f"端点接入被误判：{why_end}")

print(f"用例 {total} 个，失败 {len(fails)} 个")
for f in fails:
    print("  FAIL", f)
print("RESULT:", "PASS" if not fails else "FAIL")
sys.exit(0 if not fails else 1)

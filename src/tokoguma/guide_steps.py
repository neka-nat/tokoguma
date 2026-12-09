"""Assembly guide content: the exploded-view scene and the text of every step.

Leg steps are drawn for a *left-type* module in its hip frame (x forward,
y outboard, z up); body steps in the body frame (x forward, y left, z up).
"""

from __future__ import annotations

import math

from build123d import Pos, Rot

from . import bom
from . import harness as hz
from . import layout as lay
from . import parts_body as pb
from . import parts_leg as pl
from . import vendor as v
from .assembly import LEGS, Pose, connector_ports, leg_children, placed_leg
from .geom import COL, TO_Y, box, cyl_x, cyl_y, frame, pol
from .guide import BLUE, NATURAL, ORANGE, RED, STEEL, Panel, Step, btn, cap, hex_key, hexb, nut, paint, pin, place, standoff, vadd, vmul, vsub, washer
from .kin import leg_points, stand_pose
from .params import P

b, lg, m, f, e = P.body, P.leg, P.m, P.f, P.el

R1 = (1400, 950)          # single-panel figure
R2 = (1000, 820)          # one of two panels
BENCH = Rot(-90, 0, 0)    # "on the bench": inboard side of the module up

TH, GA = stand_pose(280.0)
KP = leg_points(TH, GA, 1)
PSI = KP["psi"]
K = (KP["K"][0], 0.0, KP["K"][1])
C = (KP["C"][0], 0.0, KP["C"][1])
S = (KP["S"][0], 0.0, KP["S"][1])
U2 = (KP["u2"][0], 0.0, KP["u2"][1])          # knee -> foot
XR1 = lg.x_haa_flange(m)
XR0 = XR1 - lg.haa_ring_t
YO = lg.y_min_flange + m.out_h                # HFE output face
YK = lg.y_mout_flange - m.out_h               # KFE output face
L2 = 0.5 * b.length
HIP = (P.hip_x, b.hip_y, 0.0)                 # FL hip in the body frame


def at(p, y):
    return (p[0], y, p[2])


def ry(p, ang):
    """Rot(0, ang, 0) applied to a point."""
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    return (p[0] * c + p[2] * s, p[1], -p[0] * s + p[2] * c)


def mount_seats(which: str) -> list:
    out = []
    for k in range(m.mount_n):
        a, bb = pl._mount_xy(k)
        if which == "HAA":
            out.append(((XR0 + 1.9, a, bb), (1, 0, 0)))
        elif which == "HFE":
            out.append(((a, lg.y_pin_out - 1.9, bb), (0, -1, 0)))
        else:
            out.append(((-a, lg.y_pout0 + 1.9, bb), (0, 1, 0)))
    return out


def out_xz(kind: str) -> list:
    r = m.out_pcd / 2
    if kind == "screw":
        return [pol(r, -90.0 + m.out_hole_phase + 60.0 * k) for k in range(6)]
    return [pol(r, -90.0 + m.out_pin_phase + 120.0 * k) for k in range(3)]


def leg_bodies() -> dict:
    return leg_children(TH, GA, 1, 1)


def collar():
    return cyl_y(12.0, lg.thigh_y0 + 7.0, lg.y_thigh1 - 7.0) - cyl_y(8.2, lg.thigh_y0 + 6.0, lg.y_thigh1 - 6.0)


# ===========================================================================
# Overview figures
# ===========================================================================
def step_O1() -> Step:
    from .assembly import robot

    p = Panel(view=(1, 1.2, 0.8), res=R1, fill=0.78)
    p.show(robot(Pose.stand(280.0)))
    for name, (hx, hy) in P.hip_centres.items():          # label above the outer (KFE) motor of each leg
        sy = 1.0 if hy > 0 else -1.0
        p.text((hx, hy + sy * (lg.y_mout_flange + 22.0), 92.0), name)
    p.arrow((P.hip_x + 70, 0, 10), (P.hip_x + 185, 0, 10))
    p.text((P.hip_x + 245, 0, 10), "FRONT")
    return Step("O1", "完成状態と脚の呼称", [p], [], [])


def step_O2() -> Step:
    parts = bom.printed_parts()
    p = Panel(view=(0.25, -1, 1.25), res=(1400, 1000), fill=0.84)
    rows = [["tub_rear", "tub_front", "bulkhead", "lid_rear", "lid_front"],
            ["yoke_in_L", "yoke_in_R", "yoke_out", "deck", "cable_tray"],
            ["thigh", "shank_L", "shank_R", "crank", "seat_spacer"]]
    by = {q["name"]: q for q in parts}
    table, n = [], 0
    y = 0.0
    for row in rows:
        x = 0.0
        depth = max(by[name]["bbox"][1] for name in row)
        for name in row:
            q = by[name]
            n += 1
            sx, sy, sz = q["bbox"]
            p.kids.append(Pos(x + sx / 2, y - depth / 2, 0) * paint(q["shape"], ORANGE))
            p.call(n, (x + sx / 2, y - depth / 2, sz * 0.5), pref=(0.3, -1))
            table.append((n, f"`{name}`", q["qty"], f"{q['material']}、約 {q['mass_g']:.0f} g/個"))
            x += sx + 28
        y -= depth + 30
    return Step("O2", "造形部品一覧", [p], table, [])


# ===========================================================================
# A: leg module
# ===========================================================================
def step_A1(LB) -> Step:
    pa = Panel(view=(1, -1.15, 0.8), res=R2)
    pa.base(LB["yoke_in"])
    c = pa.add(LB["M_HAA"], off=(125, 0, 0), color=NATURAL)
    pa.call(1, (-25, 30, lg.roof_z + lg.roof_t)).call(2, c)
    pa.call("A", vadd(connector_ports(1)["HAA_A"][0], (125, 0, 0)), pref=(0.4, -1))
    pb_ = Panel(view=(-1, -1.15, 0.75), res=R2)
    pb_.base(LB["yoke_in"], LB["M_HAA"])
    ps = pb_.hw(btn(3, 10), mount_seats("HAA"), 45, tip=10)
    pb_.call(3, ps[4], qty=9)
    return Step(
        "A1", "HAA モータを yoke_in に取り付ける", [pa, pb_],
        [(1, "`yoke_in_L`(右型は `yoke_in_R`)", 1, "造形品"),
         (2, "RobStride RS02(HAA 用、CAN ID = 1)", 1, ""),
         ("A", "コネクタ(黄)", "", "**上下**を向く角度で入れる"),
         (3, "六角穴付ボタンボルト M3×10", 9, "1.0 N·m")],
        ["(a) モータの出力フランジを後ろ(R 板側)に向け、前方の開口からまっすぐ差し込む。固定側の段(Ø43)を R 板の穴にはめる。",
         "モータを回して、**ねじ穴 9 個が合い、かつコネクタ 2 個が真上と真下を向く**向きにする(この条件を満たす向きは 1 通りだけ)。",
         "(b) R 板の後ろ面から M3×10 ×9 で固定する。対角順に少しずつ締める。"],
        checks=["モータのフランジ面が R 板に隙間なく当たっている", "コネクタが上下を向いている"],
    )


def step_A2(LB) -> Step:
    pa = Panel(view=(1, -1.15, 0.8), res=R2)
    pa.base(LB["yoke_in"], LB["M_HAA"])
    c = pa.add(LB["M_HFE"], off=(0, -125, 0), color=NATURAL)
    pa.call(1, c)
    pa.call("A", vadd(connector_ports(1)["HFE_A"][0], (0, -125, 0)), pref=(0.3, -1))
    pb_ = Panel(view=(1, 1.15, 0.75), res=R2)
    pb_.base(LB["yoke_in"], LB["M_HAA"], LB["M_HFE"])
    ps = pb_.hw(btn(3, 10), mount_seats("HFE"), 45, tip=10)
    pb_.call(2, ps[3], qty=9)
    return Step(
        "A2", "HFE モータを yoke_in に取り付ける", [pa, pb_],
        [(1, "RobStride RS02(HFE 用、CAN ID = 2)", 1, ""),
         ("A", "コネクタ(黄)", "", "**上下**を向く角度で入れる"),
         (2, "六角穴付ボタンボルト M3×10", 9, "1.0 N·m")],
        ["(a) モータの出力フランジを外側(P_in 板側)に向け、内側の開いた面から差し込む。段(Ø43)を P_in 板の穴にはめる。コネクタは上下向き。",
         "(b) P_in 板の外面から M3×10 ×9 で固定する(頭は座ぐりに沈む)。"],
        checks=["HAA モータと HFE モータが接触していない(すき間 約 2.7 mm)", "P_in 外面からねじ頭が出ていない"],
    )


def step_A3(LB) -> Step:
    L = lg.l_thigh
    d, D, B = lg.knee_bearing
    pa = Panel(view=(1, -1.1, 0.5), res=R2, fill=0.66)
    pa.show(pl.thigh() & box(-40, 40, 40, 80, -L - 25, -L + 78), color=ORANGE)
    brg = TO_Y * v.bearing(d, D, B)
    pa.add(Pos(0, lg.y_thigh1 - B / 2, -L) * brg, off=(0, 42, 0), color=NATURAL, arrow=False)
    pa.add(collar().moved(Pos(0, 0, -L)), off=(0, -26, 0), color=RED, arrow=False)
    pa.add(Pos(0, lg.thigh_y0 + B / 2, -L) * brg, off=(0, -55, 0), color=NATURAL, arrow=False)
    pa.line((0, lg.thigh_y0 - 62, -L), (0, lg.y_thigh1 + 50, -L))
    pa.call(1, (0, lg.y_thigh1 + 42 - B / 2, -L + D / 2 - 2)).call(2, (0, lg.thigh_y0 + 4 - 26, -L + 5))
    pa.call(3, (0, lg.thigh_y0 - 55, -L + D / 2 - 2)).call(4, (8, lg.thigh_y0, -L + 55))

    pb_ = Panel(view=(1, 0.42, 0.5), res=R2, fill=0.8)
    pb_.base(LB["yoke_in"], LB["M_HAA"], LB["M_HFE"])
    off = (0, 72, 0)
    c = pb_.add(LB["thigh"], off=off, ref=ry((0, lg.thigh_y0 + 9, -60), TH))
    pb_.add(LB["knee_brg_1"], off=off, color=NATURAL, arrow=False)
    pb_.add(LB["knee_brg_2"], off=off, color=NATURAL, arrow=False)
    pp = pb_.hw(pin(4, 10), [(ry((x, YO + 5, z), TH), (0, -1, 0)) for x, z in out_xz("pin")], 28)
    ps = pb_.hw(cap(4, 16, True), [(ry((x, YO + lg.hub_under_head, z), TH), (0, -1, 0)) for x, z in out_xz("screw")], 132, tip=16)
    pb_.call(5, pp[1], qty=3, pref=(-0.2, -1)).call(4, vadd(ry((0, lg.thigh_y0 + 9, -110), TH), off), pref=(1, 0.4)).call(6, ps[1], qty=6, pref=(0.3, -1))
    return Step(
        "A3", "大腿(thigh)を HFE 出力フランジに取り付ける", [pa, pb_],
        [(1, "深溝玉軸受 608ZZ", 1, "外側から圧入"),
         (2, "カラー 内径8×外径12×L4", 1, "2 個の軸受の間"),
         (3, "深溝玉軸受 608ZZ", 1, "内側から圧入"),
         (4, "`thigh`", 1, "造形品"),
         (5, "平行ピン Ø4×10", 3, "出力フランジのピン穴へ"),
         (6, "六角穴付ボルト M4×16 + 平ワッシャ M4", 6, "2.0 N·m、ねじロック剤(中強度)")],
        ["(a) thigh の膝側の穴に、608ZZ を片側から圧入 → カラーを入れる → 反対側から 608ZZ を圧入する。軸受は外輪を押すこと(万力と当て板を使うとまっすぐ入る)。",
         "(b) HFE モータの出力フランジのピン穴(Ø4 ×3)に平行ピンを半分まで差し込む。",
         "thigh のハブ座(Ø29.5 の凸部)を出力フランジに合わせ、ピンに通して密着させる。",
         "M4×16 + ワッシャ ×6 を外側から締める。**この 6 本は次の A6 でクランクに隠れるので、ここで本締めする。**"],
        checks=["ハブ座がフランジに密着し、thigh を手で回すとモータ出力と一緒に回る(ガタなし)", "膝の軸受が軽く回る"],
    )


def step_A4(LB) -> Step:
    pa = Panel(view=(0.55, -1, 0.85), res=R2, tf=BENCH)
    pa.show(LB["M_KFE"])
    c = pa.add(LB["yoke_out"], off=(0, -78, 0), ref=(0, lg.y_pout0, 0), a=(0.72, 0.2))
    ps = pa.hw(btn(3, 10), mount_seats("KFE"), 135, tip=10)
    pa.call(1, (-18, lg.y_mout_flange + 16, -35), pref=(-1, 0.5)).call(2, (40, lg.y_pout0 - 78, -20), pref=(1, 0.2)).call(3, ps[0], qty=9)

    pb_ = Panel(view=(0.55, -1, 0.85), res=R2, tf=BENCH)
    pb_.base(LB["M_KFE"], LB["yoke_out"])
    rot = PSI + 180.0
    pb_.add(LB["crank"], off=(0, -62, 0), ref=at(vmul(C, 0.5), lg.crank_y0 + 4), a=(0.75, 0.25))
    pp = pb_.hw(pin(4, 10), [(ry((x, YK - 5, z), rot), (0, 1, 0)) for x, z in out_xz("pin")], 26)
    ps = pb_.hw(cap(4, 12, True), [(ry((x, YK - lg.crank_under_head, z), rot), (0, 1, 0)) for x, z in out_xz("screw")], 118, tip=12)
    noff = (-40.0, -62.0 + 12.0, 6.0)                 # beside the crank tip, a little below it
    pb_.add(place(nut(6, 3.6), at(C, lg.y_crank1), (0, 1, 0)), off=noff, color=RED, arrow=False)
    pn = vadd(at(C, lg.y_crank1 - 1.8), noff)
    pb_.arrow(vadd(pn, (7, 0, -1)), vadd(at(C, lg.y_crank1 - 62 + 2), (-9, 0, 1)))
    pb_.call(4, at(vmul(C, 0.55), lg.crank_y0 - 62), pref=(1, -0.2)).call(5, pp[0], qty=3).call(6, ps[2], qty=6).call(7, pn, pref=(-1, 0.3))
    return Step(
        "A4", "KFE モータを yoke_out に取り付け、クランクを付ける", [pa, pb_],
        [(1, "RobStride RS02(KFE 用、CAN ID = 3)", 1, "出力を上にして作業台に置く"),
         (2, "`yoke_out`", 1, "造形品。シェル(円弧の壁)を上に"),
         (3, "六角穴付ボタンボルト M3×10", 9, "1.0 N·m"),
         (4, "`crank`", 1, "造形品"),
         (5, "平行ピン Ø4×10", 3, ""),
         (6, "六角穴付ボルト M4×12 + 平ワッシャ M4", 6, "2.0 N·m、ねじロック剤"),
         (7, "六角ナット M6 3種(薄形)", 1, "クランク裏面のポケットへ")],
        ["(a) KFE モータを出力フランジを上にして置き、yoke_out をかぶせる。モータの段(Ø43)を P_out 板の穴にはめ、コネクタが**シェル側とその反対側**(組立後の上下)を向く角度に合わせる。",
         "上(シェルの内側)から M3×10 ×9 で固定する。",
         "(b) 出力フランジのピン穴に平行ピン ×3 を差す。",
         "crank の裏面(モータ側の面)の六角ポケットに M6 薄ナットを入れ、落ちないよう指で押さえながら crank をフランジに載せる。ナットは crank と P_out のすき間(1.5 mm)に閉じ込められる。",
         "M4×12 + ワッシャ ×6 を上から締める。**この 6 本も A6 の後は締められないので本締めする。**"],
        checks=["crank を回しても P_out 板に擦らない", "ポケットのナットが入っている(入れ忘れると A6 の後では入らない)"],
    )


def step_A5(LB) -> Step:
    pa = Panel(view=(0.2, -1, 0.5), res=R2, fill=0.8)
    pa.show(v.push_rod(lg.l_thigh))
    zt = 30.0
    pa.line((0, 0, 0), (0, 0, zt + 6)).line((lg.l_thigh, 0, 0), (lg.l_thigh, 0, zt + 6))
    pa.arrow((62, 0, zt), (1, 0, zt)).arrow((118, 0, zt), (lg.l_thigh - 1, 0, zt))
    pa.text((lg.l_thigh / 2, 0, zt), "180.0 mm")
    pa.call(1, (4, 0, -9), qty=2, pref=(-0.3, 1)).call(2, (90, 0, -3), pref=(0, 1)).call(3, (lg.rod_end_h + 2, 0, -5), qty=2, pref=(0.2, 1))

    pb_ = Panel(view=(0.55, -1, 0.85), res=R2, tf=BENCH, fill=0.8)
    pb_.base(LB["M_KFE"], LB["yoke_out"], LB["crank"])
    pb_.add(LB["rod"], off=(0, -40, 0), color=NATURAL, arrow=False)
    p1 = pb_.hw(hexb(6, 20), [(at(C, lg.y_pin_head), (0, 1, 0))], 100, tip=20)
    p2 = pb_.hw(washer(6, 12, 1.0), [(at(C, lg.y_pin_head + 1.0), (0, 1, 0))], 76, line=False)
    p3 = pb_.hw(washer(6, 12, 1.6), [(at(C, lg.crank_y0), (0, 1, 0))], 20, line=False)
    pb_.call(4, p1[0], pref=(-1, -0.3)).call(5, p2[0], pref=(-1, 0)).call(1, at(C, lg.y_rod - 40), pref=(-1, 0.3)).call(6, p3[0], pref=(-1, 0.6))
    return Step(
        "A5", "プッシュロッドを組み、クランクに取り付ける", [pa, pb_],
        [(1, "ロッドエンド M6 メネジ", 2, ""),
         (2, "全ねじ M6×140", 1, ""),
         (3, "六角ナット M6", 2, "ロックナット"),
         (4, "六角ボルト M6×20", 1, "4 N·m、ねじロック剤"),
         (5, "平ワッシャ M6 (t1.0)", 1, "ボルト頭の下"),
         (6, "平ワッシャ M6 (t1.6)", 1, "ロッドエンドと crank の間")],
        ["(a) 全ねじの両端にナットとロッドエンドをねじ込み、**穴の中心間を 180.0 mm**(= 大腿の長さ)に合わせる。両端の穴の向きをそろえてからナットをロッドエンドに締め付けて固定する。",
         "(b) 「ボルト頭 → ワッシャ t1.0 → ロッドエンド → ワッシャ t1.6 → crank」の順に重ね、M6×20 を A4 で入れた薄ナットにねじ込む。スパナでボルト頭を回して締める。",
         "ロッドの反対側の端はまだ自由にしておく(A8 で下腿につなぐ)。"],
        checks=["ロッドエンドが crank のピンまわりに軽く首を振る", "**この工程は必ず A6 の前に行う**(A6 の後は P_in 板が邪魔でこのボルトを差し込めない)"],
    )


def step_A6(LB) -> Step:
    # seen from above/outboard: the six bridge bolts lie side by side (from the front the last two overlap)
    p = Panel(view=(0.4, 0.5, 0.9), res=(1300, 1100), fill=0.9)
    p.base(LB["yoke_in"], LB["M_HAA"], LB["M_HFE"], LB["thigh"], LB["knee_brg_1"], LB["knee_brg_2"])
    off = (0, 80, 0)
    p.add(LB["yoke_out"], off=off, ref=(-62, lg.y_pout0 - 20, 30), a=(0.9, 0.3))
    p.add(LB["crank"], off=off, arrow=False)
    for k in ("M_KFE", "rod", "crank_pin"):
        p.add(LB[k], off=off, color=NATURAL, arrow=False)
    thru = [a_ for a_ in lg.bridge_bolt_angles if a_ not in lg.bridge_insert_angles]
    seat = lambda a_: ((pol(lg.bridge_bolt_r, a_)[0], lg.y_mout_flange, pol(lg.bridge_bolt_r, a_)[1]), (0, -1, 0))  # noqa: E731
    p1 = p.hw(cap(3, 50), [seat(a_) for a_ in thru], 150, tip=50)
    p2 = p.hw(cap(3, 45), [seat(a_) for a_ in lg.bridge_insert_angles], 150, tip=45)
    p3 = p.hw(nut(3, 4.0), [((pol(lg.bridge_bolt_r, a_)[0], lg.y_min_flange, pol(lg.bridge_bolt_r, a_)[1]), (0, 1, 0)) for a_ in thru], 30)
    p.call("A", vadd((40, lg.y_pout0 + 2.5, -15), off), pref=(-1, 0.2))
    # every bolt gets its own leader: (1) and (2) look alike and sit on the same bolt circle
    p.call(1, p1[0], qty=4, also=p1[1:]).call(2, p2[0], pref=(-0.2, 1)).call(2, p2[1], pref=(1, 0.4)).call(3, p3[0], qty=4, also=p3[1:])
    return Step(
        "A6", "外側ユニットを yoke_in に結合する", [p],
        [("A", "A4–A5 で組んだ外側ユニット(yoke_out + KFE モータ + crank + ロッド)", 1, ""),
         (1, "六角穴付ボルト M3×50", 4, "**中央の 4 穴**。通しボルト(③ のナットで留める)。0.8 N·m"),
         (2, "六角穴付ボルト M3×45", 2, "**両端の 2 穴**。P_in 板のインサートにねじ込む(ナット不要)。0.8 N·m"),
         (3, "U ナット M3 + 平ワッシャ M3", 4, "① の相手。P_in 板の内側")],
        ["thigh とロッドをほぼ平行にそろえ(図のようにロッドが thigh の横に 30〜40 mm 離れて並ぶ)、外側ユニットを外側からまっすぐ寄せる。シェルの端面を P_in 板の外面に当てる。",
         "ボルトは**計 6 本**(① M3×50 ×4 + ② M3×45 ×2)。円弧に並ぶ 6 穴のうち**中央の 4 穴が ①、両端の 2 穴が ②**。長さが 5 mm しか違わないので、先に 2 種類を分けておく。",
         "① M3×50 ×4 を外側(P_out 側)から中央の 4 穴に通し、P_in 板の内側でワッシャ + U ナット ③ を掛ける。",
         "② M3×45 ×2 を両端の 2 穴に通し、P_in 板のインサートにねじ込む(ここはナットを使わない)。6 本を均等に本締めする。",
         "上面の U 溝(配線用)が P_in から P_out まで一直線につながっていることを確認する。"],
        checks=["thigh を ±70° 振っても crank・ロッド・シェルに当たらない", "KFE モータを手で回すと crank が回り、ロッドがシェルの内側を通る"],
    )


def step_A7(LB) -> Step:
    pa = Panel(view=(1, -1.15, 0.55), res=R2, fill=0.88)
    pa.base(*[LB[k] for k in ("yoke_in", "M_HAA", "M_HFE", "thigh", "knee_brg_1", "knee_brg_2", "yoke_out", "M_KFE", "crank", "rod", "crank_pin")])
    off = vmul(U2, 75)
    mid = vadd(K, vmul(U2, 95))
    pa.add(LB["shank"], off=off, ref=at(vadd(K, vmul(U2, 30)), lg.y_leg), a=(0.75, 0.0))
    pa.add(LB["foot"], off=vmul(U2, 125), color=NATURAL, arrow=False)
    pa.call(1, at(vadd(mid, off), lg.y_leg - 9), pref=(1, -0.3)).call(2, at(vadd(vadd(K, vmul(U2, lg.l_shank - 8)), vmul(U2, 125)), lg.y_leg), pref=(1, -0.2))

    pb_ = Panel(view=(1, -0.5, 0.4), res=R2).focus_on(at(vadd(K, vmul(U2, 22)), 60), 265)
    pb_.base(*[LB[k] for k in ("thigh", "knee_brg_1", "knee_brg_2", "rod", "yoke_in", "M_HFE", "M_HAA", "yoke_out", "M_KFE", "crank")])
    off2 = vmul(U2, 64)
    pb_.add(LB["shank"], off=off2, arrow=False)
    pb_.arrow(at(vadd(K, vmul(U2, 86)), lg.y_cheek_in0 - 12), at(vadd(K, vmul(U2, 40)), lg.y_cheek_in0 - 12))
    p3 = pb_.hw(hexb(8, 50), [(at(K, lg.y_cheek_in0), (0, 1, 0))], 78, tip=50)
    p4 = pb_.hw(washer(8, 12, 0.5), [(at(K, lg.thigh_y0), (0, 1, 0))], 8, line=False)
    p5 = pb_.hw(washer(8, 16, 1.6), [(at(K, lg.y_thigh1), (0, -1, 0))], 17, line=False)
    p5b = pb_.hw(washer(8, 16, 1.6), [(at(K, lg.y_cheek_out1), (0, -1, 0))], 42, line=False)
    p6 = pb_.hw(nut(8, 8.0), [(at(K, lg.y_cheek_out1 + 1.6), (0, -1, 0))], 62)
    pb_.call(3, p3[0], pref=(-0.4, 1)).call(4, vadd(p4[0], (0, 0, 6)), pref=(-0.6, -1)).call(5, vadd(p5[0], (0, 1, -7)), pref=(0.2, 1)).call(5, vadd(p5b[0], (0, 1, 7)), pref=(0.3, -1)).call(6, p6[0], pref=(1, 0.4))
    return Step(
        "A7", "下腿(shank)とゴム足を取り付ける", [pa, pb_],
        [(1, "`shank_L` または `shank_R`", 1, "造形品。組合せは下の表"),
         (2, "ゴム足(M6 おねじ)", 1, "shank 先端のインサートへ"),
         (3, "六角ボルト M8×50(半ねじ)", 1, "内側から"),
         (4, "シムリング 8×12×0.5", 1, "内側チークと軸受の間"),
         (5, "平ワッシャ M8 (t1.6)", 2, "軸受と外側チークの間、ナットの下"),
         (6, "U ナット M8", 1, "")],
        ["shank 先端のインサートにゴム足をねじ込む。",
         "(a) shank のフォーク(二股)を、開いた側を thigh に向けて膝にかぶせる。",
         "(b) thigh の軸受の内側にシムリング、外側にワッシャ(t1.6)を当てた状態でフォークをかぶせ、穴を合わせて M8×50 を**内側から**通す。",
         "外側にワッシャ + U ナットを掛け、**ガタが無く、かつ膝が軽く回る**ところまで締める(締めすぎるとフォークがたわんで渋くなる)。",
         "**後脚用のモジュール(RL・RR)** は図と前後が逆になる: 0.3 の表の shank を使い、膝が HAA モータと**反対側**へ曲がる向きに付ける。どちらの場合も、フォークの開いた側が thigh を向いていれば正しい。"],
        checks=["膝を内角 40°〜140° の範囲で動かして引っ掛かりが無い", "shank のレバー(膝の上に伸びた部分)が crank と同じ側(外側)にある"],
    )


def step_A8(LB) -> Step:
    p = Panel(view=(-1, -0.42, 0.35), res=R1).focus_on(at(S, 62), 215)
    p.base(*[LB[k] for k in ("yoke_in", "M_HAA", "M_HFE", "thigh", "knee_brg_1", "knee_brg_2", "yoke_out", "M_KFE", "crank", "rod", "crank_pin", "shank", "knee_bolt", "foot")])
    p1 = p.hw(hexb(6, 20), [(at(S, lg.y_pin_head), (0, 1, 0))], 66, tip=20)
    p2 = p.hw(washer(6, 12, 1.0), [(at(S, lg.y_pin_head + 1.0), (0, 1, 0))], 42, line=False)
    w = place(washer(6, 12, 1.6), at(S, lg.y_cheek_out0), (0, 1, 0))
    offw = vmul(U2, -34)
    p.add(w, off=offw, color=RED, ref=at(S, lg.y_cheek_out0 - 0.8), a=(0.8, 0.25))
    p4 = p.hw(nut(6, 3.6), [(at(S, lg.y_cheek_out1), (0, 1, 0))], -45)
    p.call(1, p1[0], pref=(1, 0.3)).call(2, p2[0], pref=(0.3, 1)).call(3, vadd(at(S, lg.y_cheek_out0 - 0.8), offw), pref=(0.3, -1)).call(4, p4[0], pref=(-1, -0.4))
    return Step(
        "A8", "プッシュロッドを下腿のレバーにつなぐ", [p],
        [(1, "六角ボルト M6×20", 1, "4 N·m、ねじロック剤"),
         (2, "平ワッシャ M6 (t1.0)", 1, "ボルト頭の下"),
         (3, "平ワッシャ M6 (t1.6)", 1, "ロッドエンドとレバーの間に差し込む"),
         (4, "六角ナット M6 3種(薄形)", 1, "レバー外面のポケットへ")],
        ["レバー外面の六角ポケットに M6 薄ナットを入れ、指で押さえる(少量の接着剤で仮止めしてもよい)。",
         "ロッドエンドとレバーの間にワッシャ t1.6 を差し込み、穴をそろえる。",
         "内側から「ボルト頭 → ワッシャ t1.0 → ロッドエンド → ワッシャ t1.6 → レバー → ナット」の順で M6×20 を締める。",
         "穴が合わないときは、まず crank(KFE モータの出力)を手で回して合わせる。それでも合わなければロックナットをゆるめてロッド長を微調整する。"],
        checks=["thigh と shank を手で動かしたとき、ロッドが thigh と常に平行に動く(平行四辺形)", "KFE モータ(crank)を固定すると、thigh を振っても shank の向き(絶対角)が変わらない"],
    )


def _hip(pts):
    return [vsub(q, HIP) for q in pts]


def step_A9(LB) -> Step:
    w1, w2, w3 = hz.leg_harnesses("FL")
    t1 = _hip(w1.segments[0].pts[-5:])
    t2 = _hip(w2.segments[0].pts)
    t3 = _hip(w3.segments[0].pts)
    port, pdir = connector_ports(1)["KFE_B"]
    term = frame(port, x_dir=pdir, z_dir=(0, 1, 0)) * v.xt30_2p2_plug()
    keys = ("yoke_in", "M_HAA", "M_HFE", "thigh", "knee_brg_1", "knee_brg_2", "yoke_out", "M_KFE", "crank", "rod", "crank_pin", "shank", "knee_bolt", "lever_pin", "foot")
    panels = []
    for view, foc in (((0.75, -1.0, 0.95), (-10, 45, 20)), ((0.75, -1.0, -0.85), (-10, 45, -5))):
        p = Panel(view=view, res=R2).focus_on(foc, 330)
        p.base(*[LB[k] for k in keys])
        p.show(hz.tube(t1, 7.0), hz.tube(t2, 7.0), hz.tube(t3, 7.0), color=RED)
        p.show(term, color=ORANGE)
        panels.append(p)
    pa, pb_ = panels
    pa.call(1, t1[2], pref=(-0.4, -1)).call(3, t3[3], pref=(0.3, -1))
    pb_.call(2, t2[2], pref=(-0.5, 1)).call(4, vadd(port, (0, 0, -4)), pref=(0.6, 1))
    return Step(
        "A9", "脚モジュール内の配線", [pa, pb_],
        [(1, "W1 脚トランク(モータ側 XT30(2+2)-F)", 1, "HAA モータ**上**ポートへ。胴体側は B8 で接続"),
         (2, f"W2 HAA→HFE(切断長 {int(w2.seg_cut(w2.segments[0]))} mm)", 1, "HAA **下**ポート ⇔ HFE **下**ポート"),
         (3, f"W3 HFE→KFE(切断長 {int(w3.seg_cut(w3.segments[0]))} mm)", 1, "HFE **上**ポート ⇔ KFE **上**ポート"),
         (4, "終端プラグ(120 Ω 入り XT30(2+2)-F)", 1, "KFE **下**ポート")],
        ["(a) W3 を HFE 上ポートから、ルーフ → ブリッジ上面の U 溝 → KFE 上ポートへ通す。U 溝の結束バンド穴 2 箇所で固定する。",
         "(b) 下面視。W2 を HAA 下ポートと HFE 下ポートに差し、ヨーク床ストリップの結束バンド穴に固定する。",
         "KFE 下ポートに終端プラグを差す。",
         "W1 を HAA 上ポートに差す。R 板の上を越えて後方へ出しておく(胴体への取付は B5–B6、接続は B8)。",
         "**単体確認**: W1 を電源ボードと CAN ハブに仮接続し、3 軸を低電流で動かして回転方向・干渉・ゼロ点を確認する。"],
        checks=["どのケーブルも thigh・crank・ロッドの可動範囲に入っていない", "コネクタが奥まで刺さっている(XT30(2+2) は信号ピンが浅いと CAN だけ不通になる)"],
    )


# ===========================================================================
# B: body
# ===========================================================================
def body_printed() -> dict:
    return {k: fn() for k, fn in pb.PRINTED.items()}


def elec() -> dict:
    Lc = lay.LOC
    return {
        "power_board": Lc["power_board"] * v.power_board(), "rpi5": Lc["rpi5"] * v.rpi5(), "can_hub": Lc["can_hub"] * v.can_hub(),
        "dcdc": Lc["dcdc"] * v.dcdc(), "imu": Lc["imu"] * v.imu(), "resistor": Lc["resistor"] * v.resistor50w(),
        "adapter": Lc["adapter"] * v.battery_adapter(), "battery": Lc["battery"] * v.battery(), "fuse": Lc["fuse"] * v.fuse_holder(),
        "estop": Lc["estop"] * v.estop_button(),
    }


VB = (0.85, 1.15, 0.85)          # standard body view: front-left-above
REAR_SET = ("adapter", "fuse")


def step_B1(BP, EL) -> Step:
    zt = b.tunnel_top + b.tray_t
    pa = Panel(view=VB, res=R2, fill=0.8)
    pa.base(BP["tub_rear"])
    c2 = pa.add(EL["adapter"], off=(0, 0, 105), color=NATURAL, a=(0.7, 0.2))
    c3 = pa.add(EL["fuse"], off=(0, 0, 178), color=NATURAL, arrow=False)
    pa.call(1, (b.x_t0 + 40, b.y_in + 2, -20), pref=(0.2, 1)).call(2, vadd(c2, (0, 10, 8)), pref=(1, 0.2)).call(3, c3, pref=(-1, -0.2))

    pb_ = Panel(view=VB, res=R2, fill=0.8)
    pb_.base(BP["tub_rear"], EL["adapter"], EL["fuse"])
    pb_.add(BP["cable_tray"], off=(112, 0, 0), ref=(b.x_t0 + 60, 20, zt), a=(0.85, 0.3))
    tray = [((x, y, zt), (0, 0, -1)) for x, y in lay.TRAY_SCREWS[:2]] + [((x, -b.y_in + 4.5, zt), (0, 0, -1)) for x, _ in lay.TRAY_SCREWS[2:]]
    st = pb_.hw(btn(3, 8), tray, 62, tip=8)
    pb_.call(4, (b.x_t0 + 112 + 45, -30, zt), pref=(-0.3, -1)).call(5, st[3], qty=4, pref=(0.4, -1))
    pb_.call("A", (b.x_joint, 76, b.tunnel_top + 1.5), pref=(0.2, 1))
    return Step(
        "B1", "tub_rear にバッテリアダプタとケーブルトレイを取り付ける", [pa, pb_],
        [(1, "`tub_rear`(バッテリトンネル側)", 1, "造形品"),
         (2, "マキタ 40Vmax 電源取り出しアダプタ", 1, "床の長穴に M3×10 + ナットで固定"),
         (3, "インライン平型ヒューズホルダ(40 A)", 1, "W10 の + 側。トンネル右奥に置く"),
         (4, "`cable_tray`", 1, "造形品。リップ(縁)を上に"),
         (5, "六角穴付ボタンボルト M3×8", 4, "0.6 N·m(インサート)"),
         ("A", "ジョイント壁のスリット", "", "トレイの前端がここに収まる")],
        ["(a) アダプタをトンネルの床に置く。**バッテリを実際に差して位置を合わせてから**、床下の長穴から M3 で本締めする(tub_rear 単体なので裏返して作業できる)。",
         "W10(アダプタ → ヒューズ → XT60)を配線する。ヒューズホルダはトンネル右奥に置き、XT60 側のケーブルはジョイント壁右下のスロットから前へ出しておく。",
         "(b) cable_tray を**前から**、ジョイント壁のスリットに通して後方へスライドさせる。後端がトンネル後壁の上に載り、前端がジョイント壁の面とそろう位置まで入れる。",
         "上から M3×8 ×4 で固定する。トレイがトンネルの天井になる。",
         "**トレイは B2 でタブを結合するとスリットから抜けなくなる**(tub_front のつばが押さえる)ので、必ずここで入れておく。"],
        checks=["バッテリがトンネルに最後まで入り、ラッチが掛かる。確認後、バッテリは抜いておく", "W10 の極性(赤 = +)"],
    )


def step_B2(BP, EL) -> Step:
    p = Panel(view=VB, res=R1, fill=0.82)
    p.base(BP["tub_rear"], BP["cable_tray"], *[EL[k] for k in REAR_SET])
    p.add(BP["tub_front"], off=(85, 0, 0), ref=(b.x_joint + 30, -40, b.z_bot + 2), a=(0.9, 0.2))
    ps = p.hw(btn(3, 10), [((b.x_joint + b.joint_lip, y, z), (-1, 0, 0)) for y, z in lay.joint_screws()], 135, tip=10)
    p.call(1, (b.x_t0 + 30, b.y_in + 2, 30), pref=(0.3, 1)).call(2, (b.x_joint + 85 + 90, b.y_in + 2, 50), pref=(0.3, -1)).call(3, ps[5], qty=7, pref=(0.2, -1))
    return Step(
        "B2", "前後のタブを結合する", [p],
        [(1, "B1 で組んだ tub_rear", 1, ""),
         (2, "`tub_front`(電装室側)", 1, "造形品"),
         (3, "六角穴付ボタンボルト M3×10", 7, "0.6 N·m(インサート)")],
        ["tub_front のフランジ(U 字のつば)を tub_rear のジョイント壁に当てる。W10 の XT60 側ケーブルを電装室の中へ通しておく。",
         "電装室の内側から M3×10 ×7 で締結する(底 3、左右の壁 各 2)。"],
        checks=["床面と側壁の外面が段差なくつながっている", "ケーブルトレイの前端が tub_front のつばで押さえられている"],
    )


def step_B3(BP, EL) -> Step:
    t = e.pb_size[2]
    pa = Panel(view=VB, res=R2, fill=0.8)
    pa.base(BP["tub_rear"], BP["tub_front"], BP["cable_tray"])
    c1 = pa.add(EL["power_board"], off=(0, 0, 100), color=NATURAL, ref=(lay.PB_X0 - 100, 30, b.z_floor + 12), a=(0.75, 0.15))
    s1 = pa.hw(btn(3, 6), [((x, y, b.z_floor + e.pb_standoff + t), (0, 0, -1)) for x, y in lay.hole_xy("power_board")], 140, tip=6)
    pa.call(1, vadd(c1, (-12, -12, 3)), pref=(-1, 0.5)).call(2, s1[2], qty=4, pref=(0.5, -1))
    pa.call("A", vadd(lay.ports()["PB_M2"][0], (0, 0, 100)), pref=(1, -0.2)).call("B", vadd(lay.ports()["PB_BAT"][0], (0, 6, 102)), pref=(-1, -0.5))

    pb_ = Panel(view=VB, res=R2, fill=0.8)
    pb_.base(BP["tub_rear"], BP["tub_front"], BP["cable_tray"], EL["power_board"])
    c3 = pb_.add(EL["resistor"], off=(0, 60, 0), color=NATURAL, a=(0.7, 0.2))
    s3 = pb_.hw(btn(3, 8), [((x, -b.y_in + 5.0, z), (0, -1, 0)) for x, z in lay.RES_HOLES], 92, tip=8)
    pb_.call(3, vadd(c3, (0, 5, 0)), pref=(-0.4, 1)).call(4, s3[1], qty=4, pref=(0.6, -1))
    return Step(
        "B3", "電源ボードとプリチャージ抵抗を取り付ける", [pa, pb_],
        [(1, "RobStride Power Supply Board", 1, ""),
         (2, "六角穴付ボタンボルト M3×6", 4, "台座のインサートへ"),
         ("A", "モータ分岐 XT30 ×4", "", "機体**左**(+y)を向く"),
         ("B", "バッテリ入力 XT60", "", "機体**右**を向く"),
         (3, "プリチャージ抵抗 50 W", 1, "右壁の内面"),
         (4, "六角穴付ボタンボルト M3×8", 4, "")],
        ["(a) 電源ボードを 4 本の台座に載せ、M3×6 ×4 で固定する。向きは図の A・B を参照。",
         "W10 の XT60 を電源ボードの BAT に差す(バッテリは抜いたまま)。",
         "(b) プリチャージ抵抗を右壁の内面に M3×8 ×4 で固定し、W11(2 本)を電源ボードの PRE/DIS_R 端子につなぐ。"],
        checks=["電源ボードの下面の部品が床に当たっていない(台座高さ 8 mm)"],
    )


def step_B4(BP, EL) -> Step:
    p = Panel(view=VB, res=R1, fill=0.82)
    p.base(BP["tub_rear"], BP["tub_front"], BP["cable_tray"], EL["power_board"], EL["resistor"], EL["adapter"], EL["fuse"])
    p.add(BP["bulkhead_front"], off=(70, 0, 0), ref=(L2 - 4, 0, b.z_bot + 4), a=(0.85, 0.25))
    p.add(BP["bulkhead_rear"], off=(-70, 0, 0), ref=(-L2 + 4, 60, b.z_rim), a=(0.85, 0.25))
    sf = p.hw(btn(3, 12), [((L2 - 1.9, y, z), (-1, 0, 0)) for y, z in lay.bulkhead_screws()], 115, tip=12)
    p.hw(btn(3, 12), [((-L2 + 1.9, -y, z), (1, 0, 0)) for y, z in lay.bulkhead_screws()], 115, tip=12)
    p.call(1, (L2 + 70, 30, b.z_rim), qty=2, pref=(0.4, -1)).call(2, sf[3], qty=14, pref=(1, 0.3))
    p.call("A", (L2 + 70, b.hip_y, b.cable_notch_z + 2), pref=(-0.4, -1))
    return Step(
        "B4", "バルクヘッドを取り付ける", [p],
        [(1, "`bulkhead`(前後共通)", 2, "造形品。リブのある面が内側"),
         (2, "六角穴付ボタンボルト M3×12", 14, "前後 各 7。0.6 N·m"),
         ("A", "U ノッチ(配線用)", "", "上を向ける")],
        ["前後の bulkhead を外面から M3×12 ×7 ずつで固定する。",
         "**bulkhead の取付ねじは脚を付けると HAA モータ板の陰に隠れる**ので、ここで締め忘れのないようにする。"],
        checks=["bulkhead 上端の U ノッチが左右とも上を向いている"],
    )


def leg_new(p: Panel, bodies: dict, off, arrow_ref=None):
    """Add a complete leg module as 'new' (printed parts orange, purchased parts natural)."""
    first = True
    for k, s in bodies.items():
        col = ORANGE if k in ("yoke_in", "yoke_out", "thigh", "crank", "shank") else NATURAL
        p.add(s, off=off, color=col, arrow=first and arrow_ref is not None, ref=arrow_ref, a=(0.9, 0.3))
        first = False


def _seat_x() -> float:
    """x of the M4 screw seat (under the washer) inside the front bulkhead pad."""
    xp = b.x_in - b.seat_pad_t
    return xp + (b.bulkhead_t + b.seat_pad_t + lg.bulkhead_boss_h - lg.hub_under_head)


STATIC = ("yoke_in", "M_HAA", "M_HFE", "yoke_out", "M_KFE")


def step_B5(BP, EL) -> Step:
    screws, pins = lay.seat_pattern()
    x_seat = _seat_x()
    pa = Panel(view=(0.75, 1.15, 0.85), res=R2).focus_on((L2 + 62, b.hip_y - 5, -10), 420)
    pa.base(*[BP[k] for k in ("tub_rear", "tub_front", "bulkhead_front", "bulkhead_rear", "cable_tray")], EL["power_board"], EL["resistor"])
    FL = placed_leg("FL", 0.0, TH, GA)
    leg_new(pa, FL, (105, 0, 0), arrow_ref=(P.hip_x - 60, b.hip_y + 20, 48))
    pa.add(pb.seat_spacers()[0], off=(42, 0, 0), arrow=False)
    pp = pa.hw(pin(4, 16), [((L2 + 10.5, b.hip_y + dy, dz), (-1, 0, 0)) for dy, dz in pins], 64)
    pa.call(1, (P.hip_x + 105 - 30, b.hip_y + 46.5, 46), pref=(0.5, -1)).call(2, (L2 + 44, b.hip_y, 14.5), pref=(-0.3, -1)).call(3, pp[1], qty=3, pref=(0.4, 1))

    # inside view: the six M4 screws go in from the electronics bay
    pb_ = Panel(view=(-0.62, 0.42, 1.0), res=R2).focus_on((88, b.hip_y - 6, -2), 215)
    pb_.base(*[BP[k] for k in ("tub_rear", "tub_front", "bulkhead_front")], EL["power_board"], EL["resistor"], *[FL[k] for k in STATIC], pb.seat_spacers()[0])
    seats = [((x_seat, b.hip_y + dy, dz), (1, 0, 0)) for dy, dz in screws]
    ps = pb_.hw(cap(4, 16, True), seats[1:], 46, tip=16)
    pb_.show(place(cap(4, 16, True), seats[0][0], (1, 0, 0)), color=RED)
    o = seats[0][0]
    key = frame((o[0] - 2.0, o[1], o[2]), x_dir=(0, 0, 1), z_dir=(1, 0, 0)) * hex_key()
    pb_.show(key, color=BLUE)
    pb_.call(4, ps[1], qty=6, pref=(-0.4, 1)).call("A", (o[0] - 22, o[1], o[2] + 45), pref=(-1, -0.4))
    return Step(
        "B5", "前脚のモジュールを取り付ける", [pa, pb_],
        [(1, "脚モジュール(A1–A9 で完成したもの)", 2, "FL = 左型 + shank_L、FR = 右型 + shank_R"),
         (2, "`seat_spacer`", 2, "造形品。bulkhead と HAA 出力フランジの間"),
         (3, "平行ピン Ø4×16", 6, "脚 1 本あたり 3"),
         (4, "六角穴付ボルト M4×16 + 平ワッシャ M4", 12, "脚 1 本あたり 6。2.0 N·m、ねじロック剤"),
         ("A", "L 形六角レンチ 3 mm", "", "短い側(約 20 mm)をねじに差す")],
        ["(a) bulkhead 外面のピン穴に Ø4×16 ×3 を差し、seat_spacer を通す。",
         "脚モジュールの HAA 出力フランジ(モジュール後面の中央)のピン穴を合わせて押し当てる。脚は重い(約 1.9 kg)ので台で支える。",
         "(b) 電装室の**内側から** M4×16 + ワッシャ ×6 を HAA 出力フランジにねじ込む。ねじの軸は前後方向なので、L 形レンチの短い側を使う。",
         "W1(脚トランク)は bulkhead 上端の U ノッチに落とし込んでおく。",
         "**この作業は電装デッキ(B7)を載せる前に行う**(デッキがあると手が入らない)。"],
        checks=["脚を手で左右に ±35° 振り、HAA モータ板と bulkhead が擦らない(すき間 4 mm)", "膝が**機体後方**に曲がる向きになっている"],
    )


def step_B6(BP, EL) -> Step:
    screws, pins = lay.seat_pattern()
    x_seat = _seat_x()
    p = Panel(view=(0.62, 1, 0.33), res=R1).focus_on((-80, b.y_in, -2), 330)
    p.base(*[BP[k] for k in ("tub_rear", "tub_front", "bulkhead_rear", "cable_tray")], EL["adapter"])
    RL = placed_leg("RL", 0.0, TH, GA)
    p.base(*[RL[k] for k in STATIC], pb.seat_spacers()[3])
    dy, dz = screws[5]
    seat = (-x_seat, b.hip_y - dy, dz)
    p.show(place(cap(4, 16, True), seat, (-1, 0, 0)), color=RED)
    key = frame((seat[0] + 2.0, seat[1], seat[2]), x_dir=(0, 1, 0), z_dir=(-1, 0, 0)) * hex_key()
    p.show(key, color=BLUE)
    p.call("A", (seat[0] + 22, seat[1] + 50, seat[2]), pref=(0.5, -1)).call("B", (b.x_ti0, b.hip_y + screws[1][0], screws[1][1]), pref=(-0.3, 1))
    p.call("C", (b.x_ti0 + 40, b.y_in + 1.5, b.tunnel_top - 4), pref=(0.2, -1))
    return Step(
        "B6", "後脚のモジュールを取り付ける", [p],
        [("A", "L 形六角レンチ 3 mm", "", "短い側をアクセス穴に通す"),
         ("B", "アクセス穴 Ø9.5", "", "トンネル後壁に 12 個(左右 各 6)"),
         ("C", "バッテリ開口(左側面)", "", "バッテリを抜いた状態で手を入れる"),
         ("—", "脚モジュール / `seat_spacer` / 平行ピン Ø4×16 / M4×16 + ワッシャ", "2 / 2 / 6 / 12", "RL = 右型 + shank_L、RR = 左型 + shank_R")],
        ["B5 と同じ要領で、後ろの bulkhead にピン ×3 と seat_spacer、脚モジュールを当てる。",
         "バッテリを抜いた左側面の開口から手を入れ、トンネル後壁のアクセス穴越しに M4×16 + ワッシャ ×6 を締める。ねじはレンチの先に付けて穴から送り込む。",
         "右後脚(RR)のねじも同じ開口から、トンネルの奥(右側)のアクセス穴 6 個を使って締める。",
         "W1 は後ろの bulkhead の U ノッチに落とし込み、ケーブルトレイ上へ仮に載せておく。"],
        checks=["4 本とも ±35° 振って擦らない", "4 本とも膝が機体後方を向く。前後の脚で shank の L/R が入れ替わっている(冒頭の表)"],
    )


def deck_set(EL) -> list:
    return [EL[k] for k in ("rpi5", "can_hub", "dcdc", "imu")]


def step_B7(BP, EL) -> Step:
    zt = b.deck_z + b.deck_t
    pa = Panel(view=(0.5, -1, 1.0), res=R2, fill=0.8)
    pa.show(BP["deck"], color=ORANGE)
    cs = {}
    for k in ("rpi5", "can_hub", "dcdc", "imu"):
        cs[k] = pa.add(EL[k], off=(0, 0, 48), color=NATURAL, a=(0.6, 0.2))
        h = lay.STANDOFF[k]
        pa.hw(standoff(5.0, h), [((x, y, zt + h), (0, 0, -1)) for x, y in lay.hole_xy(k)], 20, color=STEEL, line=False)
    x0, y0 = lay.hole_xy("rpi5")[0]
    pa.call(1, (60, 60, zt), pref=(1, 0.3)).call(2, cs["rpi5"], pref=(-0.2, -1)).call(3, cs["can_hub"], pref=(0.3, -1)).call(4, cs["dcdc"], pref=(1, -0.3)).call(5, cs["imu"], pref=(-0.8, -0.6)).call(6, (x0, y0, zt + 23), pref=(-1, 0.4))

    pb_ = Panel(view=VB, res=R2, fill=0.8)
    pb_.base(*[BP[k] for k in ("tub_rear", "tub_front", "bulkhead_front", "bulkhead_rear", "cable_tray")], EL["power_board"], EL["resistor"], EL["adapter"], EL["fuse"])
    off = (0, 0, 95)
    pb_.add(BP["deck"], off=off, ref=(60, 60, zt), a=(0.75, 0.2))
    for s in deck_set(EL):
        pb_.add(s, off=off, color=NATURAL, arrow=False)
    ps = pb_.hw(btn(3, 8), [((x, y, zt), (0, 0, -1)) for x, y in lay.DECK_POSTS], 135, tip=8)
    pb_.call(7, ps[1], qty=4, pref=(-0.3, -1)).call(1, (100, 70, zt + 95), pref=(-1, 0.6))
    return Step(
        "B7", "電装デッキを組み、胴体に取り付ける", [pa, pb_],
        [(1, "`deck`", 1, "造形品"),
         (2, "Raspberry Pi 5 + Active Cooler", 1, "スペーサ M2.5×6、USB/LAN 端子が前"),
         (3, "RobStride USB-CAN HUB", 1, "スペーサ M3×6、CAN 端子台が前"),
         (4, "Pololu D36V50F5", 1, "スペーサ M2×4"),
         (5, "BNO085 IMU", 1, "スペーサ M2.5×5"),
         (6, "六角スペーサ(メス-メス)", 15, "下からねじ、上から基板ねじ"),
         (7, "六角穴付ボタンボルト M3×8", 4, "デッキ支柱のインサートへ")],
        ["(a) deck の下面からねじでスペーサを立て、各基板を載せて上からねじ止めする(Pi・IMU: M2.5×5、CAN ハブ: M3×6、DC-DC: M2×4)。",
         "デッキ上で W12(12 V → DC-DC)の DC-DC 側、W13(DC-DC → Pi の GPIO 5 V)、W14(USB: Pi → CAN ハブ)、W17(IMU)を先に接続しておく。",
         "(b) deck を 4 本の支柱に載せ M3×8 ×4 で固定する(図は見やすさのため脚を省略)。",
         "W12 の電源ボード側(12 V 出力)を接続する。"],
        checks=["Pi の GPIO ピン番号(5 V = 2, 4 番、GND = 6 番)", "デッキの切欠き(前縁・左右縁)がケーブルの通り道として空いている"],
    )


def step_B8(BP, EL) -> Step:
    hs = hz.all_harnesses()
    keep = [h for h in hs if not h.hid.startswith(("W2", "W3"))]
    base = [BP[k] for k in ("tub_rear", "tub_front", "bulkhead_front", "bulkhead_rear", "cable_tray", "deck")] + [EL[k] for k in EL if k not in ("battery", "estop")]
    tubes = []
    for h in keep:
        for s in h.segments:
            d = 8.5 if "12AWG" in s.wire else hz.DIAM[s.kind]
            tubes.append((hz.tube(s.pts, d), COL[hz.COLKEY[s.kind]]))
    panels = []
    for view, up, res, fill in (((0, 0, 1), (0, 1, 0), (1100, 820), 0.8), ((0.8, 1.1, 1.1), (0, 0, 1), (900, 820), 0.9)):
        p = Panel(view=view, up=up, res=res, fill=fill)
        p.base(*base)
        for tb, col in tubes:
            p.show(tb, color=col)
        panels.append(p)
    pa = panels[0]
    table = []
    prefs = {"W1-FL": (0.6, -1), "W1-FR": (0.6, 1), "W1-RL": (-0.3, -1), "W1-RR": (-0.3, 1), "W10": (0, 1), "W11": (0.2, 1), "W12": (1, 0.6),
             "W13": (-0.6, 1), "W14": (0.4, -1), "W15": (1, -0.2), "W16": (1, 0.3), "W17": (-1, -0.5)}
    for n, h in enumerate(keep, start=1):
        s = h.segments[0]
        mid = s.pts[len(s.pts) // 2] if len(s.pts) > 2 else vmul(vadd(s.pts[0], s.pts[1]), 0.5)
        if h.hid.startswith("W1-"):
            mid = s.pts[-4]
        pa.call(n, mid, pref=prefs.get(h.hid))
        cut = " + ".join(f"{int(h.seg_cut(x))}" for x in h.segments)
        note = f"{h.frm} → {h.to}。切断長 {cut} mm"
        if h.hid == "W10":
            note += "(トンネル内、図ではトレイの下)"
        table.append((n, f"{h.hid} {h.name}", 1, note))
    return Step(
        "B8", "胴体内の配線", [pa, panels[1]], table,
        ["(a) 上面図(右が機体前方)、(b) 斜視図。赤 = 電源 + CAN の幹線、黄 = CAN、緑 = 補助電源・信号、青 = USB / I2C。",
         "各脚の W1 を bulkhead の U ノッチに通す。**後脚の W1 はケーブルトレイ上のダクト**(バッテリの上)を通して電装室へ送る。",
         "W1 の電源側(XT30)を電源ボードの M1–M4 へ: **M1 = FL、M2 = FR、M3 = RR、M4 = RL**。",
         "W1 の CAN 側(3P プラグ端子台、H/L は基板のシルクに合わせる)を CAN ハブへ: **CAN5 = FL、CAN1 = FR、CAN2 = RR、CAN4 = RL**。CAN3 は W15 で電源ボードへ。",
         "W16(非常停止)は電源ボードの EM 端子に差し、スイッチ側は B9 で前蓋に付ける。蓋を開けられるよう余長 80 mm を取ってある。",
         "配線を結束バンドでデッキ・トレイの穴に固定する。**HAA 関節をまたぐ W1 の U ノッチ〜プラグ間(約 45 mm)は結束せず自由にしておく。**",
         "CAN ハブの 120 Ω 終端 DIP スイッチを 5 ch とも ON にする。"],
        checks=["電源ボードの M1–M4 と CAN1–5 の対応が上の通り", "脚を ±35° 振っても W1 が突っ張らない・挟まれない"],
    )


def step_B9(BP, EL) -> Step:
    p = Panel(view=(0.8, 1.2, 0.8), res=R1, fill=0.82)
    p.base(*[BP[k] for k in ("tub_rear", "tub_front", "bulkhead_front", "bulkhead_rear", "cable_tray", "deck")], *[EL[k] for k in ("power_board", "rpi5", "can_hub", "dcdc", "imu", "resistor", "adapter", "fuse")])
    off = (0, 0, 78)
    p.add(BP["lid_rear"], off=off, ref=(-L2 + 40, -40, b.z_top), a=(0.8, 0.2))
    p.add(BP["lid_front"], off=off, ref=(L2 - 30, -40, b.z_top), a=(0.8, 0.2))
    ce = p.add(EL["estop"], off=(0, 0, 78 + 45), color=NATURAL, arrow=False)
    fr = lay.lid_screws("front")
    seats = [((x, y, b.z_top - 1.9), (0, 0, -1)) for x, y in fr + lay.lid_screws("rear")]
    ps = p.hw(btn(3, 8), seats, 78 + 38, tip=8)
    cb = p.add(EL["battery"], off=(0, 175, 0), color=NATURAL, a=(0.72, 0.3))
    p.call(1, (-L2 + 30, 50, b.z_top + 78), pref=(0.3, -1)).call(2, (L2 - 20, -62, b.z_top + 78), pref=(-1, 0.5)).call(3, vadd(ce, (0, 0, 8)), pref=(-0.6, -1))
    p.call(4, ps[0], qty=16, pref=(-1, -0.2)).call(5, vadd(cb, (0, 20, 20)), pref=(-0.3, 1))
    return Step(
        "B9", "蓋・非常停止スイッチ・バッテリ", [p],
        [(1, "`lid_rear`", 1, "造形品"),
         (2, "`lid_front`", 1, "造形品"),
         (3, "非常停止押ボタンスイッチ Ø16", 1, "lid_front の穴に取付、W16 を接続"),
         (4, "六角穴付ボタンボルト M3×8", 16, "蓋 各 8"),
         (5, "マキタ BL4040", 1, "左側面の開口から差し込む")],
        ["非常停止スイッチを lid_front の Ø16 穴に取り付け、W16 をスイッチ端子(a 接点)に接続する。",
         "lid_rear、lid_front の順に載せ、M3×8 ×16 で固定する。U ノッチの W1 を蓋で挟まないこと(蓋がノッチの抜け止めになる)。",
         "導通・短絡チェック(次章)を済ませてから、バッテリを左側面の開口から奥まで差し込む。",
         "(図は見やすさのため脚を省略している)"],
        checks=["蓋の全周にすき間が無く、ケーブルを噛んでいない", "非常停止スイッチを押すとモータ電源(分岐)だけが落ち、Pi は動作を続ける"],
    )


# ===========================================================================
def all_steps() -> dict:
    LB = leg_bodies()
    BP = body_printed()
    EL = elec()
    return {
        "overview": [step_O1(), step_O2()],
        "leg": [step_A1(LB), step_A2(LB), step_A3(LB), step_A4(LB), step_A5(LB), step_A6(LB), step_A7(LB), step_A8(LB), step_A9(LB)],
        "body": [step_B1(BP, EL), step_B2(BP, EL), step_B3(BP, EL), step_B4(BP, EL), step_B5(BP, EL), step_B6(BP, EL), step_B7(BP, EL), step_B8(BP, EL), step_B9(BP, EL)],
    }

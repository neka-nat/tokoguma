"""Print 1:1 comparison sheets from the same board coordinates, STEP and plate DXFs.

uv run --locked --with reportlab==5.1.3 python tools/fit_sheets.py
"""

import argparse
import math
from itertools import pairwise
from pathlib import Path

import ezdxf
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from tokoguma import body
from tokoguma.onboard import cassette, pdb1, pwr1, radiator
from tokoguma.params import P

INK = "#102e42"
GREEN = "#007569"
ORANGE = "#ad3916"
GRAY = "#506678"


def label(c, x, y, text, size=3.3, color=INK, *, middle=False):
    c.setFillColor(HexColor(color))
    c.setFont("JP", size)
    width = pdfmetrics.stringWidth(text, "JP", size)
    if width > 186 and not middle:
        raise ValueError(f"long caption {text}")
    (c.drawCentredString if middle else c.drawString)(x, y, text)


def hole(c, x, y, d, *, pin1=False):
    c.setLineWidth(0.16)
    c.setStrokeColor(HexColor(ORANGE if pin1 else INK))
    c.circle(x, y, d / 2)
    if pin1:
        c.rect(x - d / 2 - 0.35, y - d / 2 - 0.35, d + 0.7, d + 0.7)
    c.setLineWidth(0.08)
    c.line(x - 1, y, x + 1, y)
    c.line(x, y - 1, x, y + 1)


def gauge(c, x, y, w, h, caption):
    c.saveState()
    c.setStrokeColor(HexColor(GREEN))
    c.setLineWidth(0.2)
    c.setDash(1.4, 1)
    c.rect(x, y, w, h)
    if caption:
        label(c, x + w / 2, y + h / 2 - 1, caption, 3, GREEN, middle=True)
    c.restoreState()


def profile(c, path):
    """Keep line and arc centres. DXF coordinates are in the installed datum."""
    d = ezdxf.readfile(path)
    if d.units != ezdxf.units.MM:
        raise ValueError(path)
    c.saveState()
    c.setLineWidth(0.16)
    c.setStrokeColor(HexColor(INK))
    for e in d.modelspace():
        if e.dxftype() == "CIRCLE":
            p = e.ocs().to_wcs(e.dxf.center)
            hole(c, p.x, p.y, 2 * e.dxf.radius)
        elif e.dxftype() == "LINE":
            c.line(*tuple(e.dxf.start)[:2], *tuple(e.dxf.end)[:2])
        elif e.dxftype() == "ARC":
            # Flatten with a maximum chord deviation of 0.005 mm for printing.
            vertices = iter(e.flattening(0.005))
            path2 = c.beginPath()
            path2.moveTo(*tuple(next(vertices))[:2])
            for pt in vertices:
                path2.lineTo(*tuple(pt)[:2])
            c.drawPath(path2)
        else:
            raise ValueError(e.dxftype())
    c.restoreState()


def sheet(c, number, title, *, wide=False):
    c.setPageSize(landscape(A4) if wide else A4)
    w, h = (297, 210) if wide else (210, 297)
    c.scale(mm, mm)
    c.bookmarkPage(str(number))
    c.addOutlineEntry(title, str(number))
    label(c, 12, h - 11, f"tokoguma    /    10S     +     {number:02}", 3, GREEN)
    label(c, 12, h - 20, title, 5.3)
    label(c, w - 64, h - 11, "A4    1 : 1    mm    100 %", 3.4, GRAY)
    label(c, w - 64, h - 20, "寸法照合用  ／  加工禁止", 3.5, ORANGE)
    c.setLineWidth(0.2)
    c.setStrokeColor(HexColor(INK))
    c.line(12, 12, 112, 12)
    for x in range(12, 113, 10):
        c.line(x, 10, x, 14)
    label(c, 12, 6.3, "100 mm　印刷時は実寸を選択し、縦横の目盛りを測る", 2.7, GRAY)
    c.line(w - 8, 40, w - 8, 140)
    for y in range(40, 141, 10):
        c.line(w - 10, y, w - 6, y)
    c.saveState()
    c.translate(w - 4, 90)
    c.rotate(90)
    label(c, 0, 0, "100 mm", 2.7, GRAY, middle=True)
    c.restoreState()
    label(c, w - 74, 10, "実測 横 ______　縦 ______ mm", 3.2)
    c.setLineWidth(0.16)


def control_view(c, *, holes=True):
    """Component side. The opening on J2 faces H10, towards the page bottom."""
    h = pdb1.CTRL_HEIGHT
    if holes:
        for x, y in pdb1.CTRL_BOSSES + pdb1.CTRL_TESTS:
            hole(c, x, h - y, 1.45 if (x, y) in pdb1.CTRL_BOSSES else 1)
        for tag, pins in pdb1.CTRL_THT.items():
            for i, (x, y) in enumerate(pins):
                hole(c, x, h - y, pdb1.CTRL_DRILL[tag], pin1=not i)
    if holes:
        for i, (x, y) in enumerate(pdb1.CTRL_TESTS, 1):
            label(c, x, h - y - 2.9, f"TP{i}", 1.48, INK, middle=True)
    gauge(c, 14.3, 26.3, 25.4, 25.4, "U1")
    w, span, _ = pdb1.MATED["J1"]
    gauge(c, 6.5 - w / 2, 39 - span / 2, w, span, "")
    label(c, 6.5, 31, "J1", 2.5, GREEN, middle=True)
    for ref, (x, y, angle, kind) in pdb1.CTRL_SMD.items():
        y = h - y
        w, span, _ = pdb1.SIZES[kind]
        if angle % 180:
            w, span = span, w
        gauge(c, x - w / 2, y - span / 2, w, span, ref if ref == "C2" else "")
        if ref == "J2":
            c.saveState()
            for dx, sign, color in [(-2, "＋", ORANGE), (2, "−", INK)]:
                c.setLineWidth(0.18)
                c.setStrokeColor(HexColor(color))
                c.rect(x + dx - 1, y - 7, 2, 6)
                c.rect(x + dx - 1, y + 3.5, 2, 3.5)
                label(c, x + dx, y - 10, sign, 2.6, color, middle=True)
            label(c, x, y + 0.3, "J2", 2.3, GREEN, middle=True)
            c.restoreState()
        if ref == "U2":
            label(c, x - 4, y - 0.7, "U2", 2, GREEN, middle=True)


def crank_sheet(c, path):
    """Draw the two outer seating faces from STEP, and the overlapping drillings."""
    from build123d import Axis, GeomType, import_step

    part = import_step(path)
    faces = part.faces().filter_by(Axis.Y).sort_by(Axis.Y)
    front, back = faces[0], faces[-1]
    y0, y1 = front.center().Y, back.center().Y
    seats = [f for f in faces if len(f.wires()) == 2]
    pins = [f for f in faces if len(f.wires()) == 1]
    if len(seats) != 6 or len(pins) != 3 or not part.is_valid:
        raise ValueError("Unexpected M02 hole count")
    seat, pin = seats[0].center().Y, pins[0].center().Y
    if any(abs(f.center().Y - seat) > 1e-5 for f in seats) or any(
        abs(f.center().Y - pin) > 1e-5 for f in pins
    ):
        raise ValueError("M02 drills end at different depths")
    # Section troughs run through adjacent parallel hole axes. The diagram
    # crops inside the common hub radius at both ends of the section.
    row = max(seats, key=lambda f: f.center().X)
    peg = max(pins, key=lambda f: f.center().X)
    spacing = math.hypot(row.center().X - peg.center().X, row.center().Z - peg.center().Z)
    through, counter = sorted(2 * e.radius for e in row.edges())
    dowel = 2 * peg.edges()[0].radius
    measured = [
        y1 - y0,
        seat - y0,
        y1 - pin,
        pin - seat,
        spacing,
        through,
        counter,
        dowel,
    ]
    expected = [11.5, 3.3, 5.4, 2.8, 24 * math.sin(math.radians(15)), 4.1, 9, 4]
    if any(abs(x - y) > 1e-5 for x, y in zip(measured, expected, strict=True)):
        raise ValueError(f"M02 changed. Review callouts {measured}")
    sheet(c, 6, "M02　膝クランクとRS02出力面")
    for x, face, title in (
        (38, front, "大腿側　1：1"),
        (99, back, "モータ側の座　1：1"),
    ):
        label(c, x, 261, title, 3.5, GREEN, middle=True)
        c.saveState()
        c.translate(x, 235)
        c.setStrokeColor(HexColor(INK))
        c.setLineWidth(0.16)
        for e in face.edges():
            count = 1 if e.geom_type == GeomType.LINE else max(12, math.ceil(e.length / 0.18))
            p = c.beginPath()
            for j in range(count + 1):
                point = e @ (j / count)
                (p.moveTo if j == 0 else p.lineTo)(point.X, point.Z)
            c.drawPath(p)
        c.setStrokeColor(HexColor(GREEN))
        c.setDash(1, 0.65)
        c.setLineWidth(0.1)
        c.circle(0, 0, 12)
        c.line(-4, 0, 4, 0)
        c.line(0, -4, 0, 4)
        c.setDash()
        c.setStrokeColor(HexColor(ORANGE))
        c.setLineWidth(0.28)
        c.line(row.center().X, row.center().Z, peg.center().X, peg.center().Z)
        c.restoreState()
    for j, txt in enumerate(
        [
            "PCD 24　中央 Ø10",
            "6 × Ø4.1 通し",
            "大腿側　Ø9 深さ3.3",
            "モータ側　3 × Ø4",
            "ピン穴は平底 深さ5.4",
            "端部 M5×0.8　軸間40",
            "右図は突出座のみ表示",
        ]
    ):
        label(c, 126, 249 - j * 8.3, txt)
    label(c, 73, 207, "座外径 Ø29.5", 3.2)
    label(c, 73, 199, "肉厚の確認　下図参照", 3.2, ORANGE)
    label(
        c,
        12,
        174,
        "隣接する2穴の中心を通る局部断面　8：1　　上はモータ側、下は大腿側",
        3.7,
        GREEN,
    )

    scale, x, bottom = 8, 71, 70
    top = bottom + (y1 - y0) * scale
    a, b = bottom + (seat - y0) * scale, bottom + (pin - y0) * scale
    u, v = x - through * scale / 2, x + through * scale / 2
    left, right = x - counter * scale / 2, x + counter * scale / 2
    mid = x + spacing * scale
    lpin, rpin = mid - dowel * scale / 2, mid + dowel * scale / 2
    c.setStrokeColor(HexColor(INK))
    c.setFillColor(HexColor("#d8efea"))
    c.setLineWidth(0.25)
    for poly in (
        [(28, top), (u, top), (u, a), (left, a), (left, bottom), (28, bottom)],
        [
            (v, top),
            (lpin, top),
            (lpin, b),
            (rpin, b),
            (rpin, top),
            (146, top),
            (146, bottom),
            (right, bottom),
            (right, a),
            (v, a),
        ],
    ):
        p = c.beginPath()
        p.moveTo(*poly[0])
        for pt in poly[1:]:
            p.lineTo(*pt)
        c.drawPath(p, fill=1)
    c.setFillColor(HexColor(ORANGE))
    c.rect(lpin, a, right - lpin, b - a, fill=1, stroke=0)
    label(c, x, 149, "Ø4.1", 3.4, middle=True)
    label(c, mid, 149, "Ø4", 3.4, middle=True)
    label(c, x, 81, "Ø9 平座ぐり", 3.4, middle=True)
    label(c, mid, 138, "平底", 3.2, middle=True)
    c.setLineWidth(0.14)
    for h, start in ((top, 146), (b, rpin), (a, right), (bottom, 146)):
        c.line(start, h, 156, h)
        c.line(152, h - 1, 154, h + 1)
    c.line(153, bottom, 153, top)
    label(c, 158, (top + b) / 2 - 1, "5.4", 3.6)
    label(c, 158, (a + b) / 2 - 1, "2.8", 4.3, ORANGE)
    label(c, 158, (a + bottom) / 2 - 1, "3.3", 3.6)
    label(
        c,
        12,
        58,
        "M4×14　東工舎 SSS ボタン頭＋外径8の座金 t0.8。穴底の残り肉厚は公称2.8。",
        3.35,
    )
    label(
        c,
        12,
        50,
        "モータへの入り量は公称5。頭高2.75で大腿との軸方向すき間は1.25。",
        3.35,
    )
    label(
        c,
        12,
        42,
        "座ぐり深さ3.3とM4×14の組合せを確認。ねじ底付きと座面を実測。",
        3.35,
        ORANGE,
    )
    label(
        c,
        12,
        30,
        "現物番号 __________　座ぐり深さ ______　ピン穴深さ ______　頭の出代 ______ mm",
        3.25,
    )
    label(
        c,
        12,
        21,
        "ねじ穴有効深さ ______　入り量 ______　大腿との最小すき間 ______ mm",
        3.25,
    )
    c.showPage()


def projection(c, part, eye, up=(0, 0, 1)):
    """Orthographic visible edges from the exported STEP, in the assembly datum."""
    from build123d import GeomType

    edges, _ = part.project_to_viewport(eye, viewport_up=up, look_at=(0, 0, 0))
    if not part.is_valid or not edges:
        raise ValueError("Missing STEP projection")
    c.setStrokeColor(HexColor(INK))
    c.setLineWidth(0.17)
    for edge in edges:
        if edge.length < 1e-5:
            continue
        count = 1 if edge.geom_type == GeomType.LINE else max(8, math.ceil(edge.length / 0.3))
        pen = c.beginPath()
        for i in range(count + 1):
            point = edge @ (i / count)
            (pen.moveTo if not i else pen.lineTo)(point.X, point.Y)
        c.drawPath(pen)


def shank_sheet(c, steps):
    from build123d import GeomType, import_step

    sheet(c, 7, "下腿　M03の取付部と全長を照合する")
    label(c, 12, 266, "平らな背面を下にして重ねる。図は樹脂単体。足先のゴム、座金、レバー受けは含まない。")
    knee = 199
    for tag, cx, sign, caption in [("L", 35, 1, "左前・左後"), ("R", 90, -1, "右前・右後")]:
        part = import_step(steps / f"shank_{tag}.step")
        b = part.bounding_box()
        (lever,) = [f for f in part.faces().filter_by(GeomType.CYLINDER) if abs(f.radius - 5.1) < 1e-6]
        if abs(b.min.Z + 167) > 1e-5 or abs(b.size.Z - 219) > 1e-5 or abs(lever.center().Z - 40) > 1e-5:
            raise ValueError("Review shank callouts")
        label(c, cx, 257, f"{tag}　{caption}", 3.4, GREEN, middle=True)
        c.saveState()
        c.translate(cx - sign * P.leg.y_leg, knee)
        projection(c, part, (1000, 0, 0))
        c.restoreState()
        c.setStrokeColor(HexColor(GREEN))
        c.setDash(1, 0.8)
        c.setLineWidth(0.13)
        for y in (knee, knee + 40):
            c.line(cx - 21, y, cx + 21, y)
        c.setDash()
        label(c, cx, 25, f"shank_{tag}", 3.1, INK, middle=True)

    for x, marks in ((12, (32, 251)), (62.5, (32, 199, 239))):
        c.line(x, min(marks), x, max(marks))
        for y in marks:
            c.line(x - 1.3, y - 1.3, x + 1.3, y + 1.3)
            c.line(x - 2, y, x + 4, y)
        for lo, hi in pairwise(marks):
            c.saveState()
            c.translate(x - 1, (lo + hi) / 2)
            c.rotate(90)
            label(c, 0, 0, str(hi - lo), 3.4, GREEN, middle=True)
            c.restoreState()

    label(c, 119, 246, "レバー外面　R側", 3.7, GREEN)
    c.saveState()
    c.translate(136, 186)
    clip = c.beginPath()
    clip.rect(-18, 25, 36, 30)
    c.clipPath(clip, stroke=0)
    projection(c, import_step(steps / "shank_R.step"), (0, -1000, 0))
    c.restoreState()
    label(c, 154, 229, "通し穴 Ø10.2", 3.25)
    label(c, 154, 222, "二面幅 14.3", 3.25)
    for y, text, color in [
        (199, "膝軸の中心を破線に合わせる。", GREEN),
        (191, "上の破線はレバー穴の中心。", INK),
        (183, "足先の取付面まで167。", INK),
        (164, "取付前に確認する箇所", GREEN),
        (155, "□　左右とフォークの向き", INK),
        (147, "□　全長219、膝軸の通り", INK),
        (139, "□　M03の座、足先の取付面", INK),
        (131, "□　反り、層間割れ、ガタ", INK),
        (113, "A1 mini　プレート番号", ORANGE),
        (104, "左は06、右は08。各2本。", INK),
        (96, "背面を下にして斜めに配置済み。", INK),
        (88, "左右の寸法が合う部品だけ使う。", INK),
        (69, "現物番号　________________", INK),
        (59, "全長　______________ mm", INK),
        (49, "穴径　______________ mm", INK),
        (39, "膝軸～取付面　_______ mm", INK),
        (25, "装着前に左前脚で仮組みする。", GREEN),
    ]:
        label(c, 119, y, text, 3.3, color)
    c.showPage()


def plate_sheet(c, steps, dxf):
    from build123d import import_step

    from tokoguma.geom import box

    sheet(c, 8, "PDB1の受けと外ヨーク　穴・座面の照合", wide=True)
    part = import_step(steps / "body_half.step") & box(42, 92, 60, 86, 53.45, 57)
    c.saveState()
    c.translate(40 - 67, 163 - 73)
    projection(c, part, (0, 0, 1000), (0, 1, 0))
    c.setStrokeColor(HexColor(ORANGE))
    c.circle(60, 76, 3.2)
    c.restoreState()
    label(c, 75, 174, "ボディ左前・上から見た受けの断面　4か所共通", 3.8, GREEN)
    label(c, 75, 166, "M3中心は X＝±60、Y＝±76。下穴 Ø4、座の厚さ3.55。")
    label(c, 75, 158, "長さ3.5のインサートは仮寸法。そり、圧入深さ、保持力と熱を確認する。")
    label(c, 75, 150, "基板との間には絶縁座 t1。金属と基板裏のすき間を実測する。")
    c.saveState()
    c.translate(261, 165)
    rail = steps.parent / "purchased" / f"{P.body.rail_code}.step"
    projection(c, import_step(rail), (1000, 0, 0))
    c.restoreState()
    label(c, 261, 148, "HFS5　20角", 2.95, GREEN, middle=True)
    label(c, 71, 138, "M04　アルミ t1　4枚", 3.4, GREEN, middle=True)
    label(c, 187, 138, "外ヨーク　4個", 3.4, GREEN, middle=True)
    c.saveState()
    c.translate(71, 69)
    c.scale(1, -1)
    profile(c, dxf / "M04.dxf")
    c.restoreState()
    c.saveState()
    c.translate(187, 69)
    projection(c, import_step(steps / "yoke_out.step"), (0, 1000, 0))
    c.restoreState()
    for i, txt in enumerate(
        (
            "切欠きを上にする。",
            "上側6穴はブリッジ、",
            "円周9穴はKFE。",
            "座面の反り、段差、",
            "配線逃げを確認。",
        )
    ):
        label(c, 247, 115 - 9 * i, txt, 3)
    label(c, 247, 55, "部品番号", 3.2, GREEN)
    label(c, 247, 46, "____________", 3.2)
    label(c, 247, 36, "面の隙間", 3.2, GREEN)
    label(c, 247, 27, "_______ mm", 3.2)
    c.showPage()


def tray_sheet(c, steps):
    from build123d import import_step

    sheet(c, 9, "電池トレー　下面とベルトの通り道", wide=True)
    tray = import_step(steps / "battery_tray.step")
    label(c, 12, 178, "腹側から見て右が前。緑の破線に幅18のベルト2本を合わせる。", 3.4, GREEN)
    c.saveState()
    c.translate(99, 102)
    projection(c, tray, (0, 0, -1000), (0, -1, 0))
    for x in cassette.BELTS:
        gauge(c, x - 9, -62, 18, 124, "")
    c.restoreState()
    label(c, 190, 168, "11   /   battery_tray　×1", 4, GREEN)
    for j, text in enumerate(
        (
            "外形 166 × 135 × 50.25",
            "ベルト中心 X＝±42　中心間84",
            "底の溝幅22。支持材を取り除く。",
            "ベルトの角に当たるばりを除く。",
            "ダミー 150 × 120 × 50",
            "底の緩衝材 t2、側面パッド t1。",
            "本体とトレーを別々に支える。",
            "ベルトを緩めると下へ外れる。",
            "片側の緩みと滑りを確認する。",
            "実電池は使用しない。",
        )
    ):
        label(c, 190, 155 - 10 * j, text, 3.45, ORANGE if j in (6, 7, 9) else INK)
    label(
        c,
        12,
        22,
        "部品番号 __________　反り ______ mm　溝幅 ______ mm　擦れ・バックルの位置 __________________",
        3.25,
    )
    c.showPage()


def bulk_sheet(c, steps):
    """The outer face and length gauge are 1:1. Enlarge the longitudinal cut."""
    from build123d import import_step

    b = P.body
    sheet(c, 10, "隔壁と20角フレーム　両端のM5締結", wide=True)
    plate = import_step(steps / "body_half.step")
    c.saveState()
    c.translate(100, 91)
    projection(c, plate, (1000, 0, 0))
    for y, z in b.rail_axes:
        for dx, r in [(2, 2.8), (7, 6.3)]:
            if plate.is_inside((b.x_in + dx, y + r - 0.1, z)) or not plate.is_inside(
                (b.x_in + dx, y + r + 0.1, z)
            ):
                raise ValueError("Check the M5 seats")
        c.setStrokeColor(HexColor(ORANGE))
        c.setLineWidth(0.28)
        c.circle(y, z, 6.3)
        c.line(y - 2, z, y + 2, z)
        c.line(y, z - 2, y, z + 2)
    c.restoreState()
    label(c, 100, 181, "前後共通・外面　M5中心間 135 × 79　股軸から上へ43、下へ36", 3.2, GREEN, middle=True)
    label(c, 194, 178, "端部断面　この図のみ 3 : 1", 3.8, ORANGE)
    c.saveState()
    c.translate(248, 141)
    c.scale(3, 3)
    c.setLineWidth(0.08)
    c.setStrokeColor(HexColor(INK))
    c.setFillColor(HexColor("#c7e7e2"))
    for s in (-1, 1):
        c.rect(-15, s * 2.5, 15, s * 1.5, stroke=1, fill=1)
        c.rect(-16, s * 2.1, 1, s * 1.9, stroke=1, fill=1)
        # At the screw axis the slot is open. Indicate its outer lips
        # behind the section with a dashed outline, without solid fill.
        c.saveState()
        c.setDash(1.1, 0.5)
        c.rect(-16, s * 10, 16, -s * 2, stroke=1, fill=0)
        c.restoreState()
    for s in (-1, 1):
        c.setFillColor(HexColor("#dae4eb"))
        c.rect(0, s * 2.8, 4, s * 7.2, stroke=1, fill=1)
        c.rect(4, s * 6.3, 4, s * 3.7, stroke=1, fill=1)
        c.setFillColor(HexColor("#ffbb76"))
        c.rect(4, s * 2.75, 0.8, s * 3.25, stroke=1, fill=1)
    c.setFillColor(HexColor("#7996a8"))
    c.rect(-b.end_engagement, -2.5, 16, 5, stroke=1, fill=1)
    c.rect(4.8, -4.75, 2.75, 9.5, stroke=1, fill=1)
    c.setDash(1.1, 0.5)
    c.line(-17, 0, 10, 0)
    c.line(-b.tap_depth, -4, -b.tap_depth, 4)
    c.restoreState()
    label(c, 222, 156.4, "HFS5", 2.9, GREEN, middle=True)
    label(c, 222, 143, "M5×16", 2.5, "#ffffff")
    label(c, 268, 163, "隔壁", 2.8, INK, middle=True)
    for j, text in enumerate(
        [
            "隔壁 t8　貫通 Ø5.6　座ぐり Ø12.6 深さ4",
            "座金 5.5 × 12 × 0.8　ボタン M5×16",
            "頭部 Ø9.5 × 高さ2.75 以内　外面下0.45",
            "公称掛かり 16 − 0.8 − 4 ＝ 11.2",
            "両端タップ深さ15。底付きと座面を確認。",
            "中央ガイドは溝の両側に各0.45の逃げ。",
            "脚を付ける前に8か所を確認する。",
        ]
    ):
        label(c, 194, 101 - j * 8.3, text, 3.25, INK if j != 3 else ORANGE)
    label(
        c,
        12,
        19,
        "HFS5-2020-236-TPW　4本共通　下の線に切断面を合わせ、同一基準で長さを比較する。",
        3.45,
        GREEN,
    )
    c.setStrokeColor(HexColor(GREEN))
    c.setLineWidth(0.2)
    c.line(12, 24, 12 + b.rail_length, 24)
    for x in (12, 12 + b.rail_length):
        c.line(x, 22, x, 26)
    label(c, 252, 22, "236 mm", 3.25, GREEN)
    c.showPage()


def trial_sheet(c, tooling):
    from build123d import import_step

    sheet(c, 11, "中央の重ね継ぎ　J05とJ06", wide=True)
    for x, name, caption in [(37, "J05", "12　J05"), (99, "J06", "13　J06")]:
        part = import_step(tooling / f"{name}.step")
        cx, cy, cz = part.bounding_box().center()
        label(c, x, 172, caption, 3.8, GREEN, middle=True)
        c.saveState()
        c.translate(x - cy, 107 - cz)
        projection(c, part, (1000, 0, 0))
        c.restoreState()
    label(c, 12, 39, "2個とも造形台に接する面から見る。", 3.25, GREEN)
    label(c, 12, 30, "狭い座が上、広い座が下。", 3.25)
    label(c, 130, 173, "実物の20角材を上下2本使用　中心間79", 4, GREEN)
    for i, text in enumerate(
        [
            "1　上の上溝と下の下溝に HNTJ5-5 を各1個入れる。",
            "2　J05とJ06を立て、片方を鉛直軸まわりに180°回す。",
            "3　片方ずつ角材の端から通し、幅5.1のガイドを溝に合わせる。",
            "4　厚さ3の段を重ね、穴の中心を合わせる。",
            "5　上下のボタンM5×12と外径10・厚さ1の座金を仮止めする。",
            "6　試験片を取り外し、締結面の浮きや割れを確認する。",
        ]
    ):
        label(c, 130, 159 - i * 12, text, 3.3)
    label(c, 130, 80, "溝幅 ______　ガイド幅 ______　段厚 ______ ／ ______ mm", 3.4)
    label(c, 130, 67, "一般部のすき間 ______　段の先端と相手の肩 ______ mm", 3.4)
    label(c, 130, 54, "公称はそれぞれ0.7、0.5。実測値と部品番号を記録する。", 3.25)
    label(c, 130, 36, "この試験片では全長の反りや耐荷重を確認できません。", 3.4, ORANGE)
    c.showPage()


def floor_sheet(c, steps):
    from build123d import Rot, import_step
    from tokoguma.geom import box

    sheet(c, 13, "共通ボディの床　PWR1の支柱と配線穴", wide=True)
    label(c, 12, 181, "上から見て右が前。使用する6穴を橙で示す。対称位置の6穴は使わない。", 3.25, GREEN)
    body_half = import_step(steps / "body_half.step")
    floor = body_half & box(-12, 127, -86, 86, -48.1, -47.9)
    c.saveState()
    c.translate(148, 99)
    for angle in (0, 180):
        projection(c, Rot(0, 0, angle) * floor, (0, 0, 1000), (0, 1, 0))
    for x, y in pwr1.MOUNTS:
        if (body_half if x > 0 else Rot(0, 0, 180) * body_half).is_inside((x, y, -48)):
            raise ValueError("PWR1 post blocked")
        c.setStrokeColor(HexColor(ORANGE))
        c.setLineWidth(0.35)
        c.circle(x, y, 3.5)
        label(
            c,
            x + (0 if abs(x) < 80 else -14),
            y - 9 if y > 0 else y + 6,
            f"{x}, {y}",
            2.8,
            ORANGE,
            middle=True,
        )
    x, y = cassette.PASSAGE
    c.setStrokeColor(HexColor(GREEN))
    c.circle(x, y, 8.25)
    label(c, x, y + 12, "W10  Ø14", 3.2, GREEN, middle=True)
    label(c, -x, -y - 13, "予備", 3.2, GRAY, middle=True)
    label(c, 108, 0, "前", 4, GREEN, middle=True)
    label(c, -108, 0, "後", 4, GREEN, middle=True)
    c.restoreState()
    label(c, 12, 17, "断面 Z＝−48。支柱は絶縁M3・長さ6。床側 M3×6、基板側 M3×4。W10は左前の穴を使う。", 3.0)
    c.showPage()


def slot_sheet(c, root):
    import csv
    from build123d import import_step

    sheet(c, 14, "4本の溝ナット　先入れ位置と向き", wide=True)
    with (root / "bom/frame_slots.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = {r["rail"]: r for r in csv.DictReader(f)}
    if len(rows) != 4:
        raise ValueError("Four individual slots required")
    rail = import_step(root / "step/purchased" / f"{P.body.rail_code}.step")
    label(
        c,
        12,
        179,
        "左端を前端とした長さ236の目盛り。全て端面から118。右は使用する溝を示す端面図。",
        3.3,
        GREEN,
    )
    for i, (key, title) in enumerate(
        (("left_upper", "左上"), ("right_upper", "右上"), ("left_lower", "左下"), ("right_lower", "右下"))
    ):
        row = rows[key + "_rail"]
        if row["nut"] != "HNTJ5-5" or float(row["x_mm"]) != 0:
            raise ValueError(key)
        y = 155 - 31 * i
        label(c, 12, y + 8, f"{title}　{row['slot']}の溝　HNTJ5-5 × 1", 3.4, GREEN)
        label(c, 153, y + 8, "実測　全長 ______　溝幅 ______ mm", 3.1)
        c.setStrokeColor(HexColor(INK))
        c.setLineWidth(0.18)
        c.rect(12, y - 5, P.body.rail_length, 10)
        x = 12 + float(row["from_front_mm"])
        c.setFillColor(HexColor(ORANGE))
        c.rect(x - 4, y - 3, 8, 6, stroke=0, fill=1)
        c.line(x, y - 6, x, y + 6)
        label(c, x, y + 8, "118", 3, ORANGE, middle=True)
        c.saveState()
        c.translate(266, y)
        projection(c, rail, (1000, 0, 0))
        c.setStrokeColor(HexColor(ORANGE))
        c.setLineWidth(0.45)
        c.circle(0, 9 if row["slot"] == "上面" else -9, 4)
        c.restoreState()
    label(c, 12, 43, "4本とも先入れ。組立前に向きを合わせる。段の中央でボタン M5×12 と座金 t1 を使う。", 3.45)
    label(c, 12, 33, "ねじの溝内への突出は公称5。ガイド、座面、ナットの掛かりと溝底の余裕を確認する。", 3.45)
    label(
        c, 12, 23, "端のボタン M5×16 は別部品。取付位置は10ページ、重ね継ぎの試験片は11ページ。", 3.45, ORANGE
    )
    c.showPage()


def draw(out, dxf):
    c = Canvas(str(out), pagesize=A4, invariant=True)
    c.setTitle("tokoguma 本体取付照合図　1:1")
    c.setAuthor("tokoguma")
    sheet(c, 1, "PDB1 Rev 0.6　制御電源区画")
    label(
        c,
        12,
        265,
        "上は基板中央の実寸。左がW12、右がW13。橙が1番。全体は次頁。",
        3.4,
    )
    c.saveState()
    c.translate(22, 201)
    control_view(c)
    c.restoreState()
    for j, txt in enumerate(
        [
            "PDB1　厚さ 1.6",
            "U1　25.4 × 25.4",
            "J1　Ø1.7 × 2　位置決め Ø1.45 × 1",
            "J2　表面実装 2極　ピッチ4　各極2ランド",
            "U1　6穴 Ø1.30　単出力版",
            "測定点　6穴 Ø1.0",
        ]
    ):
        label(c, 94, 246 - 7 * j, txt)
    label(c, 12, 189, "下は確認用の拡大表示　2 : 1　部品面", 4.2, ORANGE)
    c.saveState()
    c.translate(19, 76)
    c.scale(2, 2)
    control_view(c)
    c.restoreState()
    for j, txt in enumerate(
        [
            "U1   RP50-4812SAW/P",
            "1   VIN ＋",
            "2   VIN −",
            "3   RC 開放",
            "4   12 V",
            "5   Trim 開放",
            "6   出力戻り",
            "TP5   IMON  ／  TP6   U1出力",
            "いずれも TP4 基準",
        ]
    ):
        label(c, 138, 165 - 10 * j, txt)
    for j, txt in enumerate(
        [
            "J1.1 はF5後の入力＋、J1.2 は入力戻り。J2.1 はU2後の12 V、J2.2 はPD_RTN。",
            "破線は参考外形。U1は正論理・単出力。メーカー推奨の上面図で極性を照合する。",
            "J1はJST VH。J2はWAGO 2060-452/998-404。下のH10側から電線を挿入する。",
            "J2は左が1番。前後のランドはそれぞれ2 × 6と2 × 3.5。Piの40極へ給電しない。",
            "この図は原寸確認用。穴加工には検査済みのドリルデータと製造条件を使用する。",
        ]
    ):
        label(c, 12, 69 - 9 * j, txt)
    c.showPage()

    sheet(c, 2, "PDB1 Rev 0.6　取付と端子")
    label(c, 12, 265, "部品面。右が前、上が機体左。外接183 × 164、板厚1.6。橙が1番。")
    c.saveState()
    c.translate(105, 162)
    path = c.beginPath()
    path.moveTo(*pdb1.OUTLINE[0])
    for xy in pdb1.OUTLINE[1:]:
        path.lineTo(*xy)
    path.close()
    c.drawPath(path)
    positive = {pdb1.control(*v[0]) for v in pdb1.CTRL_THT.values()}
    for n, leg in enumerate(pdb1.LEGS, 1):
        sign = 1 if n < 3 else -1
        plus, minus, _ = pdb1.reservoir(n)
        positive.add(plus)
        cx = (plus[0] + minus[0]) / 2
        c.circle(cx, plus[1], 9.25)
        label(c, cx, plus[1] + 3, f"C{n}06", 2.45, GREEN, middle=True)
        label(c, plus[0], plus[1] - 4.5, "＋", 2.6, ORANGE, middle=True)
        for i, pair in enumerate(pdb1.terminals(n), 1):
            positive.add(pdb1.channel(n, *pair[0]))
            x, y = pdb1.exit_point(n, i - 1)
            title = (f"J{n + 2}より", "W1P", "RD" + str(n))[i - 1]
            label(c, x, y + 3.6, f"J{n}0{i}  {title}", 2.35, INK, middle=True)
            if i == 3:
                label(c, x, y - 5.8, "SW    +" if sign > 0 else "+    SW", 2.3, ORANGE, middle=True)
        x, y = pdb1.channel(n, 17, 27)
        label(c, x, y, f"M{n}  {leg}", 3.8, GREEN, middle=True)
    for x, y, d, _ in pdb1.bores():
        hole(c, x, y, d, pin1=(x, y) in positive)
    c.saveState()
    c.translate(*pdb1.control(0, pdb1.CTRL_HEIGHT))
    control_view(c, holes=False)
    c.restoreState()
    gauge(c, -24, 21, 48, 32, "未使用  4穴")
    for (x, y), title in zip(pdb1.PASSAGES, ("H9  W12", "H10  W13"), strict=True):
        label(c, x, y - 10, title, 2.6, GREEN, middle=True)
    for x, y in pdb1.MOUNTS:
        label(c, x, 68 if y > 0 else -70, "M3", 2.4, GREEN, middle=True)
    c.restoreState()
    for j, txt in enumerate(
        [
            "取付穴はØ3.4、ピッチ120 × 152。一体の受けにM3インサートを使う。",
            "下から樹脂の受け、絶縁座t1、基板、六角支柱L32、放熱板。ねじ先を確認。",
            "Jx01と02は1が＋、2が戻り。Jx03は1が＋、2がスイッチ端SW。脚間の共通化禁止。",
            "電線24穴はめっきØ3.2。端の引留め24穴は非めっきØ3。通し穴2個はØ13。",
            "Cx06 は Ø18、1200 μF、80 V。高さ27以内。圧力弁の上に5 mmを確保する。",
        ]
    ):
        label(c, 12, 66 - 8 * j, txt)
    c.showPage()

    sheet(c, 3, "PWR1 Rev 0.5　下段基板と支柱")
    label(c, 12, 265, "部品面。右が前、上が機体左。KiCadの部品面から180°回転。外接174 × 112、板厚2。")
    c.saveState()
    c.translate(105, 194)
    edge = c.beginPath()
    edge.moveTo(*pwr1.OUTLINE[0])
    for xy in pwr1.OUTLINE[1:]:
        edge.lineTo(*xy)
    edge.close()
    c.drawPath(edge)
    for name in ("K1", "K2", "K3"):
        p = pwr1.LAYOUT[name]
        gauge(c, p.x - 25, p.y - 20.5, 50, 41, name)
        for pin in p.pins():
            points = [(x, y) for ref, i, x, y, _ in pwr1.bores() if ref == name and pin == i]
            x = sum(x for x, _ in points) / len(points)
            y = points[0][1] + (3 if pin <= 4 else -5)
            label(c, x, y, str(pin), 2.65, ORANGE if pin == 1 else GREEN, middle=True)
    for n in range(1, 5):
        p = pwr1.LAYOUT[f"C{10 + n}"]
        x, y = p.point(3.75, 0)
        c.setStrokeColor(HexColor(GREEN))
        c.circle(x, y, 9)
        label(c, x, y + 3.8, p.ref, 2.6, GREEN, middle=True)
    for ref, pin, x, y, d in pwr1.bores():
        hole(c, x, y, d, pin1=(pin == 1))
    for j in range(1, 11):
        x, y, _ = pwr1.exit_point(j)
        offset = {1: -12, 2: -12, 4: 6, 7: -8, 8: -8, 9: -8, 10: -8}.get(j, 6)
        label(c, x, y + offset, f"J{j}", 2.6, ORANGE, middle=True)
    for j, (x, y) in enumerate(pwr1.MOUNTS, 1):
        label(c, x, y - (5 if y > 0 else -4), f"H{j}", 2.35, GREEN, middle=True)
    c.restoreState()
    label(c, 12, 124, "基板側の支柱は絶縁 M3 両メス L6、上ねじ M3×4。下ねじは全て M3×6。", 3.65, GREEN)
    for j, txt in enumerate(
        [
            "H1・H2    X = −78、Y = ±40。床 t4 を通して M3×6。",
            "H3・H4    X = ＋22、Y = ±40。床 t4 を通して M3×6。",
            "H5・H6    X = ＋82、Y = ±51。床 t4 を通して M3×6。残りの対称穴は未使用。",
            "J1は保護済み電池、J2はW11の往復。J3～6はFL、FR、RR、RL。角印は1番。",
            "J7～10は順にW12、W16、W18、W19。ISPは電池・負荷を切り離した専用治具用。",
            "K1～3は各10穴。接点1～4は各2穴、コイル5・6は各1穴。刻印と極性を照合。",
            "裏面の突出と床、C11～14の上部空間、配線固定、支柱の座面を無通電で確認。",
            "この図は取付確認用。配線、銅箔、穴加工にはKiCadの設計データを照合する。",
        ]
    ):
        label(c, 12, 111 - 10 * j, txt, 3.35, INK if j < 7 else ORANGE)
    c.showPage()

    sheet(c, 4, "放熱板　予備充電 W11・回生 RD1～4　t4", wide=True)
    c.saveState()
    c.translate(148.5, 104)
    profile(c, dxf / "spreader.dxf")
    for tag, (x, y) in radiator.CENTRES.items():
        gauge(c, x - 28.5, y - 30, 57, 60, tag)
    for name, (x, y) in radiator.THERMAL.items():
        label(c, x, y - 10, "裏面 " + name, 2.9, ORANGE, middle=True)
        label(c, x, y + 8, "4.7 Ω" if name == "TS5" else "2 Ω", 2.9, INK, middle=True)
    for tag, x in radiator.COUPLERS.items():
        gauge(c, x - 8.5, 22, 17, 31, "SM4" if tag == "stop_link" else "SM3")
    gauge(c, -2.5, 23, 5, 25, "")
    label(c, 0, 52, "NTC", 2.65, GREEN, middle=True)
    for tag, (x, y) in radiator.PASSAGES.items():
        label(c, x, y + 8.5, tag, 2.6, ORANGE, middle=True)
    c.restoreState()
    c.showPage()

    sheet(c, 5, "ガード　停止・リセット・始動ボタン　t2", wide=True)
    c.saveState()
    c.translate(148.5, 104)
    profile(c, dxf / "guard.dxf")
    c.setStrokeColor(HexColor(GREEN))
    c.setDash(1.5, 1)
    c.circle(*radiator.STOP, 22.5)
    for name, (x, y) in radiator.BUTTONS.items():
        c.circle(x, y, 5)
        label(c, x, y + 7.4, name.upper(), 2.5, GREEN, middle=True)
    label(c, 0, 19, "STOP", 3, ORANGE, middle=True)
    c.restoreState()
    c.showPage()
    steps = dxf.parent / "step/parts"
    crank_sheet(c, steps / "M02.step")
    shank_sheet(c, steps)
    plate_sheet(c, steps, dxf)
    tray_sheet(c, steps)
    bulk_sheet(c, steps)
    trial_sheet(c, dxf.parent / "tooling/step/parts")
    from build123d import import_step

    sheet(c, 12, "制御デッキ　基板取付部と配線穴", wide=True)
    label(c, 12, 178, "166 × 113.6。上から見て右が前。横ねじは X＝±34、Z＝21.35。端壁のXTは位置だけを示す。")
    c.saveState()
    c.translate(148.5, 103)
    projection(c, import_step(steps / "deck.step"), (0, 0, 1000), (0, 1, 0))
    for key, (x, y) in body.DECK_GLANDS.items():
        c.setStrokeColor(HexColor(ORANGE))
        c.circle(x, y, 7.2)
        label(c, x, y + (10 if y < 0 else -12), key + "  Ø13", 3, ORANGE, middle=True)
    for n, (x, y) in body.FEEDS.items():
        c.setStrokeColor(HexColor(ORANGE))
        dx, dy = body.FEED_HALF_X, body.FEED_HALF_Y
        c.roundRect(x - dx, y - dy, 2 * dx, 2 * dy, 0.9, stroke=1, fill=0)
        label(c, x + (10 if x > 0 else -10), y - 1.2, f"XT{n}", 3.1, ORANGE, middle=True)
    for tag, x, y in [("Hub", -49, 0), ("Pi 5 ＋ PD1", 44, 0), ("IMU", 0, 0)]:
        label(c, x, y, tag, 3.5, GREEN, middle=True)
    c.restoreState()
    label(c, 12, 31, "W12（−15, −44）、W19（−70, ＋46）。W12はC13の上を避け、中段の（−21, −44）へ戻す。", 3.4)
    label(c, 12, 23, "XTは端壁の結束穴に固定。横ねじは右前だけM3×22、他3本はM3×25。", 3.4)
    label(c, 12, 15, "HubはM3、IMUはM2.5。PD1はØ2.9の4穴に下からM2.5×10、L16支柱の上にPiをM2.5×5で固定。", 3.4)
    c.showPage()
    floor_sheet(c, steps)
    slot_sheet(c, dxf.parent)
    c.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("out/main"))
    parser.add_argument("--out", type=Path, default=Path("docs/main/fit.pdf"))
    parser.add_argument(
        "--font",
        type=Path,
        default=Path("/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"),
    )
    args = parser.parse_args()
    pdfmetrics.registerFont(TTFont("JP", str(args.font)))
    draw(args.out, args.root / "dxf")

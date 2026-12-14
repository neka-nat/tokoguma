"""Render the FL assembly guide and its inline diagrams from the installed CAD.

uv run --locked --with reportlab==5.1.3 python tools/leg_guide.py
"""

import argparse
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from tokoguma.params import STAND_HEIGHT, P


def export_leg(directory):
    """Use the same neutral pose as leg_module.glb, plus the FL end of the frame."""
    from build123d import Compound, Pos

    from tokoguma import interfaces, leg, parts_body
    from tokoguma.files import save_assembly
    from tokoguma.geom import box
    from tokoguma.kin import stand_pose
    from tokoguma.onboard.assembly import subassembly

    parts = leg.local(*stand_pose(STAND_HEIGHT))
    to_hip = Pos(-P.hip_x, -P.body.hip_y, 0)
    # Crop the integrated end wall after all mounting and machining features.
    wall = parts_body.body_half() & box(110, 127, -86, 86, -54, 87)
    parts["bulkhead"] = to_hip * wall
    for name, shape in interfaces.haa_components(1).items():
        parts[name] = to_hip * shape
    for name in ("foot", "rod"):
        group = parts.pop(name)
        for child in group.children:
            parts[child.label] = group.location * child
    # Separate the exposed dowel ends from the six screws in each output set.
    pin_volume = math.pi * (P.m.out_pin_d / 2) ** 2 * interfaces.PIN_PROJECTION
    for axis in ("HFE", "KFE", "HAA"):
        key = axis + "_M4"
        pins, screws = [], []
        for solid in parts.pop(key).solids():
            (pins if math.isclose(solid.volume, pin_volume) else screws).append(solid)
        if (len(screws), len(pins)) != (6, 3):
            raise ValueError(f"Check output hardware for {axis}")
        parts[key] = Compound(screws)
        parts[axis + "_pins"] = Compound(pins)
    save_assembly(directory, "FL", subassembly("leg_FL", parts), step=False)


INK = "#152f42"
TEAL = "#00695e"
GRAY = "#476174"
MUTED = "#97b0ba"
LINE = "#c4d6db"
PAPER = "#f1f6f7"
ORANGE = "#b44914"
WHITE = "#ffffff"


class Guide:
    """Landscape A4. Use mm from the top left, including the orthographic views."""

    def __init__(self, directory, output):
        self.path = directory
        self.c = Canvas(
            str(output), pagesize=landscape(A4), invariant=True, pageCompression=1
        )
        self.c.setTitle("tokoguma　左前脚の組立図")
        self.c.setAuthor("tokoguma")
        self.c.setCreator("tokoguma / tools/leg_guide.py")
        self.c.setSubject("RS02 左前脚の無通電仮組みと隔壁への取り付け")

    def text(self, x, y, s, size=3.9, color=INK, align="left", bold=False):
        font = "Helvetica-Bold" if bold and s.isascii() else "JP"
        length = pdfmetrics.stringWidth(s, font, size)
        x -= {"left": 0, "right": 1, "center": 0.5}[align] * length
        if x < 7 or x + length > 290 or not 7 <= y <= 205:
            raise ValueError((x, y, length, s))
        c = self.c
        c.saveState()
        c.setFillColor(HexColor(color))
        t = c.beginText(x, 210 - y)
        t.setFont(font, size)
        if bold and font == "JP":
            c.setStrokeColor(HexColor(color))
            c.setLineWidth(size * 0.027)
            t.setTextRenderMode(2)
        t.textOut(s)
        c.drawText(t)
        c.restoreState()

    def box(self, x, y, w, h, color):
        self.c.setFillColor(HexColor(color))
        self.c.rect(x, 210 - y - h, w, h, fill=1, stroke=0)

    def line(self, a, b, color=LINE, width=0.35, dash=False):
        c = self.c
        c.setDash([1.3, 1] if dash else [])
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(width)
        c.line(a[0], 210 - a[1], b[0], 210 - b[1])
        c.setDash([])

    def circle(self, xy, r, color, fill=None, width=0.45):
        c = self.c
        c.setLineWidth(width)
        c.setStrokeColor(HexColor(color))
        if fill:
            c.setFillColor(HexColor(fill))
        c.circle(xy[0], 210 - xy[1], r, stroke=1, fill=bool(fill))

    def arrow(self, a, b, color=TEAL):
        angle = math.atan2(b[1] - a[1], b[0] - a[0])
        for col, width in ((WHITE, 1.85), (color, 0.82)):
            self.line(a, b, col, width)
            for side in (-0.53, 0.53):
                end = (
                    b[0] - 3 * math.cos(angle + side),
                    b[1] - 3 * math.sin(angle + side),
                )
                self.line(b, end, col, width)

    def tag(self, target, x, y, label, sub="", align="center", color=INK):
        """White keyline keeps leaders visible over both the model and the page."""
        below = y > target[1]
        edge = (x, y - 5.2 if below else y + (8 if sub else 2.5))
        for col, width in ((WHITE, 1.08), (GRAY, 0.4)):
            self.line(edge, target, col, width)
        self.circle(target, 1.02, WHITE, TEAL, 0.36)
        self.text(x, y, label, 4.05, color, align, True)
        if sub:
            self.text(x, y + 5.5, sub, 3.42, GRAY, align)

    def view(self, name, x, y, scale=1, axes=()):
        """Return the projection for CAD-space leaders. Match Blender's orthographic camera."""
        w, h, origin, span, right, up = json.loads(
            (self.path / (name + ".json")).read_text()
        )

        def project(*point):
            offset = [i - j for i, j in zip(point, origin, strict=True)]
            a, b = (
                sum(i * j for i, j in zip(offset, axis)) * w / span
                for axis in (right, up)
            )
            return x + (w / 2 + a) * scale, y + (h / 2 - b) * scale

        for a, b in axes:
            self.line(project(*a), project(*b), MUTED, 0.36, True)
        self.c.drawImage(
            str(self.path / (name + ".png")),
            x,
            210 - y - h * scale,
            w * scale,
            h * scale,
            mask="auto",
        )
        return project

    def page(self, n, title, note):
        c = self.c
        if n > 1:
            c.showPage()
        c.bookmarkPage(str(n))
        c.addOutlineEntry(f"{n:02}　{title}", str(n))
        c.scale(mm, mm)
        c.setLineCap(1)
        c.setLineJoin(1)
        self.box(12, 8, 14, 12, TEAL)
        self.text(19, 16.35, f"{n:02}", 6.6, WHITE, "center", True)
        self.text(31, 17, title, 7.1, INK, bold=True)
        self.text(285, 12.5, "tokoguma    /    RS02", 4.2, TEAL, "right", True)
        self.text(285, 19, "左前脚  FL     ｜     無通電の仮組み", 3.5, GRAY, "right")
        self.line((12, 24), (285, 24), INK, 0.5)
        self.line((12, 195), (285, 195))
        self.text(12, 201.5, note, 3.32, GRAY)
        self.text(
            285, 201.5, f"単位 mm   ・   縮尺任意       {n} / 7", 3.32, GRAY, "right"
        )

    def step(self, x, y, title, *rows):
        self.text(x, y, title, 4.55, TEAL, bold=True)
        for i, row in enumerate(rows):
            self.text(x, y + 7 + i * 6.1, row, 3.85)

    def check(self, title, detail):
        self.box(12, 178, 273, 12, "#fff3e9")
        self.box(12, 178, 1.25, 12, ORANGE)
        self.text(17, 185.5, title, 4.0, ORANGE, bold=True)
        self.text(20 + pdfmetrics.stringWidth(title, "JP", 4), 185.5, detail, 3.9)

    def orientation(self):
        self.page(
            1,
            "左前脚の部品と向き",
            "脚を支持し、電源を隔離してから作業します。購入品とねじは簡略形状で、実機の組立は未検証です。",
        )
        self.box(12, 30, 81, 122, PAPER)
        self.text(17, 38, "組立後", 4.55, TEAL, bold=True)
        v = self.view("whole", 11, 35)
        self.tag(v(-87, 0, 0), 77, 39, "胴体側")
        self.tag(v(0, 124, 0), 25, 83, "外側")
        self.tag(v(-111, 77, -121), 76, 111, "レバー")
        self.text(17, 160, "取付位置", 3.65, GRAY, bold=True)
        for i, t in enumerate(("左前", "右前", "左後", "右後")):
            self.text(
                50 + i * 12, 160, t, 3.65, TEAL if i == 0 else INK, "center", True
            )
        self.line((12, 163), (93, 163))
        from tokoguma.assembly import LEG_CFG, LEGS

        yokes = ["L" if LEG_CFG[name][0] == 1 else "R" for name in LEGS]
        shanks = [name[1] for name in LEGS]
        for j, (title, row) in enumerate((("内ヨーク", yokes), ("下腿", shanks))):
            self.text(17, 169 + j * 7, title, 3.85)
            for i, value in enumerate(row):
                self.text(
                    50 + 12 * i,
                    169 + j * 7,
                    value,
                    4,
                    TEAL if i == 0 else INK,
                    "center",
                    True,
                )
        self.text(
            12, 187, "後脚は内ヨークと下腿の左右記号が逆です。", 3.65, ORANGE, bold=True
        )
        self.text(102, 35, "分解図", 4.55, TEAL, bold=True)
        self.text(285, 35, "内側から外側へ配置", 3.65, GRAY, "right")
        v = self.view(
            "apart",
            99,
            39,
            axes=[
                ((0, -117, 0), (0, 280, 0)),
                ((-20, 151, 34), (-20, 269, 34)),
                ((-91, 57, -155), (-91, 57, -223)),
            ],
        )
        self.tag(v(31, -117, -19), 130, 96, "内ヨーク L", "HAA・HFE   p.2")
        self.tag(v(-37, 53, -60), 165, 114, "大腿", "M01   p.2")
        self.tag(v(-45, 151, -7), 206, 48, "ロッド", "PHS6   p.4")
        self.tag(v(23, 262, 42), 242, 106, "外ヨーク", "KFE・M04   p.3")
        self.tag(v(-64, 61, -268), 229, 153, "下腿 L", "M03・足先   p.5")
        self.tag(v(-91, 73, -223), 157, 142, "膝軸  p.6")
        self.tag(v(0, 57, -376), 166, 176, "足先")
        self.text(
            102,
            188,
            "隔壁へ取り付けるのは脚を組んだ後です。HAA側のM01と固定ねじは p.7 を参照。",
            3.8,
            TEAL,
            bold=True,
        )

    def inner(self):
        self.page(
            2,
            "内ヨークにモータと大腿を取り付ける",
            "M01は大腿と隔壁に各1個使います。ねじとピンのモータ内部に入る部分は省略しています。",
        )
        v = self.view("motors", 10, 27)
        self.tag(v(-87, 0, 0), 25, 96, "HAA", "出力は胴体側")
        self.tag(v(4, -99, 37), 134, 38, "上側の端子")
        self.tag(v(0, -106, 0), 122, 96, "HFE", "出力は外側")
        self.arrow(v(0, -57, 0), v(0, -14, 0))
        self.step(
            165,
            37,
            "1　内ヨーク L にHAAを固定する",
            "HAAの出力面を胴体へ向け、丸い開口に合わせます。",
            "端子が上下を向くようにそろえます。",
        )
        self.step(
            165,
            64,
            "2　HFEを内ヨークに入れる",
            "HFEは出力面を大腿へ向けて取り付けます。",
            "HAA・HFEの固定面には、ボタンM3×10を各9本。",
            "ブリッジ両端のM3インサートも先に入れます。",
        )
        self.line((12, 107), (285, 107))
        v = self.view("hub", 9, 109, 0.84, [((0, 45, 0), (0, 267, 0))])
        self.tag(v(6, 75, 10), 79, 119, "ピン 3本")
        self.tag(v(12, 111, 5), 78, 167, "M01")
        self.tag(v(-1, 160, 15), 98, 118, "大腿")
        self.tag(v(-5, 214, 19), 122, 119, "M3×10")
        self.tag(v(0, 260, -12), 143, 167, "M4×16")
        self.step(
            165,
            119,
            "3　大腿にM01をはめる",
            "二面幅を合わせ、大腿側から六角穴付M3×10を4本。",
            "外径6、厚さ0.5の座金を各1枚入れます。",
        )
        self.step(
            165,
            145,
            "4　HFEの出力面に合わせる",
            "Ø4×10のピン3本とM01の止まり穴を合わせます。",
            "大腿側からM4×16を6本、外径8、厚さ0.8の座金と",
            "一緒に取り付けます。",
        )
        self.check(
            "座面の確認",
            "M01が浮く場合は、ねじで引き込まずに二面幅とピンの出代を測ります。隔壁側の保持ねじはM3×16です。",
        )

    def outer(self):
        self.page(
            3,
            "外ヨークにM04とクランクを取り付ける",
            "M02の座ぐり深さは3.3。ねじ頭の高さと大腿との隙間は原寸照合図の6枚目で確認します。",
        )
        v = self.view("outside", 14, 24, 1, [((0, -109, 0), (0, 222, 0))])
        self.tag(v(0, -102, -12), 34, 107, "M4×14", "6本")
        self.tag(v(-20, -44, 27), 60, 38, "M02", "クランク")
        self.tag(v(6, 6, -10), 94, 107, "Ø4×10", "ピン 3本")
        self.tag(v(-12.5, 42, 34), 102, 36, "M3×10", "9本")
        self.tag(v(30, 80, -23), 152, 110, "外ヨーク")
        self.tag(v(0, 145, -43), 194, 110, "M04  厚さ1")
        self.tag(v(3, 221, -12), 254, 104, "KFE", "出力は内側")
        self.arrow((228, 68), (214, 69.5))
        self.line((12, 117), (285, 117))
        v = self.view("plate", 9, 118, 0.75)
        for angle in P.leg.bridge_bolt_angles:
            a = math.radians(angle)
            r = P.leg.bridge_bolt_r
            point = v(r * math.cos(a), 83, r * math.sin(a))
            self.circle(
                point,
                1.64,
                WHITE,
                ORANGE if angle in P.leg.bridge_insert_angles else INK,
                0.32,
            )
        self.step(
            67,
            127,
            "1　平らな面にM04を重ねる",
            "切欠きを上の配線溝、放熱片を下に。",
            "KFE用の9穴を合わせ、内側から",
            "ボタンM3×10を9本通します。",
        )
        self.text(67, 155, "上の弧はブリッジ用の6穴", 3.95, INK, bold=True)
        for y, col, row in (
            (162, ORANGE, "両端2穴　M3×45＋インサート"),
            (169, INK, "中央4穴　M3×50＋座金＋ナット"),
        ):
            self.circle((69, y - 1.3), 1.45, col, col)
            self.text(73, y, row, 3.7)
        self.line((144, 122), (144, 172))
        self.step(
            151,
            127,
            "2　KFEにM02を付ける",
            "位置決めピン3本を合わせ、",
            "座ぐりを内側に向けます。",
            "東工舎SSSボタンM4×14と",
            "外径8、厚さ0.8の座金を各6個。",
            "腕の先のM5穴にロッドを付けます。",
        )
        v = self.view("arm", 222, 118, 0.84)
        self.tag(v(-20, 68, 34), 279, 125, "M5穴")
        self.check(
            "閉じる前に",
            "次のページでロッドをM02に取り付けます。ここではブリッジの6本をまだ締めません。",
        )

    def links(self):
        self.page(
            4,
            "ロッドを先に取り付けてヨークを閉じる",
            "段付きねじはNBK SBSM-M5-6-10。平滑部Ø6×10で球幅9を受けます。M5のねじ谷の疲労と緩みは未検証です。",
        )
        self.step(
            12,
            34,
            "1　治具J02でロッドの長さを合わせる",
            "両端は右ねじです。M6ナットを入れ、PHS6を",
            "両側から約10ずつねじ込みます。ナットを固定し、",
            "球の向きと穴の中心間距離をもう一度確認します。",
        )
        self.view("rod", 118, 32)
        for x in (134, 262):
            self.line((x, 32), (x, 49), GRAY, 0.36, True)
        self.line((134, 33), (262, 33), GRAY)
        self.box(182, 29, 32, 8, WHITE)
        self.text(198, 34.5, "芯間 180", 4.25, TEAL, "center", True)
        self.text(134, 61, "下腿側  M03", 3.85, INK, "center", True)
        self.text(198, 61, "M6×1  寸切り L140", 3.85, GRAY, "center")
        self.text(262, 61, "上側  M02", 3.85, INK, "center", True)
        self.line((12, 66), (285, 66))
        self.text(12, 75, "2　段付きねじを内側から通す", 4.55, TEAL, bold=True)
        self.text(12, 82, "ねじ頭 → PHS6の球 → 座金 → M02 の順です。", 3.82)
        v = self.view("rodtop", 6, 92, 0.86, [((-20, -16, 34), (-20, 75, 34))])
        self.tag(v(-20, -11, 34), 26, 138, "段付きねじ")
        self.tag(v(-20, 29, 39), 48, 98, "PHS6")
        self.tag(v(-20, 54, 38), 71, 95, "座金 1.6")
        self.tag(v(-15, 72, 21), 103, 144, "M02")
        self.view("joint", 100, 85, 0.83)
        self.text(132, 155, "内側から見た取付後", 3.55, GRAY, "center")
        self.text(12, 164, "座金を球とクランクの間に入れます。ねじ先の突出、", 3.83)
        self.text(
            12, 170, "球の首振り、締結後の緩みを確認し、合いマークを付けます。", 3.83
        )
        self.line((169, 71), (169, 172))
        self.text(176, 75, "3　外ヨークを内ヨークに合わせる", 4.55, TEAL, bold=True)
        v = self.view("close", 174, 79, 0.78)
        self.arrow(v(0, 140, 49), v(0, 62, 49))
        self.tag(v(-53, 170, -20), 235, 138, "ロッド")
        self.text(176, 150, "上の配線溝をそろえ、外側から6本を入れます。", 3.8)
        self.text(176, 157, "両端はM3×45を2本。中央はM3×50を4本、", 3.8)
        self.text(176, 164, "内側に外径7、厚さ0.5の座金とナットを使います。", 3.8)
        self.check(
            "向きの確認",
            "反対側のロッド端は下腿のM03に接続します。ねじ頭と座金の向きは上下とも同じです。",
        )

    def shank(self):
        self.page(
            5,
            "下腿のレバーと足先を組む",
            "左前脚はプレート06のshank_Lを使います。原寸照合図7枚目で向きと寸法を確認します。",
        )
        self.step(
            12,
            35,
            "1　M03を下腿の外側から入れる",
            "レバー先端の六角座にM03のつばを収めます。反対側からロッド端を合わせます。",
        )
        v = self.view("pin", 15, 53, 0.94, [((-112, -15, -120.5), (-112, 109, -120.5))])
        self.tag(v(-112, -12, -120), 32, 110, "段付きねじ", "頭は内側")
        self.tag(v(-112, 31, -116), 50, 71, "PHS6")
        self.tag(v(-112, 55, -117), 101, 62, "座金 1.6")
        self.tag(v(-110, 76, -119), 128, 67, "六角座")
        self.tag(v(-112, 102, -118), 153, 115, "M03", "つばは外側")
        self.arrow((137, 80), (128, 79))
        self.step(
            12,
            149,
            "2　ロッドの下端をM03に固定する",
            "上端と同じ向きで段付きねじを球と座金に通し、M03にねじ込みます。",
            "M03が浮いていないか、球が首を振れるかを確認します。",
        )
        self.line((173, 30), (173, 172))
        self.step(
            181,
            35,
            "3　厚さ3の座を挟んで足先を付ける",
            "下腿の先端にM6インサートを入れます。",
        )
        v = self.view("foot", 184, 49, 1.03)
        self.tag(v(0.3, 58, -310), 210, 71, "M6インサート", "長さ12.7")
        self.tag(v(13, 58, -330), 254, 121, "座  厚さ3", "内径6.4・外径20")
        self.tag(v(28, 58, -358), 237, 144, "足先ゴム")
        self.arrow((205, 117), (216, 98))
        self.text(181, 157, "足先はNOK RE4008A5の候補形状です。", 3.85)
        self.text(181, 164, "ねじの出代と底付きを現物で確認します。", 3.85)
        self.check(
            "M03の取付面と下腿の寸法",
            "通し穴はØ10.2、六角座の二面幅は14.3。樹脂単体の全長は219、膝軸中心から足先の取付面までは167です。",
        )

    def knee(self):
        self.page(
            6,
            "膝の軸受とシムを並べて軸を通す",
            "608ZZは内径8、外径22、幅7。カラーとシムは内径8、外径12です。シム厚は実測で選別します。",
        )
        self.text(12, 34, "内側　ねじ頭", 4.1, TEAL, bold=True)
        self.text(285, 34, "外側　ナット", 4.1, TEAL, "right", True)
        self.arrow((75, 32.5), (222, 32.5))
        self.text(148, 30.5, "膝軸を通す向き", 3.8, TEAL, "center", True)
        v = self.view("stack", 16, 38, 1, [((-91.52, -62, -155), (-91.52, 175, -155))])
        for y, x, h, t in [
            (-33, 47, 83, "M8×50 半ねじ"),
            (13.25, 84, 46, "シム 0.5"),
            (36, 110, 88, "608ZZ"),
            (57.5, 143, 46, "カラー 4"),
            (79, 172, 88, "608ZZ"),
            (98.75, 185, 48, "シム 0.5"),
            (112.5, 213, 91, "シム 1.0"),
            (137.8, 236, 49, "平座金 1.6"),
            (160.6, 263, 92, "M8ナット"),
        ]:
            self.tag(v(-91.52, y, -151 if h < 55 else -159), x, h, t)
        self.line((12, 97), (285, 97))
        self.text(12, 106, "1　大腿の両側から608ZZを入れる", 4.18, TEAL, bold=True)
        self.view("forkopen", 13, 111, 0.82)
        self.text(12, 165, "軸受の間にカラーを入れます。", 3.78)
        self.text(12, 171, "シムは内側に1枚、外側に2枚です。", 3.78)
        self.text(98, 106, "2　下腿の二股に大腿を収める", 4.18, TEAL, bold=True)
        self.text(145, 119, "フォーク内幅 20.0", 3.95, INK, "center", True)
        x = 109
        for width, col in [
            (2.5, INK),
            (0.5, "#eeab3e"),
            (7, "#93cfc8"),
            (4, "#abc2d2"),
            (7, "#93cfc8"),
            (0.5, "#eeab3e"),
            (1, "#eeab3e"),
            (2.5, INK),
        ]:
            self.box(x - 0.06, 127, width * 3 - 0.17, 15, col)
            if width in (7, 4):
                self.text(x + width * 1.5, 136, str(width), 4.4, INK, "center", True)
            x += width * 3
        for x in (116.5, 176.5):
            self.line((x, 121), (x, 126), GRAY)
        self.line((116.5, 123), (176.5, 123), GRAY)
        self.text(112, 148, "内頬", 3.6, GRAY, "center")
        self.text(146, 148, "内輪とカラー", 3.6, TEAL, "center")
        self.text(180, 148, "外頬", 3.6, GRAY, "center")
        self.text(98, 165, "内輪だけを押さえ、シールドを避けます。", 3.78)
        self.text(98, 171, "0.5＋7＋4＋7＋0.5＋1.0 ＝ 20.0", 3.78)
        self.text(201, 106, "3　外側でナットを仮締めする", 4.18, TEAL, bold=True)
        v = self.view("fork", 211, 110, 0.60)
        self.tag(v(-91, 85, -155), 265, 148, "外側")
        self.text(201, 165, "外径16の平座金はナットの下だけです。", 3.78)
        self.text(201, 171, "平滑部で内輪2個を受けます。", 3.78)
        self.check(
            "仮締めの前後",
            "軸方向のガタと回転抵抗を比べます。頬が曲がる場合や、軸受の外輪が動く場合は作業を止めて座を見直します。",
        )

    def body(self):
        self.page(
            7,
            "隔壁にM01を固定して脚を取り付ける",
            "先に20角フレーム4本と前後のボディを組みます。図は端面のみ。機体と脚を別々に支え、電源板とデッキの前に取り付けます。",
        )
        v = self.view("wall", 21, 24, 1, [((-383, 0, 0), (-83, 0, 0))])
        self.tag(v(-370, -6, -10), 37, 108, "M4×16", "6本")
        self.tag(v(-323, -14, 14), 66, 45, "M3×16", "4本")
        self.tag(v(-258, -32, 37), 83, 33, "ボディ端面")
        self.tag(v(-188, 4, -14), 140, 105, "M01", "隔壁側")
        self.tag(v(-136, -10, 6), 157, 50, "Ø4×10", "ピン 3本")
        self.tag(v(-87, 1, -3), 191, 109, "HAAの出力面")
        self.arrow((261, 39), (225, 39))
        self.text(243, 35, "脚を胴体側へ", 3.75, TEAL, "center", True)
        self.line((12, 119), (285, 119))
        self.step(
            12,
            130,
            "1　隔壁にM01をはめる",
            "隔壁の外側から二面幅を合わせ、",
            "内側からM3×16を4本入れます。",
            "座金は外径6、厚さ0.5です。",
        )
        v = self.view("retained", 87, 125, 0.60)
        for angle in (45, 135, 225, 315):
            a = math.radians(angle)
            self.circle(
                v(-110, 20 * math.sin(a), 20 * math.cos(a)), 2.16, WHITE, None, 0.32
            )
        self.text(110.5, 173, "隔壁の内側　白丸がM3", 3.48, GRAY, "center")
        self.step(
            143,
            130,
            "2　HAAに接続する",
            "位置決めピン3本とM01の穴を合わせ、",
            "胴体内側からM4×16を6本入れます。",
            "座金は外径8、厚さ0.8です。",
            "座面の浮きと端子周りの隙間を確認します。",
        )
        self.view("mounted", 227, 118, 0.60)
        self.text(260, 173, "左前脚を付けた状態", 3.48, GRAY, "center")
        self.check(
            "残りの3脚へ",
            "ピンの底付きとねじの掛かりを現物で確認し、左右の組み合わせは1ページで再確認します。締付け条件は実物で決めます。",
        )

    def save(self):
        self.orientation()
        self.inner()
        self.outer()
        self.links()
        self.shank()
        self.knee()
        self.body()
        self.c.save()


def publish(work, out):
    pdf = work / "leg-assembly.pdf"
    Guide(work, pdf).save()
    # Render the actual print pages for Markdown to avoid two sets of callouts.
    subprocess.run(
        ["pdftoppm", "-png", "-scale-to", "1650", str(pdf), str(work / "leg")],
        check=True,
    )
    images = sorted(work.glob("leg-*.png"))
    if len(images) != 7:
        raise ValueError("Expected seven leg assembly sheets")
    (out / "img").mkdir(parents=True, exist_ok=True)
    for i, image in enumerate(images, 1):
        shutil.copyfile(image, out / "img" / f"leg-{i:02}.png")
    shutil.copyfile(pdf, out / pdf.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("docs/main"))
    parser.add_argument(
        "--font",
        type=Path,
        default=Path("/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf"),
    )
    parser.add_argument("--blender", default="blender")
    args = parser.parse_args()
    pdfmetrics.registerFont(TTFont("JP", str(args.font)))
    renderer = Path(__file__).with_name("render_leg.py").resolve()
    # Keep the workspace visible to Blender even with a sandboxed /tmp.
    scratch = Path("out/.render").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as temp:
        work = Path(temp)
        export_leg(work)
        subprocess.run(
            [
                args.blender,
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "-P",
                str(renderer),
                "--",
                str(work),
                "8",
                "20",
            ],
            check=True,
        )
        publish(work, args.out)


if __name__ == "__main__":
    main()

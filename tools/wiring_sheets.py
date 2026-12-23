"""Printable assembly views and end-to-end wiring schedule from installed datums."""

import argparse
import html
from collections import defaultdict
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from tokoguma import body, harness
from tokoguma.onboard import pdb1, pwr1, radiator, wiring

INK, DIM, RULE = "#102f45", "#425f72", "#c2d2da"
MINT, TEAL, BLUE = "#e3f5f2", "#006d63", "#195984"
AMBER, RUST, GRAY, WHITE = "#fff0db", "#ac3e17", "#eef4f7", "#ffffff"
PAGES = 9


class Drawing:
    """Millimetres from the top left. Share the overview with the web manual."""

    def __init__(self, path):
        self.c = Canvas(str(path), pagesize=landscape(A4), invariant=True)
        self.c.setTitle("tokoguma | 電装組立図・結線表")
        self.svg = []
        self.number = 0

    def rect(self, x, y, w, h, fill, radius=0):
        self.c.setFillColor(HexColor(fill))
        self.c.roundRect(x, 210-y-h, w, h, radius, stroke=0, fill=1)
        if self.number == 1:
            self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"/>')

    def path(self, pts, color, width=0.45, fill=False):
        p = self.c.beginPath()
        p.moveTo(pts[0][0], 210-pts[0][1])
        for x, y in pts[1:]:
            p.lineTo(x, 210-y)
        if fill:
            p.close()
        self.c.setLineWidth(width)
        self.c.setStrokeColor(HexColor(color))
        self.c.setFillColor(HexColor(color))
        self.c.drawPath(p, fill=int(fill), stroke=int(not fill))
        if self.number == 1:
            data = " ".join(f"{x},{y}" for x, y in pts)
            attrs = f'fill="{color}"' if fill else f'fill="none" stroke="{color}" stroke-width="{width}"'
            self.svg.append(f'<polyline points="{data}" {attrs}/>')

    def text(self, x, y, txt, size=3.3, color=INK, *, center=False, limit=285):
        width = pdfmetrics.stringWidth(txt, "JP", size)
        a = x - (width / 2 if center else 0)
        if width > limit or a < 4 or a + width > 294:
            raise ValueError(f"label at {x}, {y}: {txt} ({width:g} mm)")
        self.c.setFillColor(HexColor(color))
        self.c.setFont("JP", size)
        self.c.drawString(a, 210 - y, txt)
        if self.number == 1:
            anchor = "middle" if center else "start"
            self.svg.append(
                f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
                f'fill="{color}">{html.escape(txt)}</text>'
            )

    def dot(self, x, y, r=1.1, color=TEAL):
        self.c.setFillColor(HexColor(color))
        self.c.circle(x, 210 - y, r, fill=1, stroke=0)
        if self.number == 1:
            self.svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>')

    def page(self, title, note):
        self.number += 1
        self.c.scale(mm, mm)
        self.c.bookmarkPage(str(self.number))
        self.c.addOutlineEntry(title, str(self.number))
        self.rect(0, 0, 297, 210, WHITE)
        self.rect(12, 10, 2, 12, TEAL)
        self.text(18, 12, "TOKOGUMA   /   PWR1 r0.5   +   PDB1 r0.6", 3.1, TEAL)
        self.text(18, 21.8, title, 6)
        self.text(242, 13, f"電装図   {self.number:02} / {PAGES:02}", 3.5, DIM)
        self.text(242, 21, "無通電の組立照合用", 3.5, RUST)
        self.rect(12, 27, 273, 0.3, RULE)
        self.text(12, 34, note, 3.35, DIM)
        self.rect(12, 193, 273, 0.25, RULE)
        self.text(12, 200, "10S   /   設計照合用　　電池・全外部電源を隔離し、各区間の残留電圧と抵抗の温度を確認する。", 3.15, RUST)
        self.text(235, 200, "ハードウェア未試験", 3.15, DIM)

    def export_svg(self, path):
        head = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 297 210" width="1485" height="1050"
    role="img" aria-labelledby="title" font-family="'IPA Gothic','Noto Sans CJK JP','Yu Gothic',sans-serif">
<title id="title">電池からPWR1・中段PDB1・4脚までの電源系統</title>"""
        path.write_text("\n".join([head, *self.svg, "</svg>", ""]), encoding="utf-8")


def overview(d):
    d.page("電源と停止回路のつながり", "主電源の＋側と制御信号を示す。戻りの0 Vは共通。保護付き電池の回生吸収は計算に含めない。")

    def unit(x, y, w, title, note, fill=GRAY, key=INK):
        d.rect(x, y, w, 18, fill, 1.5)
        d.text(x+w/2, y+7.5, title, 3.6, key, center=True, limit=w-1)
        d.text(x+w/2, y+14, note, 2.9, DIM, center=True, limit=w-1)

    def arrow(x, y, color=INK):
        d.path([(x-2.4, y-1.3), (x, y), (x-2.4, y+1.3)], color, fill=True)

    d.text(12, 44, "01  駆動電源", 3.9, BLUE)
    d.text(211, 44, "脚別ヒューズの下流で回生を消費", 3.25, RUST)
    unit(12, 49, 39, "10S1P  4.5 Ah", "BMS ＋ FMAIN候補20 A")
    unit(61, 49, 45, "PWR1  J1", "逆流対策・電流・U13監視")
    unit(121, 49, 23, "K1", "主接点 A", MINT, TEAL)
    unit(159, 49, 23, "K2・RS2", "主接点 B", MINT, TEAL)
    unit(198, 49, 36, "F1～4", "各5 A・J3～6")
    unit(246, 49, 39, "PDB1  ×4区画", "Jx01 → Jx02 → 脚", MINT, TEAL)
    for left, right, name in [(51, 61, "W10"), (106, 121, "VB"), (144, 159, "MID"), (182, 198, "BUS"), (234, 246, "XT")]:
        d.path([(left, 58), (right, 58)], BLUE, 0.75)
        d.text((left+right)/2, 55, name, 2.8, BLUE, center=True)
        arrow(right, 58, BLUE)
    d.dot(151, 58, 1, BLUE)
    d.dot(190, 58, 1, BLUE)
    d.path([(151, 58), (151, 89), (155, 89)], TEAL, 0.65)
    unit(155, 80, 31, "K3 ＋ W11", "予備充電 4.7 Ω", MINT, TEAL)
    d.path([(186, 89), (190, 89), (190, 58)], TEAL, 0.65)
    d.text(170.5, 104, "終盤だけW11と並列に補助回路", 2.9, TEAL, center=True)
    d.dot(216, 67, 0.8, BLUE)
    d.path([(216, 67), (216, 80)], BLUE)
    unit(198, 80, 36, "C11～14", "1.5 mF ＋ 10 kΩ")
    d.path([(265, 67), (265, 80)], RUST, 0.65)
    unit(246, 80, 39, "Jx03 → RDx", "回生抵抗 2 Ω", AMBER, RUST)
    d.text(242, 104, "XTの脚側にも各1.2 mFと10 kΩ。x は1～4。", 2.9, DIM, center=True)

    d.dot(113, 58, 1, BLUE)
    d.path([(113, 58), (113, 75), (16, 75), (16, 120), (22, 120)], BLUE)
    d.text(22, 85, "02  K1より手前の制御電源", 3.9, BLUE)
    unit(22, 91, 39, "F5  3.15 A・J7", "W12 → PDB1 J1")
    d.path([(16, 100), (22, 100)], BLUE)
    d.dot(16, 100, 0.85, BLUE)
    unit(68, 91, 41, "PDB1  12 V", "U2 → J2 → W13")
    unit(114, 91, 31, "PD1", "USB-C → Pi")
    d.path([(109, 100), (114, 100)], BLUE)
    arrow(114, 100, BLUE)
    d.path([(61, 100), (68, 100)], BLUE)
    arrow(68, 100, BLUE)
    unit(22, 111, 39, "F6  1 A", "U3 → 12 V")
    unit(68, 111, 41, "U4  5 V", "監視回路専用")
    d.path([(61, 120), (68, 120)], BLUE)
    arrow(68, 120, BLUE)
    d.text(121, 117, "駆動を切ってもPiとPWR1の監視回路には電圧が残る。", 3.5, RUST)
    d.text(121, 125, "W10の着脱条件はパック出力停止、両側の無電圧・無電流。実電池の接続は保留。", 3.2, DIM)

    d.text(12, 142, "03  停止・復帰と始動", 3.9, BLUE)
    unit(12, 147, 79, "J8  W16   /   停止ボタン 2NC", "接点AでK1、接点BでK2・K3のコイル給電を遮断", AMBER, RUST)
    unit(97, 147, 74, "J9  W18   /   RESET → START", "NTCと常閉TS×5を別々に監視。")
    unit(178, 147, 49, "J10  W19   /   Pi", "監視信号と準備完了の返信")
    unit(233, 147, 52, "U5～9・13～17", "監視・保持と試験負荷", MINT, TEAL)
    d.text(12, 176, "停止を解除しただけでは再始動しない。駆動電源の準備完了とモータの動作指令は別。", 3.9, TEAL)
    d.text(12, 183, "K1～3は各2接点を直列。接点の溶着、分岐の残留電圧、遮断中の発電、応答時間と安全性能は実機で未確認。", 3.2, DIM)
    d.text(12, 189, "K2はRS2で起動時に3回電流を確認。U17はK3解除後に中点電圧を監視。片極だけの開放は見逃し得る。", 3.2, DIM)
    d.c.showPage()

def heading(d, x, y, title):
    d.text(x, y, title, 4.15, TEAL)


def notes(d, x, y, rows, delta=7, size=3.35, limit=111):
    for i, text in enumerate(rows):
        d.text(x, y + i*delta, text, size, limit=limit)


def lower(d):
    d.page("下段  /  PWR1 の向きと配線", "機体に載せた部品面。右が前 ＋X、上が左 ＋Y。橙の四角が1番。コネクタは基板側から見た穴位置を示す。")
    cx, cy, scale = 93, 99, 0.91

    def pos(x, y):
        return cx + scale*x, cy - scale*y

    d.path([pos(x, y) for x, y in pwr1.OUTLINE], GRAY, fill=True)
    d.path([pos(x, y) for x, y in (*pwr1.OUTLINE, pwr1.OUTLINE[0])], DIM, 0.35)
    for x, y in pwr1.MOUNTS:
        d.dot(*pos(x, y), 2.2, DIM)
        d.dot(*pos(x, y), 1.5, WHITE)
    for n, description in enumerate(("主接点 A", "主接点 B", "予備充電"), 1):
        p = pwr1.LAYOUT[f"K{n}"]
        x, y = pos(p.x, p.y)
        d.rect(x-22, y-18, 44, 36, INK, 1.4)
        d.text(x, y-2, f"K{n}", 6, WHITE, center=True)
        d.text(x, y+6, description, 3.45, WHITE, center=True)
    for n in range(11, 15):
        p = pwr1.LAYOUT[f"C{n}"]
        x, y = pos(*p.point(3.75, 0))
        d.dot(x, y, 8, RULE)
        d.text(x, y+1.3, f"C{n}", 3.35, INK, center=True)
    for n in range(1, 7):
        p = pwr1.LAYOUT[f"F{n}"]
        x, y = pos(p.x, p.y)
        d.text(x, y+1, f"F{n}", 3, TEAL, center=True)
    for ref, pin, x, y, _ in pwr1.bores():
        if not ref.startswith("J") or pin == 0:
            continue
        q, z = pos(x, y)
        w = 1.5 if int(ref[1:]) <= 6 else 0.98
        if pin == 1:
            d.rect(q-w, z-w, 2*w, 2*w, RUST)
        else:
            d.dot(q, z, w, DIM if pwr1.LAYOUT[ref].pins()[pin] != "NC" else RULE)
    labels = [
        (1, 67, 38), (2, -82.5, 0), (7, 11, 39), (8, -25, 39), (9, -44, 39), (10, -69, 39), (11, -67, 24)
    ]
    for n, x, y in labels:
        d.text(*pos(x, y), f"J{n}", 3.4, BLUE, center=True)
    for n, leg in enumerate(pdb1.LEGS, 1):
        p = pwr1.LAYOUT[f"J{n+2}"]
        x, _ = pos(p.x, 0)
        d.text(x, 157, f"J{n+2}  /  {leg}", 3.55, BLUE, center=True)
    d.text(14, 42.2, "PWR1   174 × 112   t2　　前方 →", 3.6, BLUE)
    heading(d, 181, 45, "直付けの電力線")
    notes(d, 181, 53, [
        "J1  W10　  1 電池＋　　2 電池−",
        "J2  W11　  1 PRE　　  2 BUS",
        "J3～6　　  1 脚電源＋　2 戻り",
        "下段のF側にXT1～4を取り付ける。",
        "J2の2本を電池の0 Vに接続しない。",
    ])
    heading(d, 181, 92, "差込式の配線")
    notes(d, 181, 100, [
        "J7　 W12　 2極 VH → 中段J1",
        "J8　 W16　 4極 XH → 停止2回路",
        "J9　 W18　 7極 XH → 操作・温度",
        "J10　W19　 6極 XH → Pi。3・4は空き。",
        "J11　ISP　 機体配線なし。治具専用。",
    ])
    heading(d, 181, 140, "取付前に確認")
    notes(d, 181, 148, [
        "裏面のQ6・Q10、F7、U9、RS2と試験負荷を床から絶縁。",
        "電解コンデンサの上5 mmは空ける。",
    ])
    d.rect(12, 165, 273, 22, MINT, 1.5)
    d.text(16, 173.7, "M3絶縁両メス L6  ×6　　全6か所とも、上は基板から M3×4、下は共通ボディの床 t4 から M3×6。", 3.4)
    d.text(16, 182, "基板下面 Z＝−40。配線前に原寸図3枚目で全穴と部品の向きを照合し、実物のリードの突出とねじ先の隙間を確認する。", 3.2, DIM)
    d.c.showPage()


def middle(d):
    d.page("中段  /  PDB1 と各脚の対応", "機体上面から。右が前。銅箔は4つの区画に分かれる。上流のPWR1で電源を共有する。橙の四角は1番。")
    def pos(x, y):
        return 94 + 0.75*x, 110 - 0.75*y

    d.path([pos(x, y) for x, y in pdb1.OUTLINE], GRAY, fill=True)
    d.path([pos(x, y) for x, y in (*pdb1.OUTLINE, pdb1.OUTLINE[0])], DIM, 0.35)
    for x, y in pdb1.MOUNTS + pdb1.LOGIC + pdb1.PASSAGES:
        d.dot(*pos(x, y), 4.88 if (x, y) in pdb1.PASSAGES else 1.45, WHITE)
    for (x, y), label, lead in zip(pdb1.PASSAGES, ("H9", "H10"), ("W12", "W13"), strict=True):
        hx, hy = pos(x, y)
        d.text(hx, hy + 1, label, 2.8, BLUE, center=True)
        d.text(hx + 4 if lead == "W12" else hx, hy + 9, lead, 3.2, BLUE, center=True)
    for i, pair in enumerate(pdb1.CTRL_THT["J1"]):
        x, y = pos(*pdb1.control(*pair))
        if not i:
            d.rect(x-1, y-1, 2, 2, RUST)
        else:
            d.dot(x, y, 1, DIM)
    d.text(x, 115, "J1", 3.4, BLUE, center=True)
    x, y = pos(*pdb1.control(*pdb1.CTRL_SMD["J2"][:2]))
    d.rect(x-3, y-5, 6, 10, WHITE)
    d.rect(x-2.5, y+1.5, 2, 2, RUST)
    d.dot(x+1.5, y+2.5, 1, DIM)
    d.text(x, 126, "J2", 3.4, BLUE, center=True)
    d.text(94, 107, "12 V", 4.5, TEAL, center=True)
    routes = {r.name: r for r in wiring.fixed()}
    for name, lx, ly in (("W11", 81, 165), ("W16", 110, 75), ("W18", 78, 75)):
        pts = [pos(x, y) for x, y, z in routes[name].points if pdb1.TOP < z < radiator.SPREADER]
        d.c.saveState()
        d.c.setDash(1.7, 1.0)
        d.path(pts, BLUE, 0.65)
        d.c.restoreState()
        d.text(lx, ly, name, 3.4, BLUE, center=True)
    for n, leg in enumerate(pdb1.LEGS, 1):
        sx, sy = (1 if n <= 2 else -1), (1 if n in (1, 4) else -1)
        plus, minus, _ = pdb1.reservoir(n)
        x, y = pos((plus[0] + minus[0]) / 2, plus[1])
        d.dot(x, y, 6.85, MINT)
        d.text(x, y + 1, f"C{n}06", 3.1, TEAL, center=True)
        d.text(x+sx*3, y+4.9, "＋", 3, RUST, center=True)
        x, y = pos(43*sx, 27*sy)
        d.text(x, y, leg, 5.5, TEAL, center=True)
        d.text(x, y+6, f"RD{n}", 3.1, DIM, center=True)
        for j, pair in enumerate(pdb1.terminals(n), 1):
            x, y = pos(*pdb1.channel(n, *pair[0]))
            d.rect(x-1.5, y-1.5, 3, 3, RUST)
            d.dot(*pos(*pdb1.channel(n, *pair[1])), 1.5, DIM)
            label_y = y + 1.1 + (3.3*sy if j == 2 else 0)
            d.text(x-(10 if j != 3 else 14.5)*sx, label_y, f"J{n}0{j}", 3.15, INK, center=True)
        x, y = pos(*body.FEEDS[n])
        d.rect(x-3, y-5, 6, 10, AMBER, 0.6)
        d.text(x, y+1, f"{n}", 3.35, RUST, center=True)
    d.text(16, 179, "青の破線は放熱板下の線束中心。電解コンデンサの上は空ける。", 3.2, BLUE)
    d.text(16, 185, "基板外側の橙は中継XT1～4。M側が上。", 3.2, DIM)
    heading(d, 186, 46, "端子の読み方")
    notes(d, 186, 54, [
        "Jx01　基板のPB MxはXTの同じ番号。",
        "Jx02　脚への給電。2番は戻り。",
        "Jx03　RDx。2番は放電スイッチ側。",
        "Jx03の2番を0 Vと短絡させない。",
        "J1　VH入力。1＝FCTRL、2＝0 V。",
        "J2　1＝保護後12 V、2＝PD_RTN。",
        "挿入口はH10側。W13はPD1へ。",
    ], limit=99)
    heading(d, 186, 103, "1区画ずつ照合")
    for i, leg in enumerate(pdb1.LEGS, 1):
        y = 106+10*i
        d.rect(185, y-6.8, 100, 9, GRAY if i % 2 else MINT)
        d.text(188, y-1, f"{leg}   XT{i} → J{i}01 → J{i}02     RD{i}    {harness.BRANCH[leg][1]}", 3.4)
    notes(d, 186, 158, [
        "Cx06は1.2 mF・80 V。外側の端子が＋。",
        "XTの両側で残電圧を確認する。",
        "Jx02とハブのCANを脚の線束に合わせる。",
        "W2はHAA-B → HFE-B。",
        "W3はHFE-A → KFE-A。",
    ], limit=99)
    d.c.showPage()

def panel(d):
    d.page("上蓋の操作部とPiの40極端子", "機体の上面から見る。右が機体前方。Piは部品面から見た物理番号。コネクタの嵌合面から見ると左右が反転する。")
    heading(d, 12, 45, "停止・始動・放熱板の温度")
    d.rect(12, 51, 125, 68, GRAY, 1)
    for tag, (x, y) in radiator.BUTTONS.items():
        px, py = 74+x*1.4, 157-y*1.4
        d.dot(px, py, 7, TEAL if tag == "start" else INK)
        d.text(px, py+1, "緑" if tag == "start" else "黒", 3.4, WHITE, center=True)
        d.text(px, py+14, tag.upper(), 3.6, INK, center=True)
    d.dot(74, 96, 16, "#f1cb55")
    d.dot(74, 96, 12, "#b6301b")
    d.text(74, 97, "STOP", 3.6, WHITE, center=True)
    d.text(22, 98, "SM3  操作", 3.3, TEAL)
    d.text(107, 98, "SM4  停止", 3.3, RUST)
    d.text(17, 114, "後", 3.3, DIM)
    d.text(117, 114, "前 →", 3.3, DIM)
    notes(d, 12, 129, [
        "J8 → SM4　 1・2は常閉A、3・4は常閉B。",
        "J9 → SM3　 1は共通、2はRESET、3はSTART。",
        "SM3.1は1本圧着。25 mm先のCで共通線を分ける。",
        "MBN15SS4G01　押下で2（COM）–1導通。3は絶縁。",
        "J9の4・5 → 板上NTC。6・7 → 板裏TS（8枚目）。",
        "結束帯はSMのロック部を避ける。接点端子を絶縁。",
    ], delta=8, limit=125)
    heading(d, 151, 45, "Pi 5  /  物理ピン番号")
    d.text(151, 53, "W17 I2C　　W19 監視と返信　　　外縁が左、1番側が下", 3.35, DIM)
    tags = {
        1: "3V3   IMU", 3: "SDA   IMU", 5: "SCL   IMU",
        14: "PI_GND   J10.2", 16: "HB   J10.1",
        17: "3V3   J10.5", 18: "RDY   J10.6", 25: "0V   IMU",
    }
    used = {s for t in wiring.terminations() for s in (t["source"], t["dest"]) if s.startswith("Pi.")}
    if used != {f"Pi.{n}" for n in tags} | {"Pi.A"}:
        raise ValueError("Recheck GPIO map")
    for n in range(1, 41):
        x = 222 if n % 2 else 209
        y = 61 + ((40 - n)//2) * 5.25
        color = (BLUE if n in (1, 3, 5, 25) else TEAL) if n in tags else GRAY
        d.rect(x-5, y-2.3, 10, 4.6, color, 0 if n == 1 else 0.55)
        d.text(x, y+1.05, str(n), 3, WHITE if n in tags else DIM, center=True)
        if n in tags:
            d.text(231 if n % 2 else 168, y+1.1, tags[n], 3.15, color)
    d.text(151, 168, "Pi側 90142-0040。2・4・6・9番は空き。給電は9枚目。", 3.2, RUST)
    d.text(151, 175, "J10はPWR1。3・4番は空き。給電線W13をPiに直結しない。", 3.3, DIM)
    d.text(151, 182, "16番＝BCM23出力、18番＝BCM24入力。電源の並列禁止。", 3.2, RUST)
    d.text(12, 182, "操作部の背面はミラーになる。配線の色だけで判定しない。", 3.2, RUST)
    d.c.showPage()


def schedule(d):
    lengths = {r["route"]: str(r["stock_mm"]) for r in wiring.stock()}
    rows = defaultdict(list)
    for t in wiring.terminations():
        rows[t["route"]].append(t)

    def table(x, title, keys):
        heading(d, x, 44, title)
        widths = (26, 11, 12, 22, 30, 33)
        d.rect(x, 48, sum(widths), 7, INK)
        def cells(baseline, texts, heading=False):
            left = x
            for w, txt in zip(widths, texts, strict=True):
                d.text(left+1.1, baseline, str(txt), 3.05, WHITE if heading else INK, limit=w-1.5)
                left += w
        cells(53, ("区間", "mm", "AWG", "信号", "始点", "終点"), True)
        y = 55
        for n, key in enumerate(keys):
            block = rows.pop(key)
            length = lengths.pop(key)
            if n % 2 == 0:
                d.rect(x, y, sum(widths), 5.7 * len(block), GRAY)
            for i, t in enumerate(block):
                signal = t["signal"]
                cells(y+4, (key if i == 0 else "", length if i == 0 else "", t["awg"],
                            signal, t["source"], t["dest"]))
                y += 5.7
        if y > 181:
            raise ValueError(f"schedule overflow: {title}")

    for label, legs in [("前脚", ("FL", "FR")), ("後脚", ("RL", "RR"))]:
        d.page(f"結線表  /  {label}", "長さは区間ごとの材料取りの目安。片道1本あたりのmm。PDB1以外のJはPWR1を指す。接合時に極性を別途照合する。")
        for x, leg in zip((12, 151), legs, strict=True):
            b, can = harness.BRANCH[leg]
            n = b[1:]
            table(x, f"{leg}   /   XT{n}   /   {can}", [
                f"feed_{b}", f"feed_{b}_top", f"W1P_{leg}", f"W1C_{leg}", f"W1_{leg}",
                f"W2_{leg}", f"W3_{leg}", "RD" + n,
            ])
        d.text(12, 186, "split は外装の分かれ目。モータ端子の ＋・−・H・L は信号名。コネクタの物理ピン番号とハブのポートは実物を照合する。", 3.2, DIM)
        d.c.showPage()
    d.page("結線表  /  主電源・操作・監視", "ピン番号は基板の表示に従う。Piは40極の物理番号。USBは完成ケーブル。NTCとSMの分岐は4枚目の図と照合する。")
    table(12, "主電源・制御電源・停止", ("W10_pack", "W10_in", "W11", "W12", "W13", "W14_USB", "W16", "W16_stop"))
    table(151, "IMU・操作部・監視", ("W17_IMU", "W18", "W18_ntc", "W18_reset", "W18_start", "W19"))
    d.text(12, 184, "FP-Aは電池側、FP-Bは機体側。W10_packはメーカーで端末処理し、切断しない。端子位置は電池仕様書（battery.md）を参照。", 3.2, DIM)
    d.text(12, 190, "W13　赤・黒 20 AWG 各150 mmを仮切り。H10を通してPD1へ。Piへの給電は付属U字USB-Cからのみ。", 3.2, RUST)
    d.c.showPage()
    d.page("放熱板  /  温度スイッチと結線表", "機体上面から透視した取付位置。右が前。TSは板の下面、抵抗とNTCは上面。A・Bは照合用の端子名。")
    table(151, "W18から分かれる常閉回路　24 AWG", tuple(wiring.TAILS))
    heading(d, 12, 44, "上から見た板の裏面　＋X →")
    def pos(x, y):
        return 79 + 0.55 * x, 100 - 0.55 * y

    d.rect(13, 54.35, 132, 91.3, GRAY, 3)
    for key, (x, y) in radiator.THERMAL.items():
        x0, y0 = pos(x, y)
        tag = "W11" if key == "TS5" else "RD" + key[-1]
        d.rect(x0-15.7, y0-16.5, 31.4, 33, WHITE, 1.4)
        d.rect(x0-10, y0-5.1, 20, 10.2, TEAL, 1)
        d.text(x0, y0+1.5, key, 4.1, WHITE, center=True)
        d.text(x0, y0+(-9 if y>0 else 12), tag+("  4.7 Ω" if key=="TS5" else "  2 Ω"), 3.15, INK, center=True)
    for name, (start, end, pts) in wiring.TAILS.items():
        path = [pos(x, y) for x, y in pts]
        color = BLUE if name != "TS_F" else RUST
        d.path(path, color, 0.6)
        for pin, (x, y) in ((start, path[0]), (end, path[-1])):
            if pin.startswith("TS"):
                sx, sy = radiator.THERMAL[pin.split(".")[0]]
                y_edge = pos(sx, sy)[1] + (5.1 if sy > 0 else -5.1)
                d.path([(x, y), (x, y_edge)], TEAL, 0.45)
            d.dot(x, y, 0.95, color)
    d.text(79, 69, "J9.6  →  TS1", 3.25, BLUE, center=True)
    d.text(79, 76, "J9.7  ←  TS4", 3.25, RUST, center=True)
    d.text(79, 102, "TS1 → TS2 → TS5 → TS3 → TS4", 3.25, TEAL, center=True)
    d.text(79, 152, "常閉接点を直列につなぐ。各接点に極性はない。", 3.3, DIM, center=True)
    heading(d, 151, 102, "取付と配線の確認")
    notes(d, 151, 111, [
        "J9.6はsplice.T、J9.7はsplice.0に接続する。",
        "W18の2本を板の下で分け、接続部を個別に絶縁する。",
        "TS1～4は各RD、TS5はW11の真下に密着させる。",
        "端子を板の中央側に向け、線に張力が掛からないようにする。",
        "NTCはJ9.4とJ9.5へ。TS回路と混ぜない。",
        "接着と絶縁を確認し、電解コンデンサの上を空ける。",
    ], limit=134)
    d.rect(12, 159, 273, 26, AMBER, 1.5)
    d.text(16, 167, "無通電で照合　　抵抗5個の値、放熱板との絶縁、J9.6～7間の導通、各接点の開放で導通が切れることを確かめる。", 3.35, RUST)
    d.text(16, 177, "スイッチの短絡と板からの剥離は配線だけでは検知できない。実際の作動温度と停止時間は別途評価する。", 3.35, RUST)
    if rows or lengths:
        raise ValueError("Unlisted harness")
    d.c.showPage()


def pi_supply(d):
    d.page("W13  /  PDB1からPD1へ、Pi 5へはUSB-C",
           "PDB1 Rev 0.6 専用。左は部品面。右は結線の対応を示す模式図。作業は全電源を切り離し、残留電圧がない状態で行う。")
    # Show polarity at each termination without assuming the module screw order.
    wires = list(wiring.w13_lengths())
    d.rect(12, 42, 60, 50, MINT, 2)
    heading(d, 16, 50, "PDB1   /   J2")
    d.text(16, 57, "WAGO 2060-452/998-404", 3.25, DIM)
    d.rect(24, 61, 33, 19, WHITE, 1)
    d.text(40.5, 88, "挿入口は下のH10側", 3.15, TEAL, center=True)
    d.rect(156, 42, 62, 50, GRAY, 2)
    heading(d, 160, 50, "PD1   /   KF301-2P")
    d.text(160, 57, "Yahboom YB-MPP01-V1.0", 3.25, DIM)
    d.text(160, 88, "現品の＋・−表示と照合", 3.15, DIM)
    d.rect(237, 42, 48, 50, MINT, 2)
    heading(d, 241, 50, "Pi 5   /   USB-C")
    d.text(241, 57, "付属U字ブリッジ", 3.25, DIM)
    d.path([(213, 64), (242, 64), (242, 78), (213, 78)], BLUE, 1.55)
    d.text(227.5, 72.2, "USB PD", 3.3, BLUE, center=True)
    d.text(261, 88, "5 V・5 A 契約を確認", 3.12, TEAL, center=True)
    for row, color, name in zip(wires, (RUST, INK), ("赤", "黒"), strict=True):
        n = row["J2"]
        x, y = 18 + 15*n, 94 - 13*n
        d.rect(x-5, 64, 10, 8, color, 0.7)
        d.text(x, 69.3, f"{n}  {row['PD1_KF301']}", 3.8, WHITE, center=True)
        turn = 81 if n == 1 else 76
        d.path([(x, 72), (x, turn), (60, turn), (60, y), (162, y)], color, 1.1)
        d.text(82, y-2.4, f"{name}    {row['label']}    J2.{n}", 3.65, color)
        d.dot(162, y, 1.6, color)
        d.text(169, y+1.1, "＋   12 V" if n == 1 else "−   戻り", 3.9, color)
    d.rect(12, 97, 273, 12, GRAY, 1)
    path = max(r["path_mm"] for r in wires)
    d.text(16, 105, f"UL1007 より線 20 AWG　赤・黒 各{pdb1.W13_LEAD_MM} mm仮切り　　　経路 {path:.1f} mm ＋ 端末・曲げの予長 {wires[0]['extra_mm']} mm。実機で長さを合わせる。", 3.65)
    for x, title, rows in (
        (12, "01   下段を先に結線", [
            "PD1の青いねじ端子を使う。",
            "むき長・締付けは現品仕様で確認。",
            "裸より線を奥まで入れ、軽く引く。",
            "付属XH線は使わない。先端の",
            "はんだ上げ、素線のはみ出し禁止。",
            "無通電でスイッチをONにして固定。"]),
        (106, "02   H10を通してJ2へ", [
            "保護縁を付けたØ13のH10を下から",
            "通す。張り・擦れ・挟み込みを避ける。",
            "J2側は8 mmむき、ボタンを押して",
            "奥まで挿し、離して保持を確認。",
            "引留めを設ける。基板を支え、",
            "表面実装端子への曲げ荷重を避ける。"]),
        (200, "03   接続前に照合", [
            "短絡、極性、両端の導通を確認。",
            "Piの40極はW17とW19の8本だけ。",
            "2・4・6・9番は空ける。",
            "PD1とPiの中心間隔17.6 mmを確認。",
            "Piを外してPDアナライザと模擬負荷で",
            "電圧・電流・温度を試験する。"]),
    ):
        heading(d, x, 120, title)
        notes(d, x, 130, rows, delta=7, size=3.4, limit=85)
    d.rect(12, 175, 273, 14, AMBER, 1)
    d.text(16, 181, "W13は12 V。Piの40極に接続すると破損する。USB-C以外からの給電、電源の並列、通電中の着脱は禁止。", 3.55, RUST)
    d.text(16, 186.5, "5 A連続運転は未検証。保護回路の動作、PD契約とブリッジ末端の電圧を確認するまで、実機の5 A運転は保留。検査票Aを参照。", 3.1, RUST)
    d.c.showPage()


def draw(folder):
    d = Drawing(folder / "wiring.pdf")
    overview(d)
    lower(d)
    middle(d)
    panel(d)
    schedule(d)
    pi_supply(d)
    if d.number != PAGES:
        raise ValueError("unexpected number of drawings")
    d.c.save()
    d.export_svg(folder / "power.svg")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("docs/main"))
    parser.add_argument("--font", type=Path, default=Path("/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"))
    args = parser.parse_args()
    pdfmetrics.registerFont(TTFont("JP", str(args.font)))
    draw(args.out)

"""Supplier inquiry for a complete, protected pack and matched charger.

uv run --locked --with reportlab==5.1.3 python tools/battery_rfq.py
"""

import argparse
from pathlib import Path

from fit_sheets import GRAY, GREEN, INK, ORANGE, label
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from tokoguma.onboard import cassette


def page(c, number, title):
    c.scale(mm, mm)
    c.setStrokeColor(HexColor(INK))
    c.setLineWidth(0.25)
    c.bookmarkPage(str(number))
    c.addOutlineEntry(title, str(number))
    label(c, 13, 283, "tokoguma   /   10S  　技術照会", 3.4, GREEN)
    label(c, 171, 283, f"A4    {number}  /  2", 3.4, GRAY)
    label(c, 13, 270, title, 5.8)
    c.line(13, 265, 197, 265)
    label(c, 13, 10, "屋内用四脚ロボット　試作1台分　／　仕様と見積りの照会用", 3, GRAY)
    label(c, 150, 10, "発注前・仕様未確定", 3, ORANGE)


def requirements(c):
    page(c, 1, "保護回路付き電池パックと指定充電器のご相談")
    label(
        c,
        13,
        255,
        "低速歩行の試作用です。機体から電池を取り外し、指定充電器で充電する計画です。",
        3.65,
    )
    label(
        c,
        13,
        248,
        "適合品の有無と、異なる条件で対応可能な場合はその差分をお知らせください。",
        3.65,
    )
    groups = [
        (
            "01　希望する仕様",
            [
                "10直列、公称36 V、充電終止42 V、4 Ah程度。BMS・主ヒューズ・出力停止機能付き完成品。",
                "パック本体の上限は150 × 120 × 50 mm、目標700 g。ケーブルと着脱対は別枠です。",
                "外形・質量の公差と重心をお知らせください。取付範囲と電線の引き出し案は2枚目に示します。",
            ],
        ),
        (
            "02　負荷と保護動作",
            [
                "連続放電16 Aを希望します。機体は端子電圧30～42 V、合計12 A以下を設計目安とします。",
                "主ヒューズ候補は0463020.ER 20 Aです。直流遮断能力と保護協調をご提案ください。",
                "電流値は設計上の仮定です。連続・短時間の許容電流、時間、繰返し条件、休止時間、",
                "残量・温度・劣化による制限、電圧降下、最小内部抵抗とその測定条件をご提示ください。",
                "セル別の過充放電、過電流、短絡、温度、バランス、開放と再投入条件も確認したいです。",
            ],
        ),
        (
            "03　回生と機体側の接続",
            [
                "モータ減速時に発電します。機体側で消費し、電池への回生受入れには依存しない計画です。",
                "出力端子の逆流可否、許容電圧・電流・時間、満充電時と保護回路開放時の端子挙動、",
                "出力を切ったときの端子電圧と放電時間、充放電端子の構成、充電中の制限をお知らせください。",
                "最大短絡電流と時間波形、保護・遮断能力、誤挿入防止、出力停止と復帰条件、相手端子の極性図、",
                "残量・低電圧・温度の取得方法、駆動停止中に制御電源のみ残す場合の条件もご教示ください。",
            ],
        ),
        (
            "04　ご提示いただきたい資料と見積り",
            [
                "型式、外形図または3Dデータ、仕様書、使用温度、保管・輸送条件、試験資料、適合文書。",
                "パック、指定充電器、相手側ハーネスについて、試作費と単価、最小数量、納期、",
                "日本国内への配送可否、交換・廃棄時の取扱い、保証範囲をお知らせください。",
            ],
        ),
    ]
    y = 235
    for title, lines in groups:
        label(c, 13, y, title, 4.25, GREEN)
        y -= 9
        for text in lines:
            label(c, 15, y, text, 3.54)
            y -= 7.15
        y -= 6
    label(
        c,
        13,
        41,
        "ご回答欄　　日付 __________________　　ご担当 ______________________________",
        3.6,
    )
    label(
        c,
        13,
        28,
        "型式・構成 _____________________________________________________________",
        3.6,
    )
    c.showPage()


def outline(c):
    page(c, 2, "電池の取付範囲とケーブル出口")
    parts = cassette.moving()
    bb = parts["pack"].bounding_box()
    a, b, h = cassette.SIZE
    x, y, z = cassette.PLUG
    x0, y0 = 90, 181
    if (
        tuple(bb.size) != (150, 120, 50)
        or cassette.BELTS != (-42, 42)
        or (x, y, z - bb.min.Z) != (90, 0, 30)
        or cassette.OUTLET != (75, -48, -78)
        or cassette.CONTROL != (0, -60, -78)
    ):
        raise ValueError("Update supplier dimensions")
    label(
        c,
        13,
        256,
        "mm　実寸　　電池底面の中心が原点。＋X は機体前方、＋Y は左、＋Z は上。",
        3.55,
    )
    label(
        c,
        15,
        246,
        "上面　150 × 120　　＋Y ↑                                     ＋X →",
        3.35,
        GREEN,
    )
    c.saveState()
    c.translate(x0, y0)
    c.rect(-a / 2, -b / 2, a, b)
    c.setLineWidth(0.14)
    c.setDash(1, 1)
    c.line(-75, 0, 75, 0)
    c.line(0, -60, 0, 60)
    c.setDash()
    c.setStrokeColor(HexColor(GREEN))
    for bx in cassette.BELTS:
        c.setFillColor(HexColor("#dfefea"))
        c.rect(bx - 9, -60, 18, 120, fill=1)
        label(c, bx, 5, f"{bx:+d}", 3.2, GREEN, middle=True)
        c.line(bx, -1, bx, 1)
    c.circle(0, 0, 1.2)
    label(c, 3, 3, "原点", 3.2)
    label(c, 0, 41, "ベルト幅 18　2か所", 3.1, GREEN, middle=True)
    c.setStrokeColor(HexColor(ORANGE))
    c.rect(x - 5.5, y - 25, 11, 50)
    c.line(x - 5.5, 0, x + 5.5, 0)
    c.circle(75, -48, 1.8)
    c.arc(60, -48, 90, -18, startAng=270, extent=90)
    c.line(90, -33, 90, -25)
    label(c, 54, -45, "出口候補", 3.1, ORANGE)
    label(c, 90, 29, "着脱対", 3.1, ORANGE, middle=True)
    label(c, 90, 37, "＋Yに抜く", 3.1, GRAY, middle=True)
    c.setLineWidth(0.75)
    c.line(-14, -60, 14, -60)
    label(c, 0, -55, "出力停止操作部", 3.0, ORANGE, middle=True)
    c.restoreState()
    label(
        c,
        15,
        110,
        "側面　−Yから　150 × 50　　＋Z ↑                                     ＋X →",
        3.35,
        GREEN,
    )
    c.saveState()
    c.translate(x0, 55)
    c.rect(-a / 2, 0, a, h)
    c.setStrokeColor(HexColor(ORANGE))
    c.circle(75, 30, 1.8)
    c.rect(x - 5.5, 30 - 9, 11, 18)
    c.line(x - 5.5, 30, x + 5.5, 30)
    c.rect(-14, 22, 28, 16)
    label(c, 0, 29, "28 × 16", 3.5, ORANGE, middle=True)
    label(c, 0, 43, "出口候補（75, −48, 30）　　着脱対の中心（90, 0, 30）", 3.5, INK, middle=True)
    label(c, -42, 29, "出力停止・表示  →", 3.3, ORANGE, middle=True)
    label(c, 46, 28, "突出なし", 3.3, ORANGE, middle=True)
    label(
        c,
        -68,
        14,
        "着脱対はAnderson PP15/45 FP。上下2極、上が赤＋、下が黒−。",
        3.42,
    )
    label(
        c,
        -68,
        6,
        "両側を含む想定範囲 11 × 50 × 18。機体側だけを＋Y方向に20移動。",
        3.42,
    )
    c.restoreState()
    label(
        c,
        15,
        45,
        "ベルトの可否、許容面圧、固定禁止域、放熱・安全弁の空間、耐振動と衝撃条件を確認したいです。",
        3.3,
    )
    label(
        c,
        15,
        38,
        "出力線12 AWG、外径4以下、曲げ中心R15を想定。可能な出口・端末・保持方法をご提示ください。",
        3.3,
    )
    c.line(15, 24, 115, 24)
    for x in range(15, 116, 10):
        c.line(x, 22, x, 26)
    label(c, 120, 23, "100 mm　印刷は実寸指定", 3.1, GRAY)
    c.showPage()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("docs/main/battery-rfq.pdf"))
    parser.add_argument(
        "--font",
        type=Path,
        default=Path("/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"),
    )
    args = parser.parse_args()
    pdfmetrics.registerFont(TTFont("JP", str(args.font)))
    c = Canvas(str(args.out), pagesize=A4, invariant=True)
    c.setAuthor("tokoguma")
    c.setTitle("電池パックと指定充電器の技術照会")
    requirements(c)
    outline(c)
    c.save()


if __name__ == "__main__":
    main()

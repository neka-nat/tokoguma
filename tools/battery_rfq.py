"""Supplier inquiry for a complete, protected pack and matched charger.

uv run --locked --with reportlab==5.1.3 python tools/battery_rfq.py
"""

import argparse
from pathlib import Path

from fit_sheets import GRAY, GREEN, INK, ORANGE
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from tokoguma.onboard import battery, cassette


def page(c, number, title, english):
    def label(c, x, y, text, size=3.3, color=INK, *, middle=False):
        if isinstance(text, tuple):
            text = text[int(english)]
        font = "JP"
        if english:
            font = "Helvetica-Bold" if size > 4 else "Helvetica"
        width = pdfmetrics.stringWidth(text, font, size)
        if width > 186:
            raise ValueError(f"long caption {text} ({width:.1f})")
        c.setFillColor(HexColor(color))
        c.setFont(font, size)
        (c.drawCentredString if middle else c.drawString)(x, y, text)

    title = title[int(english)]
    c.scale(mm, mm)
    c.setStrokeColor(HexColor(INK))
    c.setLineWidth(0.25)
    c.bookmarkPage(str(number))
    c.addOutlineEntry(title, str(number))
    label(
        c,
        13,
        283,
        (
            "tokoguma   /   10S    /    PWR1 Rev 0.5　技術照会",
            "tokoguma   /   10S   /   PWR1 Rev 0.5   /   Engineering inquiry",
        ),
        3.4,
        GREEN,
    )
    label(c, 171, 283, f"A4    {number}  /  2", 3.4, GRAY)
    label(c, 13, 270, title, 5.8)
    c.line(13, 265, 197, 265)
    label(
        c,
        13,
        10,
        (
            "屋内用四脚ロボット　試作1台分　／　仕様と見積りの照会用",
            "Indoor quadruped   /   One prototype   /   Request for quotation",
        ),
        3,
        GRAY,
    )
    label(c, 150, 10, ("発注前・仕様未確定", "For review only"), 3, ORANGE)
    return label


def requirements(c, english):
    label = page(
        c,
        1,
        (
            "保護回路付き電池パックと指定充電器のご相談",
            "Protected battery pack and matched charger",
        ),
        english,
    )
    label(
        c,
        13,
        255,
        (
            "機外充電の四脚ロボット試作機用です。保護付き完成品と適合充電器を各1台希望します。",
            "Please quote one complete protected pack and one approved off-board charger for an indoor robot.",
        ),
        3.65,
    )
    label(
        c,
        13,
        248,
        (
            f"下記の{battery.LISTED_A} A仕様または同等品について、対応可否と差分をお知らせください。",
            f"Confirm feasibility for the {battery.LISTED_A} A version below or an equivalent. Please identify any deviations.",
        ),
        3.65,
    )
    groups = english_groups() if english else japanese_groups()
    y = 236
    for title, lines in groups:
        label(c, 13, y, title, 4.25, GREEN)
        y -= 9
        for text in lines:
            label(c, 15, y, text, 3.54)
            y -= 6.5
        y -= 4.8
    label(
        c,
        13,
        41,
        (
            "ご回答欄　　日付 __________________　　ご担当 ______________________________",
            "Reply date ________________________      Contact _________________________________________",
        ),
        3.6,
    )
    label(
        c,
        13,
        28,
        (
            "型式・構成 _____________________________________________________________",
            "Part number and drawing revision _______________________________________________________",
        ),
        3.6,
    )
    c.showPage()


def japanese_groups():
    return [
        (
            "01　希望する仕様",
            [
                f"10S1P・P45B・{battery.AH:g} Ah。セル合計は公称{battery.NOMINAL_V:g} V。掲載の37 Vとの関係と型式末尾をご確認ください。",
                f"参考品　{battery.MODEL}　{battery.LISTED_A} A・{battery.LISTED_SIZE} mm・{battery.LISTED_KG * 1000:g} g（線と端子を除く）",
                f"BMS・主ヒューズ・出力停止・保持材込み{battery.LIMIT_SIZE} mm以内。質量仮枠{battery.BUDGET_KG * 1000:g} g。図は2枚目。",
                f"指定の機外充電器はLi-ion 10S、CC/CV {battery.CHARGE_A} A、誤差込み上限{battery.FULL_V:.1f} Vを希望します。",
            ],
        ),
        (
            "02　負荷と保護動作",
            [
                f"実装温度で連続{battery.REQUIRED_A} A以上。端子{battery.LOW_V:g}～{battery.FULL_V:g} V、始動時は基板内VBが公称{battery.START_V:.2f} V以上必要です。",
                f"駆動中も下流のVBは公称{battery.DRIVE_V:.2f} V以上必要です。配線・基板の損失を別途見込みます。",
                "主ヒューズ候補は0463020.ER 20 Aです。直流遮断能力と保護協調をご提案ください。",
                "機体の合計予算は12 A、監視は公称14 A。短時間の電流・継続時間・繰返し条件と休止時間、",
                "残量・温度・劣化による制限、電圧降下、最小内部抵抗とその測定条件をご提示ください。",
                "セル別の過充放電、過電流、短絡、温度、バランス、開放と再投入条件も確認したいです。",
            ],
        ),
        (
            "03　回生と機体側の接続",
            [
                "モータ減速時に発電します。機体側で消費し、電池への回生受入れには依存しない計画です。",
                "出力端子の逆流可否、許容電圧・電流・時間、満充電時と保護回路開放時の端子挙動、",
                "遮断後の出力容量・漏れ電流・残留電圧波形と充放電端子、充電中の制限をご提示ください。",
                "投入時の電圧・突入電流波形、容量負荷の上限、立上り時間を1 ms以上に制御できるかを伺います。",
                "最大短絡電流と時間波形、遮断能力、極性図と誤挿入防止策、無電圧での着脱方法を伺います。",
                "保護作動・充電後の自動再投入を避け、手動復帰を希望します。制御のみの低負荷条件もご提示ください。",
            ],
        ),
        (
            "04　ご提示いただきたい資料と見積り",
            [
                "W10は片側ごとに赤1327FP、黒1327G6FP、110G16各1、端子1331を2個。横置き可否もご確認ください。",
                "型式、外形図（公差・質量・重心）、仕様書、使用温度、保管・輸送条件、試験資料、適合文書。",
                "パック、指定充電器、相手側ハーネスについて、試作費と単価、最小数量、納期、",
                "日本国内への配送可否、交換・廃棄時の取扱い、保証範囲をお知らせください。",
            ],
        ),
    ]


def english_groups():
    return [
        (
            "01   Pack and charger",
            [
                f"10S1P Molicel P45B, {battery.AH:g} Ah, {battery.NOMINAL_V:g} V nominal by cell data. Please explain the 37 V listing and specify the variant.",
                f"Reference  {battery.MODEL}, {battery.LISTED_A} A continuous, {battery.LISTED_SIZE} mm, {battery.LISTED_KG * 1000:g} g excluding leads and plug.",
                f"Limit  {battery.LIMIT_SIZE} mm including BMS, fuse, output disconnect, supports and tolerances. See page 2.",
                f"Mass budget {battery.BUDGET_KG * 1000:g} g. Matched 10S Li-ion charger, CC/CV {battery.CHARGE_A} A, {battery.FULL_V:.1f} V maximum including tolerance.",
            ],
        ),
        (
            "02   Load and protection",
            [
                f"At least {battery.REQUIRED_A} A continuous at installed temperature. Input range at robot terminals {battery.LOW_V:g} to {battery.FULL_V:g} V.",
                f"Downstream bus must reach {battery.START_V:.2f} V to start and stay above {battery.DRIVE_V:.2f} V to run, allowing for wiring and board losses.",
                "Proposed main fuse 0463020.ER, 20 A. Please review DC breaking capacity and protection coordination.",
                "Robot budget 12 A total, nominal 14 A monitor. Specify peak current, duration, repetition and rest limits.",
                "Provide voltage sag, minimum DC resistance and test conditions vs. state of charge, temperature and age.",
                "Detail cell over/undervoltage, balancing, overcurrent, short-circuit and thermal limits, delays and recovery.",
            ],
        ),
        (
            "03   Output and braking",
            [
                "Braking energy is dissipated on the robot. The design assumes zero regenerative absorption by the pack.",
                "State reverse current, voltage and duration limits at the output, including at full charge and with BMS open.",
                "Provide output capacitance, leakage current and voltage decay after shutoff. Identify both ports.",
                "Supply turn-on voltage and current traces, capacitive load limit and feasibility of a ramp of at least 1 ms.",
                "Provide maximum fault current waveform, interruption ratings, polarity drawing and de-energized mating method.",
                "Confirm manual restart after trip or charge, charging interlocks and any minimum load for control-only use.",
            ],
        ),
        (
            "04   Drawings and quotation",
            [
                "W10 per half, proposed 1327FP red, 1327G6FP black, 110G16 pin and two 1331 contacts. Confirm flat mounting.",
                "Send a dimensioned drawing with tolerances, mass, center of gravity, specifications and temperature limits.",
                "Include storage, shipping, test and compliance documents, warranty, replacement and disposal instructions.",
                "Quote pack, charger and mating harness with setup costs, unit prices, minimum order, lead time and delivery to Japan.",
            ],
        ),
    ]


def outline(c, english):
    label = page(
        c,
        2,
        ("電池の取付範囲とケーブル出口", "Mounting envelope and cable exit"),
        english,
    )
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
        (
            "mm　実寸　　電池底面の中心が原点。＋X は機体前方、＋Y は左、＋Z は上。",
            "mm   /   1:1     Origin at bottom center of envelope. +X forward, +Y left, +Z up.",
        ),
        3.55,
    )
    label(
        c,
        15,
        246,
        (
            "上面　150 × 120　　＋Y ↑                                     ＋X →",
            "Top view    150 × 120      +Y up                                       +X right",
        ),
        3.35,
        GREEN,
    )
    c.saveState()
    c.translate(x0, y0)
    c.rect(-a / 2, -b / 2, a, b)
    c.setLineWidth(0.14)
    c.setDash(1, 1)
    c.line(-75, 0, 75, 0)
    for lower, upper in [(-60, -54), (-49, -37), (-31, -1.5), (1.5, 39), (46, 60)]:
        c.line(0, lower, 0, upper)
    c.setDash()
    c.setStrokeColor(HexColor(GREEN))
    for bx in cassette.BELTS:
        c.setFillColor(HexColor("#dfefea"))
        c.rect(bx - 9, -60, 18, 120, fill=1)
        label(c, bx, 5, f"{bx:+d}", 3.2, GREEN, middle=True)
        c.line(bx, -1, bx, 1)
    # The outline represents a proposed orientation, not approved internal construction.
    u, v, w = battery.INSTALLED_MM
    c.setDash(2, 1)
    c.rect(-u / 2, -v / 2, u, v)
    c.setDash()
    label(
        c,
        0,
        -34,
        (f"破線　掲載外形 {u} × {v} × {w}", f"Dashed   {u} × {v} × {w} as listed"),
        3,
        GREEN,
        middle=True,
    )
    c.circle(0, 0, 1.2)
    label(c, 3, 3, ("原点", "Origin"), 3.2)
    label(c, 0, 41, ("ベルト幅 18　2か所", "Two 18 mm straps"), 3.1, GREEN, middle=True)
    c.setStrokeColor(HexColor(ORANGE))
    c.rect(x - 5.5, y - 25, 11, 50)
    c.line(x - 5.5, 0, x + 5.5, 0)
    c.circle(75, -48, 1.8)
    c.arc(60, -48, 90, -18, startAng=270, extent=90)
    c.line(90, -33, 90, -25)
    label(c, 51, -45, ("出口候補", "Proposed exit"), 3.1, ORANGE)
    label(c, 90, 29, ("着脱対", "Mated pair"), 3.1, ORANGE, middle=True)
    label(c, 90, 37, ("＋Yに抜く", "Unplug in +Y"), 3.1, GRAY, middle=True)
    c.setLineWidth(0.75)
    c.line(-14, -60, 14, -60)
    label(c, 0, -51, ("出力停止操作部", "Output control"), 3.0, ORANGE, middle=True)
    c.restoreState()
    label(
        c,
        15,
        110,
        (
            "側面　−Yから　150 × 50　　＋Z ↑                                     ＋X →",
            "Side view from -Y    150 × 50      +Z up                               +X right",
        ),
        3.35,
        GREEN,
    )
    c.saveState()
    c.translate(x0, 55)
    c.rect(-a / 2, 0, a, h)
    c.setStrokeColor(HexColor(GREEN))
    c.setDash(2, 1)
    c.rect(-u / 2, (h - w) / 2, u, w)
    c.setDash()
    c.setStrokeColor(HexColor(ORANGE))
    c.circle(75, 30, 1.8)
    c.rect(x - 5.5, 30 - 9, 11, 18)
    c.line(x - 5.5, 30, x + 5.5, 30)
    c.rect(-14, 22, 28, 16)
    label(c, 0, 29, "28 × 16", 3.5, ORANGE, middle=True)
    label(
        c,
        0,
        43,
        (
            "出口候補（75, −48, 30）　　着脱対の中心（90, 0, 30）",
            "Proposed exit (75, -48, 30)      Center of mated pair (90, 0, 30)",
        ),
        3.5,
        INK,
        middle=True,
    )
    label(
        c,
        -42,
        29,
        ("出力停止・表示  →", "Disconnect and status"),
        3.3,
        ORANGE,
        middle=True,
    )
    label(c, 46, 28, ("突出なし", "Flush"), 3.3, ORANGE, middle=True)
    label(
        c,
        -68,
        14,
        (
            "着脱対はAnderson PP15/45 FP。上下2極、上が赤＋、下が黒−。",
            "Anderson PP15/45 FP, keyed pair. Red (+) above black (-).",
        ),
        3.42,
    )
    label(
        c,
        -68,
        6,
        (
            "両側を含む想定範囲 11 × 50 × 18。機体側だけを＋Y方向に20移動。",
            "Mated allowance 11 × 50 × 18. Robot half moves 20 mm in +Y.",
        ),
        3.42,
    )
    c.restoreState()
    label(
        c,
        15,
        45,
        (
            "ベルトの可否、許容面圧、固定禁止域、放熱・安全弁の空間、耐振動と衝撃条件を確認したいです。",
            "Confirm strap pressure, keep-outs, cooling and vent clearances, vibration and shock limits.",
        ),
        3.3,
    )
    label(
        c,
        15,
        38,
        (
            "出力線12 AWG、外径4以下、中心R15を想定。W10電池側は極性固定、端末・引留め・絶縁キャップ付き。",
            "W10    12 AWG, OD up to 4 mm, centerline R15. Factory crimp, polarity key, strain relief and insulating caps.",
        ),
        3.3,
    )
    c.line(15, 24, 115, 24)
    for x in range(15, 116, 10):
        c.line(x, 22, x, 26)
    label(
        c,
        120,
        23,
        ("100 mm　印刷は実寸指定", "100 mm    Print at actual size"),
        3.1,
        GRAY,
    )
    c.showPage()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out", type=Path, help="Japanese PDF only unless --en-out is also given"
    )
    parser.add_argument(
        "--en-out", type=Path, help="English PDF only unless --out is also given"
    )
    parser.add_argument(
        "--font",
        type=Path,
        default=Path("/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"),
    )
    args = parser.parse_args()
    if not (args.out or args.en_out):
        args.out = Path("docs/main/battery-rfq.pdf")
        args.en_out = Path("docs/main/battery-rfq-en.pdf")
    if args.out:
        pdfmetrics.registerFont(TTFont("JP", str(args.font)))
    for path, english in [(args.out, False), (args.en_out, True)]:
        if path:
            c = Canvas(str(path), pagesize=A4, invariant=True)
            c.setAuthor("tokoguma")
            c.setTitle(
                "Protected battery pack and charger inquiry"
                if english
                else "電池パックと指定充電器の技術照会"
            )
            requirements(c, english)
            outline(c, english)
            c.save()


if __name__ == "__main__":
    main()

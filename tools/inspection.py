"""Render blank A4 inspection sheets directly from docs/main/inspection.csv.

uv run --locked --with reportlab==5.1.3 python tools/inspection.py
"""

import argparse
import csv
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

TEMPLATE = Path("docs/main/inspection.csv")
# Safety note, when to copy the page, and two reminders below the table.
NOTES = {
    "B": (
        "保護付き完成品と指定充電器の適合を確認する。用途・保護・停止経路を確定する前に機体へ接続しない。",
        "製品と電源系統の版ごとに記入",
        "候補はP45B 10S1P・20 A・110×30×143。完成品上限150×120×50 mm、仮定900 g。",
        "出力側の充電可否とBMS挙動が未確定の間、回生を電池で受けることを前提にしない。",
    ),
    "M": (
        "機体と電池受けを別々に支え、まず無通電のダミーで確認する。外力による発電にも注意する。",
        "部品ロット・脚位置ごとに複写",
        "脚の前に20角材4本の長さ、端面の当たり、M5の掛かりと対角差を測る。原寸図10～11枚目を併用。",
        "荷重・温度・時間と除荷後の変位を併記する。擦れ、割れ、永久変形、ゆるみがあれば再設計する。",
    ),
    "E": (
        "試験前に回路と故障条件を審査。電池、脚、Piを切り離し、保護した模擬系で計画を立てる。",
        "PWR1とFWの組合せごとに記入",
        "U13の上下限と復帰、VB残留時のPACK減衰と許可消去、接点開放と無電圧を個別に確認。",
        "K3解除後の電流試験3回、U17・RUN・Piの応答を照合。通信・STOP・電源の復帰で自動再始動しないこと。",
    ),
    "A": (
        "DC保護を備えた電流制限付き試験設備と模擬負荷を使用。駆動系・実パックとは分離する。",
        "基板の版・実装ロットごとに複写",
        "W13は12 V。J2.1をPD1＋、J2.2をPD1−へ。Piの40極に接続しない。給電は付属U字USB-Cのみ。",
        "Piを外しPD対応模擬負荷で検査。末端4.8 V超～5.25 V、5 A契約、熱平衡、過渡と保護を別々に確認。",
    ),
    "P": (
        "電池・実機を分離。適切な保護設備で模擬評価する。電流制限、隔離、熱と残留電荷に注意。",
        "PDB1の各脚・基板の版ごとに複写",
        "Jx03.2はSW。戻り線と短絡させない。計器の接地で別系統がつながらないよう計画する。",
        "電源ゼロからの発電と通常時は別に評価。断線で切り離された各軸の発電、配線と遅延も含める。",
    ),
    "R": (
        "受電禁止や遮断は保護設備を備えた模擬系で評価する。実パックの活線切離しや故障模擬は行わない。",
        "各脚と同時負荷の条件ごとに複写",
        "55 Vはモータ端の暫定目標。誤差込みで全ての構成品の許容内にあることを別途確認する。",
        "停止要求の信号だけで実停止を判定しない。4分岐、温度、反復条件が変わるごとに再評価する。",
    ),
}


def read_template():
    with TEMPLATE.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, strict=True))
    if len(rows) != 16 * len(NOTES):
        raise ValueError("Expected 16 rows per inspection page")
    for index, (prefix, notes) in enumerate(NOTES.items()):
        block = rows[16 * index : 16 * (index + 1)]
        title = block[0]["工程"]
        fields = []
        for i, row in enumerate(block, 1):
            code = f"{prefix}{i:02}"
            if row["番号"] != code or row["工程"] != title or row["判定"] != "未判定":
                raise ValueError(f"Expected a blank template at {code}")
            fields.append((code, row["項目"], row["確認する情報"]))
        yield index + 1, title, fields, notes


def page(c, n, title, rows, notes):
    principle, stage, f1, f2 = notes
    _, H = A4
    ink = "#16364d"
    teal = "#00665c"
    dim = "#486275"
    warm = "#ac3915"

    def line(x, y, w, z=None, color="#9fb5bd", t=0.6):
        c.setLineWidth(t)
        c.setStrokeColor(HexColor(color))
        c.line(x, H - y, w, H - (z if z is not None else y))

    def rect(x, y, w, h, col):
        c.setFillColor(HexColor(col))
        c.rect(x, H - y - h, w, h, stroke=0, fill=1)

    def label(x, y, s, size=10, color=ink, width=None, face="jp", align="left"):
        if face == "jp" and any(ord(ch) not in pm.getFont(face).face.charWidths for ch in s):
            raise ValueError(f"Missing glyph in {s}")
        w = pm.stringWidth(s, face, size)
        if width and w > width:
            size *= width / w
            if size < 8.2:
                raise ValueError(f"Caption too long: {s}")
            w = width
        c.setFillColor(HexColor(color))
        c.setFont(face, size)
        c.drawString(x - (0 if align == "left" else w if align == "right" else w / 2), H - y, s)

    c.bookmarkPage(str(n))
    c.addOutlineEntry(title, str(n))
    c.setPageCompression(1)
    rect(32, 29, 5, 47, teal)
    label(48, 42, "tokoguma    /    RS02    +    ONBOARD    10S", 10, teal, face="Helvetica-Bold")
    label(48, 70, title, 20)
    label(563, 45, "0" + str(n), 23, teal, face="Helvetica-Bold", align="right")
    label(563, 70, stage, 10, dim, align="right")
    for y, entries in [
        (103, [(32, 205, "供試品・版"), (218, 361, "日付"), (375, 563, "記録者")]),
        (130, [(32, 295, "試験条件・姿勢"), (310, 563, "元ログ名")]),
    ]:
        for x, w, name in entries:
            label(x, y, name, 9, dim)
            line(x + len(name) * 9 + 6, y + 1, w)
    rect(32, 147, 531, 29, "#fff1e9")
    label(42, 166, principle, 10, warm, 511)
    xs = [32, 79, 253, 414, 563]
    rect(32, 189, 531, 25, ink)
    for x, s in zip(
        xs[:-1], ["番号", "測定点・項目", "基準・併記する情報", "実測値・所見・記録番号"], strict=True
    ):
        label(x + 7, 206, s, 9.4, "#ffffff")
    for j, (key, name, ref) in enumerate(rows):
        y = 214 + j * 28
        if j % 2 == 0:
            rect(32, y, 382, 28, "#eff5f6")
        label(39, y + 18, key, 9, teal, 34, face="Helvetica-Bold")
        label(86, y + 18, name, 9.5, ink, 161)
        label(260, y + 18, ref, 9.2, dim, 147)
        line(32, y + 28, 563, color="#b9cbd1")
    for x in xs:
        line(x, 214, x, 662, color="#b9cbd1")
    label(32, 685, f1, 9.3, teal, 528)
    label(32, 704, f2, 9.3, dim, 528)
    label(32, 733, "異常・保留事項", 9, dim)
    line(108, 735, 563)
    label(32, 760, "再確認の条件", 9, dim)
    line(108, 762, 563)
    label(32, 786, "判定基準の出典", 9, dim)
    line(108, 788, 345)
    label(362, 786, "確認者", 9, dim)
    line(405, 788, 563)
    line(32, 799, 563)
    label(32, 814, "試作記録用紙　｜　設計値・試算値は実測値や許容値と区別して記録する。", 8.6, dim)
    label(563, 814, f"{n:02}   /   {len(NOTES):02}", 9, teal, face="Helvetica-Bold", align="right")
    c.showPage()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=TEMPLATE.with_suffix(".pdf"))
    parser.add_argument(
        "--font", type=Path, default=Path("/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf")
    )
    args = parser.parse_args()
    if args.out.suffix.lower() != ".pdf":
        parser.error("--out must be a PDF")
    pm.registerFont(TTFont("jp", str(args.font)))
    c = Canvas(str(args.out), pagesize=A4, invariant=True)
    c.setTitle("tokoguma　RS02 電池搭載版 検査記録")
    c.setAuthor("tokoguma")
    for sheet in read_template():
        page(c, *sheet)
    c.save()


if __name__ == "__main__":
    main()

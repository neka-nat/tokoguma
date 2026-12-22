"""Printable (handwritten) shop traveler. Interactive fields live in the app."""

from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from tools.catalog import require


def workbook(files, data, font):
    """Use the same plates, quantities, instructions and edition as the browser."""
    output = BytesIO()
    pdfmetrics.registerFont(TTFont("JP", str(font)))
    w, h = A4
    c = Canvas(output, pagesize=A4, invariant=True, pageCompression=1)
    c.setAuthor("tokoguma, neka-nat and tokoguma contributors")
    c.setTitle("tokoguma | 左前脚1本の作業票・無通電の仮組み")
    c.setSubject("製作ナビ・左前脚用に編集した記入シート")
    ink = "#16333C"
    gray = "#445F68"
    muted = "#526D74"
    line = "#BBCED0"
    green = "#00685D"
    orange = "#99451A"
    pale = "#E4F3EF"
    light = "#F2F6F7"
    white = "#FFFFFF"

    def lab(x, y, t, size=10, color=ink, width=None, face="JP", align="left"):
        t = str(t)
        length = pdfmetrics.stringWidth(t, face, size)
        if width and length > width:
            size *= width / length
            require(size >= 7.1, (t, size))
            length = width
        if align == "right":
            x -= length
        if align == "center":
            x -= length / 2
        require(0 <= x <= x + length <= w and 0 < y < h, (x, y, t, length))
        c.setFont(face, size)
        c.setFillColor(HexColor(color))
        c.drawString(x, h - y, t)

    def rect(x, y, wid, hei, fill):
        c.setFillColor(HexColor(fill))
        c.rect(x, h - y - hei, wid, hei, stroke=0, fill=1)

    def rule(x, y, end, color=line):
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(0.48)
        c.line(x, h - y, end, h - y)

    def box(x, y, side=9):
        c.setStrokeColor(HexColor(gray))
        c.setLineWidth(0.75)
        c.rect(x, h - y - side, side, side, stroke=1, fill=0)

    def section(y, label, tag=""):
        rect(32, y - 14, 531, 23, pale)
        rect(32, y - 14, 3, 23, green)
        lab(42, y + 2, label, 11.5, green)
        lab(554, y + 2, tag, 9, gray, 228, align="right")

    def par(x, y, text, limit=492, size=10, leading=14, color=ink):
        s = ""
        for ch in text:
            if pdfmetrics.stringWidth(s + ch, "JP", size) > limit:
                lab(x, y, s, size, color)
                s = ""
                y += leading
            s += ch
        if s:
            lab(x, y, s, size, color)
        return y

    def begin(n, title, note):
        rect(32, 25, 530, 2, green)
        lab(32, 49, "tokoguma", 15, ink, face="Helvetica-Bold")
        lab(133, 49, "製作ナビ    /    左前脚  FL", 10, gray)
        lab(562, 49, "無通電の仮組み   ・   実機未検証", 10, orange, align="right")
        lab(32, 80, title, 19, ink)
        lab(562, 79, f"FL     {n:02} / 06", 10, green, face="Helvetica-Bold", align="right")
        lab(32, 98, note, 9.4, gray, 530)
        lab(32, 120, "日付", 9, gray)
        rule(61, 122, 157)
        lab(173, 120, "記録者", 9, gray)
        rule(211, 122, 334)
        lab(352, 120, "個体・ロット", 9, gray)
        rule(420, 122, 562)
        rule(32, 794, 563)
        lab(
            32,
            808,
            "tokoguma, neka-nat and tokoguma contributors   /   製作ナビ用に再編集   /   CC BY 4.0",
            7.7,
            gray,
            436,
        )
        lab(562, 808, "設計 " + data["edition"][:10], 7.7, gray, align="right")
        lab(
            32,
            820,
            "github.com/neka-nat/tokoguma    ・    creativecommons.org/licenses/by/4.0/    ・    寸法は mm。通電・運転の判定には使えません。",
            7.3,
            gray,
            531,
        )
        c.linkURL("https://github.com/neka-nat/tokoguma", (32, h - 824, 173, h - 812))
        c.linkURL("https://creativecommons.org/licenses/by/4.0/", (182, h - 824, 340, h - 812))

    def purchasing():
        begin(
            1,
            "部材をそろえる",
            "数量は左前脚単体。試験・治具は別枠です。入数と必要数を区別し、現物で仕様を照合してからチェックします。",
        )
        rect(32, 136, 531, 21, ink)
        for x, t in [
            (40, "確認"),
            (71, "品名・仕様"),
            (268, "本体"),
            (306, "別枠"),
            (346, "参照先・注文コード"),
            (507, "手元数"),
        ]:
            lab(x, 150, t, 9, white)
        y = 157
        for i, v in enumerate(data["stock"]):
            key = v["id"]
            if i % 2 == 1:
                rect(32, y, 531, 18.8, light)
            if key in ["end", "stud", "608", "rubber", "jpin"]:
                rule(32, y, 563, green)
            box(43, y + 5, 8.7)
            lab(71, y + 12.5, v["name"], 9.1, ink, 186)
            lab(279, y + 12.5, str(v["qty"]) + v["unit"] if v["qty"] else "-", 9, ink, 33, align="center")
            lab(
                316,
                y + 12.5,
                str(v["extra"]) + v["unit"] if v["extra"] else "-",
                9,
                orange if v["extra"] else muted,
                32,
                align="center",
            )
            vendor = v["supplier"]
            text = vendor + "  " + v["code"]
            lab(346, y + 12.5, text, 8.5, green, 153)
            c.linkURL(v["url"], (345, h - y - 17, 498, h - y - 1))
            rule(507, y + 15, 552)
            y += 18.8
        rule(32, y, 563)
        lab(
            33,
            720,
            "リンクは型番・条件を照合するための候補です。最新の在庫、入数、適合と実装強度は未確認です。",
            9,
            orange,
            526,
        )
        lab(
            33,
            737,
            "インサートはJ03用に各1個を追加。TEC-M6-12.7は穴深さ14以上を実測。J02にはØ6ピン2本。",
            9,
            green,
            526,
        )
        c.linkURL(
            next(s["reference"] for s in data["stock"] if s["id"] == "m6i"), (33, h - 741, 557, h - 726)
        )
        lab(
            33,
            754,
            "足先ゴムはメーカー資料を参照。膝のナットは全高の違い、カラーは長さ・材質・公差を要確認。",
            9,
            ink,
        )
        lab(
            33,
            771,
            "隔壁側のM01、M3×16、M4×16、ピンと座金、配線、工具、予備はこの表の数量に含みません。",
            9,
            ink,
        )
        c.showPage()

    def fabrication():
        begin(
            2,
            "試験片・造形・金属加工",
            "Bambu Studioで6面版をプロジェクトとして開き、機種、ノズル、材料、向き、ブリムと支持材を確認します。",
        )
        section(149, "01・02で試し、03～06を各1個造形", "A1 mini  /  PETG  /  0.4 mmノズル")
        y = 182
        for i, el in enumerate(data["print"]):
            job = el["job"]
            k = el["id"]
            box(34, y - 5)
            lab(53, y + 4, str(i + 1).zfill(2), 11, green, face="Helvetica-Bold")
            thumb = ImageReader(BytesIO(files[el["thumb"]]))
            c.drawImage(thumb, 78, h - y - 25, width=41, height=41, mask="auto")
            lab(130, y + 2, el["title"] + "    " + k, 10.5, ink, 196)
            lab(
                560,
                y + 2,
                f"{job['g_each']:.2f} g   /   {job['minutes_each']} 分    ・    支持材"
                + ("あり" if job["support_on_bed"] else "なし"),
                9,
                green,
                210,
                align="right",
            )
            par(130, y + 18, el["notes"], 425, 8.6, 11, gray)
            rule(32, y + 35, 563)
            y += 54
        mass = sum(i["job"]["g_each"] for i in data["print"])
        minutes = sum(i["job"]["minutes_each"] for i in data["print"])
        lab(
            33,
            522,
            f"6面合計 {mass:.2f} g   /   {minutes // 60}時間{minutes % 60:02}分   ・   0.20 mm積層、外周4、充填35%、外側ブリム3。失敗・乾燥・段取りを除く見積もり。",
            9.3,
            green,
            529,
        )
        section(552, "金属部品と治具を準備", "M01～M04・J02を各1点")
        for i, el in enumerate(data["metal"]):
            y = 583 + 35 * i
            box(33, y - 8)
            lab(54, y + 1, el["id"], 10, green, face="Helvetica-Bold")
            lab(88, y + 1, el["title"], 9.5, ink, 95)
            par(191, y, el["notes"], 366, 9, 12, gray)
            rule(32, y + 21, 563)
        lab(
            33,
            769,
            "加工には単品STEPと加工穴表を使います。図のタップ穴は下穴径ではありません。公差や工具逃げは加工先と確認します。",
            9,
            orange,
            530,
        )
        c.showPage()

    def assembly(page, chapters):
        begin(
            page,
            "脚を組む   " + ("1 / 2" if page == 3 else "2 / 2"),
            "機体と脚を支持し、すべての給電元を隔離。強い反り、割れ、浮き、底付きや挟み込みがあれば中止します。",
        )
        y = 147
        for g in chapters:
            n = g["number"]
            section(
                y,
                f"{n:02}    " + g["title"],
                f"脚の組立図 p.{n + 1}    /    検査 " + "・".join(g["checks"]),
            )
            y += 31
            for task in g["tasks"]:
                box(36, y - 8)
                lab(57, y, task["title"], 10.5, ink)
                y = par(57, y + 15, task["text"], 499, 9.5, 12.7, gray) + 20
            y = par(37, y - 3, g["warning"], 520, 9, 11.9, orange) + 33
        if page == 3:
            require(y < 523, "workbook: instructions overflow")
            section(530, "締結前に実測", "出代だけでなく、両側の穴底に残る距離を確認")
            for idx, (t, at) in enumerate(
                [
                    ("軸", 40),
                    ("ピン長さ", 99),
                    ("出代", 184),
                    ("モーター穴", 247),
                    ("受け穴", 337),
                    ("残り・密着の所見", 415),
                ]
            ):
                lab(at, 555, t, 9, gray)
            for idx, name in enumerate(["HFE1", "HFE2", "HFE3", "KFE1", "KFE2", "KFE3"]):
                lab(40, 574 + idx * 21, name, 9.4, ink, face="Helvetica-Bold")
                for a, b in [(97, 167), (182, 228), (245, 322), (335, 400), (413, 557)]:
                    rule(a, 576 + idx * 21, b)
            rule(32, 695, 563)
            lab(34, 713, "出力面の現物照合", 11, green)
            for i, t in enumerate(
                [
                    "HFE  /  M4×16と外径8 t0.8の座金を各6個、ピン3本。大腿の保持用M3×10は別です。",
                    "KFE  /  M4×14と外径8 t0.8の座金を各6個、ピン3本。M02のピン穴と座ぐりの間は公称2.8です。",
                    "モーター固定用はボタンM3×10を3台に各9本。実際のねじ深さと底付きを確認してください。",
                ]
            ):
                lab(34, 732 + i * 16, t, 9.4, gray, 524)
            lab(
                34,
                783,
                "ピン番号はM01・M02の加工穴表順。単品STEPの (X, Z) は 1 (+10.392, −6)、2 (0, +12)、3 (−10.392, −6) です。",
                9,
                gray,
                528,
            )
            require(y <= 636, "workbook: instructions overflow")
        else:
            require(y <= 736, "workbook: instructions overflow")
            section(741, "ロッド締結後と膝の積層", "設計値との差を記入。差だけで合否を判定しないこと")
            for x, name, ref in [(38, "ロッド芯間", "180"), (306, "膝の積層", "20.0")]:
                lab(x, 774, name, 10, ink)
                lab(x + 116, 774, "− " + ref + " ＝", 10, ink)
                lab(x + 217, 774, "mm", 10, ink)
                for a, b in [(x + 54, x + 110), (x + 163, x + 212)]:
                    rule(a, 777, b)
        c.showPage()

    def record(page, rows):
        begin(
            page,
            "実測と所見   " + ("1 / 2" if page == 5 else "2 / 2"),
            "各欄は実測用です。括弧内は設計の目安で、公差や合否基準ではありません。未確認の項目は未判定とします。",
        )
        y = 148
        for item in rows:
            block = (
                ({"M01": 191, "M02": 132}.get(item["code"], 158))
                if page == 5
                else (214 if item["code"] == "M06" else 202)
            )
            section(y, "検査 " + item["code"] + "    " + item["item"], "現物記録   /   単位 mm")
            bottom = par(35, y + 27, item["how"], 521, 9.2, 12.3, gray)
            require(bottom < y + 45, "workbook: record overflow")
            fields = item["fields"] if item["code"] != "M02" else []
            if item["code"] == "M02":
                lab(
                    35,
                    y + 54,
                    "ピン6本分の測定は作業票3枚目に記録します。各穴底の残りと密着について所見を記入。",
                    9.4,
                    green,
                    520,
                )
            count = len(fields)
            cols = count if count <= 4 else 3 if count == 6 else 4
            for i, f in enumerate(fields):
                row, col = divmod(i, cols)
                cell = 526 / cols
                x = 35 + cell * col
                base = y + 55 + row * (33 if count == 6 else 39)
                label = f["title"] + (" (" + str(f["ref"]) + ")" if f["ref"] is not None else "")
                lab(x, base, label, 9, green, cell - 7)
                rule(x, base + 20, x + cell - 9)
            base = y + block - 67
            lab(35, base, "条件・所見", 9, gray)
            rule(92, base + 3, 560)
            lab(35, base + 23, "原ログ・基準の出典", 9, gray)
            rule(130, base + 26, 560)
            lab(35, base + 44, "判定    □ 未判定    □ 要見直し    □ 照合済み       確認者", 9, gray)
            rule(292, base + 47, 560)
            y += block
        if page == 6:
            lab(
                33,
                782,
                "膝の内輪側は内側から0.5＋7＋4＋7＋0.5＋1.0＝20.0が公称です。外側ナット下の座金は含みません。",
                9,
                orange,
                527,
            )
        c.showPage()

    purchasing()
    fabrication()
    assembly(3, data["steps"][:2])
    assembly(4, data["steps"][2:])
    record(5, data["tests"][:4])
    record(6, data["tests"][4:])
    c.save()
    return output.getvalue()

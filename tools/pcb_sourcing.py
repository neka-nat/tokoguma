"""Prepare quote requests from checked placements and a dated public stock list.

This module never contacts a supplier or changes a manufacturing BOM.
"""

import argparse
import csv
import hashlib
import html
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
STOCK = ROOT / "electronics/jlcpcb-stock.csv"
SUPPLIERS = ROOT / "electronics/supplier-parts.csv"
BOARDS = ("PWR1", "PDB1")
JLC = "https://jlcpcb.com/partdetail/"
BRANDS = {
    "Infineon": "Infineon Technologies",
    "UNI-ROYAL": "UNI-ROYAL(Uniroyal Elec)",
    "Vishay": "Vishay Intertech",
    "Eaton": "EATON",
    "TDK Electronics": "TDK",
    "TRACO Power": "TRACO POWER",
    "Microchip": "Microchip Tech",
}
# AHEV2291 is Panasonic's ordering number. The low-clamp TVS must keep its suffix.
D2 = "TPSMB64A-L"
U5 = "MCP6549-I/SL"
U5_CODE = "C640923"
U5_MOUSER = "https://www.mouser.fr/en/c/semiconductors/amplifier-ics/analog-comparators/?m=Microchip&series=MCP6549"
SPECIAL = {
    "AHEV2291": ("ALIAS", "HEV2AN-P-DC12V"),
    D2: ("CONSIGN", D2),
}
QUOTABLE = {"EXACT", "ALIAS"}
STATUS = {
    "NO_CODE": "番号未確定",
    "OUT_OF_STOCK": "在庫ゼロ",
    "SHORT": "数量不足",
    "LISTED": "掲載数内",
}
ROUTES = {
    "EXACT": "型番一致",
    "ALIAS": "メーカー別表記",
    "CONSIGN": "国内調達・支給の可否を確認",
    "UNKNOWN": "入手先未確認",
}
FACES = [f"{board} {face}" for board in BOARDS for face in ("Top", "Bottom")]
REQUEST = ["Manufacturer", "MPN", "Mount", *FACES, "Placements"]
STOCK_FIELDS = ["code", "mpn", "brand", "class", "stock", "as_of_utc"]


def read(path, key, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        if rows.fieldnames != fields:
            raise ValueError(f"Check columns of {path.name}")
        result = {}
        for row in rows:
            if (
                None in row
                or any(v is None or v.strip() != v for v in row.values())
                or not row[key]
                or row[key] in result
            ):
                raise ValueError(f"Invalid or duplicate {key} in {path.name} line {rows.line_num}")
            result[row[key]] = row
        return result


def suppliers(path=SUPPLIERS):
    rows = read(
        path,
        "mpn",
        [
            "manufacturer",
            "mpn",
            "route",
            "supplier_mpn",
            "digikey",
            "url",
            "mouser",
            "mouser_url",
            "packing",
            "note",
        ],
    )
    seen, other = set(), set()
    for mpn, row in rows.items():
        sku = row["digikey"]
        url = urlsplit(row["url"])
        if (
            (row["route"], row["supplier_mpn"]) != SPECIAL.get(mpn, ("EXACT", mpn))
            or not row["manufacturer"]
            or not row["note"]
            or url.scheme != "https"
        ):
            raise ValueError(f"Check purchasing route for {mpn}")
        if row["route"] == "CONSIGN":
            if sku or url.netloc != "www.littelfuse.com" or not url.path.endswith("/" + mpn.lower()):
                raise ValueError(f"Check manufacturer inquiry for {mpn}")
        elif (
            not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9./+-]*-ND", sku)
            or sku in seen
            or not re.fullmatch(r"www\.digikey\.(com|jp|at|ch)", url.netloc)
            or not re.fullmatch(
                r"/(ja|en)/products/detail/[^/]+/"
                + re.escape(row["supplier_mpn"].replace("/", "-").replace(" ", "-").replace(".", "-"))
                + r"/[0-9]+",
                url.path,
            )
        ):
            raise ValueError(f"Check DigiKey part for {mpn}")
        number, product = row["mouser"], urlsplit(row["mouser_url"])
        if mpn == U5:
            # Mouser publishes several incompatible packages on one series page.
            if (
                sku != U5 + "-ND"
                or number != "579-" + U5
                or number in other
                or row["packing"] != "Tube"
                or row["mouser_url"] != U5_MOUSER
            ):
                raise ValueError("Check the SOIC-14 tube listing for U5")
            other.add(number)
        elif row["route"] in QUOTABLE:
            if (
                not re.fullmatch(r"[0-9]{2,4}-[A-Za-z0-9./-]+", number)
                or number in other
                or product.scheme != "https"
                or not re.fullmatch(r"(www|no|pt)\.mouser\.(com|com\.tr|in|jp|fr|sg)", product.netloc)
                or not product.path.endswith("/" + row["supplier_mpn"].replace(" ", "-").replace("/", "-"))
                or "/ProductDetail/" not in product.path
            ):
                raise ValueError(f"Check Mouser part for {mpn}")
            other.add(number)
        elif number or row["mouser_url"]:
            raise ValueError(f"Unapproved product for {mpn}")
        seen.add(sku)
    if not {D2, U5} <= rows.keys():
        raise ValueError("PWR1 requires sourcing records for D2 and U5")
    return rows


def load_stock(path=STOCK):
    rows = read(path, "code", STOCK_FIELDS)
    for code, row in rows.items():
        if (
            not re.fullmatch(r"C[1-9][0-9]*", code)
            or not re.fullmatch(r"[0-9]+", row["stock"])
            or row["class"] not in {"Basic", "Extended"}
            or not row["mpn"]
            or not row["brand"]
        ):
            raise ValueError(f"Invalid stock entry {code}")
        datetime.strptime(row["as_of_utc"], "%Y-%m-%dT%H:%M:%SZ")
        row["stock"] = int(row["stock"])
    return rows


def references():
    """Use the original manufacturer references for new parts requests."""
    urls = {}
    for b in BOARDS:
        with (ROOT / "electronics" / b / "bom.csv").open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                if row["jlc_class"] == "Check" or row["mpn"] == U5:
                    value = row.get("reference", row.get("source"))
                    if not value.startswith("https://") or urls.setdefault(row["mpn"], value) != value:
                        raise ValueError(f"Check reference for {row['mpn']}")
    return urls


def group(boards, stock, sources):
    """Join by exact manufacturer and MPN. Each stock pool can be used once."""
    products, codes, urls = {}, {}, references()
    for ref, expected in (
        ("D2", ("Littelfuse", D2, "", "Top", "D_SMB")),
        ("U5", ("Microchip", U5, U5_CODE, "Bottom", "SOIC-14_3.9x8.7mm_P1.27mm")),
    ):
        part = boards["PWR1"]["parts"].get(ref, {})
        keys = ("manufacturer", "mpn", "jlcpcb", "layer", "package")
        if part.get("mount") != "SMD" or tuple(part.get(k) for k in keys) != expected:
            raise ValueError(f"Check PWR1 {ref} against the prototype sourcing plan")
    for board in BOARDS:
        for ref, item in boards[board]["parts"].items():
            mpn, maker, code, category, mount = (
                item[k] for k in ("mpn", "manufacturer", "jlcpcb", "jlc_class", "mount")
            )
            if code:
                obs = stock.get(code)
                if (
                    not obs
                    or obs["mpn"] != mpn
                    or obs["brand"] not in {maker, BRANDS.get(maker)}
                    or obs["class"] != category
                    or codes.setdefault(code, mpn) != mpn
                ):
                    raise ValueError(f"Check JLCPCB identity {code} for {mpn}")
            elif category != "Check" or mpn not in urls or not sources.get(mpn, {}).get("packing"):
                raise ValueError(f"Missing source review for {mpn}")
            if mpn in sources and maker != sources[mpn]["manufacturer"]:
                raise ValueError(f"Wrong manufacturer for {mpn}")
            spec = {
                "Manufacturer": maker,
                "MPN": mpn,
                "Mount": mount,
                "Class": category,
                "Code": code,
                "Footprint": item["package"],
                "Reference": urls.get(mpn, ""),
            }
            product = products.setdefault(mpn, {"spec": spec, "refs": {face: [] for face in FACES}})
            if (
                product["spec"] != spec
                or mount not in {"SMD", "THT"}
                or item["layer"] not in ("Top", "Bottom")
            ):
                raise ValueError(f"Inconsistent placement {board} {ref}")
            product["refs"][board + " " + item["layer"]].append(ref)
    if set(stock) != set(codes) or not sources.keys() <= products.keys():
        raise ValueError("Stock or supplier list is out of sync with the board set")
    # Each focused inquiry lists one position per board, with no PDB1 demand.
    for mpn, side, ref in ((D2, "Top", "D2"), (U5, "Bottom", "U5")):
        refs = products[mpn]["refs"]
        if refs["PWR1 " + side] != [ref] or sum(map(len, refs.values())) != 1:
            raise ValueError(f"Check the number of placements for {mpn}")
    return products


def sourcing_step(mpn, state):
    """Distinguish the assembler's proposed procurement method from vendor SKU matches."""
    if state == "LISTED":
        return "掲載在庫と実装ロスを再確認"
    if mpn == D2:
        return "指定品の直接調達を確認。不可なら国内小口購入と支給審査"
    if mpn == U5:
        return "Global Sourcingでチューブ品の全数と再包装費を見積もる"
    if state == "NO_CODE":
        return "メーカー型番で検索。未掲載なら部品登録を依頼"
    if state == "SHORT":
        return "Global Sourcingで不足分を含む全数を見積もる"
    return "事前購入の可否を確認。不可ならGlobal Sourcingで全数を見積もる"


def calculate(products, stock, sources, counts):
    if (
        set(counts) != set(BOARDS)
        or any(type(q) is not int or q < 0 for q in counts.values())
        or not any(counts.values())
    ):
        raise ValueError("Choose non-negative integer counts and at least one assembled board")
    rows = []
    for mpn, item in products.items():
        spec = item["spec"]
        code = spec["Code"]
        amounts = {key: len(refs) * counts[key.split()[0]] for key, refs in item["refs"].items()}
        qty = sum(amounts.values())
        if not qty:
            continue
        obs = stock.get(code, {})
        available = obs.get("stock")
        state = (
            "NO_CODE"
            if not code
            else "OUT_OF_STOCK"
            if not available
            else "SHORT"
            if available < qty
            else "LISTED"
        )
        src = sources.get(mpn, {})
        row = {
            **spec,
            **amounts,
            "Placements": qty,
            "Status": state,
            "Stock": obs.get("stock", ""),
            "Gap": max(0, qty - available) if code else "",
            "UTC": obs.get("as_of_utc", ""),
            "JLCPCB": JLC + code if code else "",
            "Next step": sourcing_step(mpn, state),
            "Route": src.get("route", "UNKNOWN") if state != "LISTED" else "",
            "Supplier MPN": src.get("supplier_mpn", ""),
            "DigiKey": src.get("digikey", ""),
            "Mouser": src.get("mouser", ""),
            "Mouser URL": src.get("mouser_url", ""),
            "Packing to confirm": src.get("packing", ""),
            "URL": src.get("url", ""),
            "Note": src.get("note", ""),
        }
        for face, refs in item["refs"].items():
            row[face + " refs"] = (
                " ".join(
                    sorted(
                        refs,
                        key=lambda ref: (
                            ref.rstrip("0123456789"),
                            int(re.search(r"[0-9]+$", ref)[0]),
                        ),
                    )
                )
                if amounts[face]
                else ""
            )
        rows.append(row)
    return sorted(
        rows,
        key=lambda r: (
            r["Status"] == "LISTED",
            r["Route"] in QUOTABLE,
            r["Manufacturer"],
            r["MPN"],
        ),
    )


def quantity(rows):
    return sum(r["Placements"] for r in rows)


def summary(rows, counts):
    pending = [r for r in rows if r["Status"] != "LISTED"]
    quoted = [r for r in pending if r["Route"] in QUOTABLE]
    times = [r["UTC"] for r in rows if r["UTC"]]
    return {
        "state": "QUOTE_ONLY",
        "counts": counts,
        "from_utc": min(times),
        "to_utc": max(times),
        "mpns": len(rows),
        "placements": quantity(rows),
        "by_status": {
            s: {"mpns": len(grouped), "placements": quantity(grouped)}
            for s in STATUS
            if (grouped := [r for r in rows if r["Status"] == s])
        },
        "inquire_mpns": len(pending),
        "inquire_placements": quantity(pending),
        "vendor_mpns": len(quoted),
        "vendor_placements": quantity(quoted),
        "review": [r["MPN"] for r in pending if r["Route"] not in QUOTABLE],
        "shortage": {r["Code"]: STATUS[r["Status"]] for r in pending if r["Code"]},
    }


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def jlc_draft(rows, counts):
    """Keep the externally shareable text free of project names and design data."""
    letters = {"PWR1": "A", "PDB1": "B"}
    active = [b for b in BOARDS if counts[b]]
    lines = [
        "To: support@jlcpcb.com",
        "Subject: Prototype PCBA parts sourcing and assembly feasibility",
        "",
        "Hello JLCPCB support team,",
        "",
        "Could you check sourcing and assembly for the following parts for a prototype?",
        "Please quote each board type separately. Quantities are total placements for",
        "each build, before attrition. The list covers only the parts needing review.",
        "",
    ]
    for board in active:
        title = f"Board {letters[board]} ({counts[board]} assembled)"
        lines.extend([title, "Manufacturer | Exact MPN | Mount | Top | Bottom"])
        for r in rows:
            top, bottom = r[board + " Top"], r[board + " Bottom"]
            if top + bottom:
                lines.append(f"{r['Manufacturer']} | {r['MPN']} | {r['Mount']} | {top} | {bottom}")
        lines.append("")
    lines.extend(
        [
            "For each MPN, please advise the JLCPCB part number if available, sourcing",
            "route (library, pre-order, Global Sourcing or consignment), MOQ, required",
            "extras per side, estimated cost and lead time to your assembly warehouse.",
            "Can you assemble all listed through-hole parts? Please flag any limits on",
            "height or weight, manual soldering charges or additional tooling.",
            "Please include any customs, inspection, certification and repacking fees.",
            "If a new part request is needed, please specify the documents required.",
        ]
    )
    if any(r["MPN"] == D2 for r in rows):
        lines.extend(
            [
                f"Can you source Littelfuse {D2} directly? If unavailable, please",
                "confirm new part registration and consignment from Japan. What tape",
                "length, spares, pricing documents and shipping approvals are required?",
            ]
        )
    if any(r["MPN"] == U5 for r in rows):
        lines.extend(
            [
                f"Please quote {U5} ({U5_CODE}, SOIC-14, tube) via Global Sourcing",
                "and include any repacking or manual placement charges.",
            ]
        )
    lines.extend(
        [
            "",
            "This is an inquiry only. No purchases or substitutions are authorized.",
            "Thank you.",
            "",
        ]
    )
    return "\n".join(lines)


def d2_draft(qty):
    return f"""宛先　info@j-rep.com
件名　Littelfuse {D2} の小口販売・納期のお問い合わせ（試作実装{qty}個分）

ジェイレップ株式会社　Littelfuseご担当者様

お世話になります。試作基板に使用する下記部品について、少量で入手できるか伺いたくご連絡いたしました。

メーカー　Littelfuse
希望型番　{D2}（末尾 -L 指定、単方向、逆スタンドオフ電圧 54.4 V、刻印 64AAL）
実装予定数　{qty}個（予備分は実装先の指定に合わせて追加予定）

カットテープでの有償小口販売を希望しています。最小発注数、販売単位、概算価格、国内納期をお知らせいただけますか。
海外の実装先への支給を予定しています。支給の可否と、型番・単価を記した購入証明、原産国、単体重量、ロット情報を提供いただけるかも伺えれば幸いです。
小口販売が難しい場合は、国内の小口取扱先、または評価用サンプルの供給条件と実装委託の可否をご教示ください。

今回は入手可否とお見積もりについての照会です。発注や代替品の手配は不要です。
どうぞよろしくお願いいたします。
"""


def pwr1_draft(qty, include_u5):
    """The two sourcing questions can be sent independently of the full RFQ."""
    tube = ""
    if include_u5:
        tube = f"""
Microchip {U5} ({U5_CODE}), SOIC-14, bottom, {qty} placements
Can Global Sourcing supply the tube version in this quantity? Please
confirm repacking, any manual placement fees, and the part number
to select in the assembly BOM once the parts are in our library.
"""
    return f"""To: support@jlcpcb.com
Subject: Prototype PCBA sourcing check for {D2}{' and ' + U5 if include_u5 else ''}

Hello JLCPCB support team,

Please check the following for {qty} assembled boards. Quantities below
exclude attrition. Please quote total pieces required per part, including
minimums and spares, estimated lead time and charges.

Littelfuse {D2}, unidirectional SMB (DO-214AA), top, {qty} placements
Can you source this exact -L part directly? If not, please confirm the
registration process and whether you accept cut tape consigned from
Japan. What tape length, pricing evidence and approvals would be required?
Can manufacturer samples be accepted with documented market pricing?
{tube}
This is an inquiry only. No purchases or substitutions are authorized.
Thank you.
"""


def write_quote(folder, rows, counts):
    pending = [r for r in rows if r["Status"] != "LISTED"]
    review = [r for r in pending if r["Route"] not in QUOTABLE]
    folder.mkdir()
    write_csv(folder / "rfq.csv", REQUEST, pending)
    write_csv(
        folder / "new-parts.csv",
        ["Manufacturer", "MPN", "Footprint", "Mount", "Packing to confirm", "Reference", "Placements"],
        [r for r in pending if not r["Code"]],
    )
    for vendor in ("DigiKey", "Mouser"):
        name = vendor + " Part Number"
        write_csv(
            folder / (vendor.lower() + ".csv"),
            [name, "Quantity"],
            [{name: r[vendor], "Quantity": r["Placements"]} for r in pending if r["Route"] in QUOTABLE],
        )
    (folder / "jlcpcb-en.txt").write_text(jlc_draft(pending, counts), encoding="utf-8")
    write_csv(
        folder / "review.csv",
        [*REQUEST, "Route", "Supplier MPN", "DigiKey", "URL", "Next step", "Note"],
        review,
    )
    if counts["PWR1"]:
        qty = counts["PWR1"]
        (folder / "D2-ja.txt").write_text(d2_draft(qty), encoding="utf-8")
        (folder / "pwr1-en.txt").write_text(
            pwr1_draft(qty, any(r["MPN"] == U5 for r in pending)), encoding="utf-8"
        )
    write_csv(
        folder / "plan.csv",
        [
            *REQUEST,
            "Class",
            "Code",
            "Status",
            "Stock",
            "Gap",
            "UTC",
            "JLCPCB",
            "Next step",
            "Route",
            "Supplier MPN",
            "DigiKey",
            "URL",
            "Mouser",
            "Mouser URL",
            "Footprint",
            "Packing to confirm",
            "Reference",
            "Note",
            *(face + " refs" for face in FACES),
        ],
        rows,
    )


def link(url, label, *, download=False):
    attr = " download" if download else ""
    return f'<a href="{html.escape(url)}"{attr}>{html.escape(label)}</a>'


def table_row(row):
    e = html.escape
    s = row["Status"]
    stock = f"{row['Stock']:,}" if row["Code"] else "—"
    if row["Code"]:
        stock += "<br>" + link(row["JLCPCB"], row["Code"])
    if s == "SHORT":
        stock += f"<br>不足 {row['Gap']}"
    refs = []
    for face in FACES:
        if row[face]:
            side = face.replace("Top", "表").replace("Bottom", "裏")
            refs.append(f"<b>{side} × {row[face]}</b><br><small>{e(row[face + ' refs'])}</small>")
    source = ""
    if row["Route"]:
        source = "<b>" + ROUTES[row["Route"]] + "</b>"
        if row["URL"]:
            source += "<br>" + link(
                row["URL"], "DigiKey " + row["DigiKey"] if row["DigiKey"] else "メーカーに照会"
            )
            if row["Mouser"]:
                source += "<br>" + link(row["Mouser URL"], "Mouser " + row["Mouser"])
            if row["Reference"]:
                source += "<br>" + link(row["Reference"], "メーカー資料")
            if row["Supplier MPN"] != row["MPN"]:
                source += "<br>" + e(row["Supplier MPN"])
    values = [
        f"<small>{e(row['Manufacturer'])}</small><br><strong>{e(row['MPN'])}</strong>",
        "<br>".join(refs),
        f"{row['Placements']}<br><small>{row['Mount']}</small>",
        STATUS[s] + "<br>" + stock,
        source,
        e(row["Next step"]) + ("<br><small>" + e(row["Note"]) + "</small>" if row["Note"] else ""),
    ]
    return "<tr>" + "".join("<td>" + v + "</td>" for v in values) + "</tr>"


def pwr1_guide(rows):
    parts = {r["MPN"]: r for r in rows}
    if D2 not in parts:
        return ""
    d2, u5 = parts[D2], parts[U5]
    if u5["Status"] == "LISTED":
        route = "掲載数内です。実装ロスを含めて注文画面で再確認します。"
    else:
        route = (
            f"掲載数は{u5['Stock']}個です。"
            + link("https://jlcpcb.com/features/global-sourcing-parts", "Global Sourcing")
            + "で全数と予備分を見積もり、再包装費と実装費を確認します。"
        )
    return f"""<section id="pwr1-parts">
<h2>PWR1　先に確認する2品種</h2>
<p><b>表面 D2　{D2}　{d2["Placements"]}個</b>　<span class="hold">小口供給・支給受入は未確認</span><br>
末尾は -L 指定、帯のある側が1番（BLOCK）です。JLCPCBが同一型番を直接手配できれば、そちらに一本化します。
難しければ<a href="https://www.j-rep.com/products/littelfuse/">ジェイレップ</a>で有償カットテープを見積もり、
小口に対応できない場合は<a href="https://www.zaikostore.com/zaikostore/mitesuguCoreStaff">コアスタッフ</a>で正規ルート品を探します。
<a href="{html.escape(d2['Reference'])}#page=4">メーカー公表値</a>は1個0.093 g、標準梱包は幅12 mmのテープで1巻3000個です。小口の販売単位は別途確認します。</p>
<p><b>裏面 U5　{U5}　{u5["Placements"]}個</b>　{link(u5["JLCPCB"], U5_CODE)}　SOIC-14・チューブ<br>
{route} 比較用　{link(u5["URL"], "DigiKey")}　{link(u5["Mouser URL"], "Mouser " + u5["Mouser"])}</p>
<p><b>購入前の確認</b>　D2の供給元と実装先を先に決め、実装先の指定する予備数・梱包と販売単位を照合します。
<a href="https://jlcpcb.com/help/article/how-to-consign-parts-to-jlcpcb">日本からの支給</a>には価格証明、原産国、単体重量と事前審査が必要です。
売買条件と取扱手数料（2026年12月11日版で最低1発送10米ドル）、送料、輸入預り金を確認し、Awaiting shipment の表示後に指定先へ発送します。
海外支給が難しければ<a href="https://240search.net/works01/">HSET</a>に国内工場を指定して支給実装の可否を確認します。
部品がそろい、1枚208点の実装を確認するまで基板の発注は保留です。</p>
<nav><a href="D2-ja.txt">ジェイレップ宛て照会文</a><a href="pwr1-en.txt">JLCPCB宛て個別照会文</a></nav>
</section>"""


def guide(runs, boards):
    """One static section per order scope. Links never change with filters or JS."""
    blocks, nav = [], []
    for key, (rows, meta) in runs.items():
        name = " ・ ".join(f"{b} {q}枚" for b, q in meta["counts"].items() if q)
        nav.append(link("#" + key, name))
        prefix = "" if key == "all" else key + "/"
        links = [
            ("rfq.csv", "照会用 CSV"),
            ("jlcpcb-en.txt", "JLCPCB 宛て英文"),
            ("new-parts.csv", "番号登録の参考 CSV"),
            ("digikey.csv", "DigiKey 見積用 CSV"),
            ("mouser.csv", "Mouser 見積用 CSV"),
            ("plan.csv", "全品種と配置 CSV"),
        ]
        if meta["review"]:
            links.append(("review.csv", "保留品 CSV"))
        if meta["counts"]["PWR1"]:
            links.append(("D2-ja.txt", "D2 国内照会文"))
            links.append(("pwr1-en.txt", "PWR1 調達方法の確認英文"))
        files = "".join(link(prefix + file, label, download=file.endswith(".csv")) for file, label in links)
        pending = [r for r in rows if r["Status"] != "LISTED"]
        details = "".join(table_row(r) for r in pending)
        hold = "、".join(html.escape(m) for m in meta["review"])
        if hold:
            hold = f"<p class='hold'>販売店2社の見積用CSVに含まれない品番　{hold}</p>"
        breakdown = "　／　".join(
            f"{STATUS[k]} {v['mpns']}品種 {v['placements']}点"
            for k, v in meta["by_status"].items()
            if k != "LISTED"
        )
        blocks.append(f"""<section id="{key}">
<h2>{name}</h2>
<div class="figures"><div>実装総数<b>{meta["mpns"]}品種 {meta["placements"]}点</b></div>
<div class="review">個別照会<b>{meta["inquire_mpns"]}品種 {meta["inquire_placements"]}点</b></div>
<div>うち販売品番の照合済み<b>{meta["vendor_mpns"]}品種 {meta["vendor_placements"]}点</b></div></div>
<p>{breakdown}</p>{hold}<nav>{files}</nav>
<table><thead><tr><th>メーカー・設計型番</th><th>実装面・位置</th><th>合計</th><th>JLCPCB<br>掲載数</th><th>照会先・販売品番</th><th>手配方法・注意点</th></tr></thead>
<tbody>{details}</tbody></table><a class="back" href="#top">先頭へ ↑</a></section>""")
    rows, meta = runs["all"]
    active = "　+　".join(
        f"{b} {html.escape(boards[b].get('revision', ''))}".strip()
        for b, count in meta["counts"].items() if count
    )
    choice = ""
    if len(runs) > 1:
        choice = "<strong>合算と単独の一覧は重複します。見積もる組み合わせを1つ選んでください。</strong>"
    when = meta["from_utc"].replace("T", " ")[:-1] + " ～ " + meta["to_utc"].replace("T", " ")[:-1] + " UTC"
    files = Path(__file__).with_name("pcb_sourcing.html").read_text(encoding="utf-8")
    return (
        files.replace("{{TIME}}", when)
        .replace("{{BOARDS}}", active)
        .replace("{{CHOICE}}", choice)
        .replace("{{PWR1}}", pwr1_guide(rows))
        .replace("{{NAV}}", "".join(nav))
        .replace("{{SECTIONS}}", "\n".join(blocks))
    )


def export(boards, folder, counts=None, stock_path=STOCK):
    sources = suppliers()
    stock = load_stock(stock_path)
    products = group(boards, stock, sources)
    if counts is None:
        counts = dict.fromkeys(BOARDS, 2)
    scenarios = {"all": counts}
    if all(counts.values()):
        for board in BOARDS:
            scenarios[board] = {b: q if b == board else 0 for b, q in counts.items()}
    runs = {}
    for key, build in scenarios.items():
        rows = calculate(products, stock, sources, build)
        runs[key] = (rows, summary(rows, build))
        write_quote(folder if key == "all" else folder / key, rows, build)
    (folder / "index.html").write_text(guide(runs, boards), encoding="utf-8")
    report = runs["all"][1]
    report["inputs"] = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in (stock_path, SUPPLIERS)}
    (folder / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, default=ROOT / "out/JLCPCB/r05")
    parser.add_argument("--out", type=Path, required=True, help="New directory outside the board kit")
    parser.add_argument("--stock", type=Path, default=STOCK)
    parser.add_argument("--pwr1", type=int, default=2)
    parser.add_argument("--pdb1", type=int, default=2)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or out.is_relative_to(args.kit.resolve()):
        parser.error("Choose a new output folder outside the original kit")
    data = (args.kit / "review.json").read_bytes()
    checksum = hashlib.sha256(data).hexdigest()
    if f"{checksum}  review.json" not in (args.kit / "SHA256SUMS").read_text().splitlines():
        parser.error("The kit review does not match SHA256SUMS")
    boards = json.loads(data)["boards"]
    for b in BOARDS:
        for file in ("bom.csv", f"{b}.kicad_pcb", f"{b}.kicad_sch"):
            digest = hashlib.sha256((ROOT / "electronics" / b / file).read_bytes()).hexdigest()
            if digest != boards[b]["sources"][file]:
                parser.error(f"Rebuild the JLCPCB kit after changing {b}/{file}")
    out.parent.mkdir(parents=True, exist_ok=True)
    report = export(boards, out, {"PWR1": args.pwr1, "PDB1": args.pdb1}, args.stock)
    print(out / "index.html")
    print(
        "QUOTE ONLY.",
        report["inquire_mpns"],
        "MPNs for inquiry.",
        report["review"],
        "excluded from distributor files.",
    )


if __name__ == "__main__":
    main()

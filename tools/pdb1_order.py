"""PDB1 purchasing and assembly checks. No supplier requests or orders."""

import csv
import hashlib
import html
from collections import Counter
from pathlib import Path

CAPS = ("C106", "C206", "C306", "C406")
# Keep manufacturer designations separate from supplier packaging.
BUY = (
    (("U1",), "RECOM Power", "RP50-4812SAW/P", "Mouser 919-RP50-4812SAW/P",
     "https://www.mouser.ie/en/ProductDetail/RECOM-Power/RP50-4812SAW-P?qs=bDnubaabCY%2FEi%2Fb3IO7lPA%3D%3D",
     "正論理の /P のみ。1入力＋、2入力−、4出力＋、6出力−。3・5番は実装して開放。"),
    (CAPS, "Nippon Chemi-Con", "EKYC800ELL122MM25S", "DigiKey 565-EKYC800ELL122MM25S-ND",
     "https://www.digikey.ch/en/products/detail/chemi-con/EKYC800ELL122MM25S/26120637",
     "80 V 1200 µF。Ø18 × 25 mm、ピッチ7.5 mm。＋端子を脚側へ。圧力弁上に5 mm以上確保。"),
)
LATER = frozenset(ref for refs, *_ in BUY for ref in refs)
# KiCad X2 in mm. Each pole has two distinct solder lands on F.Cu.
J2 = tuple((pin, net, x, y, 2.0, length)
           for pin, net, x in (("1", "/PD_12V", 168), ("2", "/PD_RTN", 172))
           for y, length in ((-101.75, 3.5), (-111, 6)))


def check_drills(holes):
    """Keep U1 and the four capacitors insertable after the SMT run."""
    required = Counter({(x, y, 1.3): 1 for x, ys in (
        (139.84, (-82.84, -90.46, -95.54)), (160.16, (-82.84, -93, -103.16))) for y in ys})
    required.update((x, y, 1.2) for x in (101.5, 109, 191, 198.5) for y in (-38.75, -161.25))
    if any(holes.get(k) != qty for k, qty in required.items()):
        raise ValueError("Missing or duplicate PDB1 insertion hole")
    if any(167 <= x <= 173 and -114 <= y <= -100 and d >= 0.8 for x, y, d in holes):
        raise ValueError("PDB1 J2 is surface mount")


def check_polarity(parts):
    for ref, part, rot, center, pin1 in (
        ("J2", "WAGO_2060-452_998-404", 0, [170, -107], [[168, -101.75], [168, -111]]),
        ("U1", "RP50-4812SAW_P", 0, [150, -93], [[139.84, -95.54]]),
        ("U2", "WQFN-20-1EP_3x4mm_P0.5mm_RVC", 180, [155, -114], [[156.4, -115.25]]),
        ("C2", "WCAP_PS_8x11.7", 0, [170, -92], [[166.5, -92]]),
        ("D1", "D_SOD-128", 0, [161.25, -115.2], [[159.05, -115.2]]),
    ):
        p = parts[ref]
        if (p["layer"] != "Top" or p["mount"] != ("THT" if ref == "U1" else "SMD")
                or (p["package"], p["rotation"], p["center"]) != (part, rot, center)
                or sorted(p["pin1"]) != sorted(pin1)):
            raise ValueError(f"Review {ref} orientation, package and pin 1")


def check_j2_copper(pads, side):
    if Counter(pads) != (Counter(p[:4] for p in J2) if side == "F" else Counter()):
        raise ValueError("Review J2 polarity and paired copper lands on both layers")


def check_lands(copper, mask, paste):
    pattern = Counter(p[2:] for p in J2)
    if Counter(copper) != Counter(J2) or Counter(mask) != pattern or Counter(paste) != pattern:
        raise ValueError("Verify WAGO entry side, copper, solder mask and paste")


def first_stage(bom, parts):
    """Fallback only. Fit every SMD and J1. Leave only five THT positions open."""
    if len(parts) != 110 or set(parts) != set(bom) or {r for r, p in bom.items() if not p["jlcpcb"]} != LATER:
        raise ValueError("Check all PDB1 placements and the two special-order MPNs")
    for refs, maker, mpn, *_ in BUY:
        for ref in refs:
            if ((bom[ref]["manufacturer"], bom[ref]["mpn"]) != (maker, mpn)
                    or parts[ref]["mount"] != "THT" or parts[ref]["layer"] != "Top"):
                raise ValueError(f"Review special order part {ref}")
    first = {r: p for r, p in parts.items() if r not in LATER}
    if (len(first) != 105 or {r for r, p in first.items() if p["mount"] == "THT"} != {"J1"}
            or not all(p["layer"] == "Top" and p["mount"] in ("SMD", "THT") and bom[r]["jlcpcb"]
                       for r, p in first.items())):
        raise ValueError("PDB1 first assembly must contain 104 numbered SMDs and J1")
    return first


def check_csv(folder, prefix, bom, cpl, first):
    def read(kind):
        with (folder / f"{prefix}-105-{kind}.csv").open(encoding="ascii", newline="") as stream:
            return list(csv.reader(stream, strict=True))[1:]

    expected = [row for row in bom if set(row[1].split(",")).isdisjoint(LATER)]
    actual, positions = read("BOM"), read("CPL")
    if (actual != expected or len(actual) != 31 or not all(row[3] for row in actual)
            or positions != [row for row in cpl if row[0] not in LATER]
            or Counter(r for row in actual for r in row[1].split(",")) != Counter(first.keys())
            or Counter(row[0] for row in positions) != Counter(first.keys())):
        raise ValueError("First-stage BOM/CPL must be exact subsets of the reviewed board")


def write_table(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        csv.writer(stream, lineterminator="\n").writerows(rows)


def quote_table(inventory, parts):
    """Net quantities for alternative builds. No attrition or reservation assumed."""
    rows = [("Designators", "Manufacturer", "MPN", "Mount", "Layer", "JLCPCB Part #",
             "Qty for 1", "Qty for 2", "Qty for 5", "Full assembly", "Split assembly")]
    listed = set()
    for name, refs, qty, mount, maker, mpn, _, code, top, bottom in inventory:
        if name != "PDB1":
            continue
        ids = refs.split()
        if qty != len(ids) or not ids or top != qty or bottom:
            raise ValueError(f"Review PDB1 assembly counts for {mpn}")
        for ref in ids:
            item = parts.get(ref, {})
            if (ref in listed or tuple(item.get(k) for k in ("manufacturer", "mpn", "mount", "layer", "jlcpcb"))
                    != (maker, mpn, mount, "Top", code) or bool(code) != (ref not in LATER)):
                raise ValueError(f"Review PDB1 sourcing for {ref}")
            listed.add(ref)
        rows.append((refs, maker, mpn, mount, "Top", code, qty, qty * 2, qty * 5, "Fit",
                     "Stage 1" if code else "Stage 2"))
    products = {r[1:3] for r in rows[1:]}
    if listed != set(parts) or len(listed) != 110 or len(products) != 33 or len(rows) != 34:
        raise ValueError("Expected the 110 PDB1 placements once each, grouped into 33 products")
    return rows


def write(root, board, inventory):
    """Generate the order and receiving sheets without making supplier requests."""
    prefix = f"PDB1-{board['revision']}"
    parts = board["parts"]
    first = first_stage(parts, parts)
    folder = root / "PDB1-105"
    paths = sorted(folder.glob(f"{prefix}-105-*"))
    if (len(paths) != 3 or (folder / f"{prefix}-105-Gerber.zip").read_bytes()
            != (root / "PDB1" / f"{prefix}-Gerber.zip").read_bytes()):
        raise ValueError("Both PDB1 jobs require the identical PCB and stencil")
    info = dict(factory=sorted(parts), fallback=sorted(first), deferred=sorted(LATER), j2=J2,
                files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    write_table(root / "PDB1-quantities.csv", quote_table(inventory, parts))
    write_table(root / "PDB1-completion.csv", [
        ("取付位置", "メーカー", "メーカー型番", "取付", "1枚", "2枚", "5枚", "販売店と品番", "販売例", "実装時の確認"),
        *((" ".join(refs), maker, mpn, parts[refs[0]]["mount"], len(refs), 2 * len(refs), 5 * len(refs),
           sku, url, note) for refs, maker, mpn, sku, url, note in BUY),
    ])
    write_table(root / "PDB1-J2.csv", [
        ("Pin", "Net", "Gerber_X_mm", "Gerber_Y_mm", "Width_mm", "Length_mm", "Solder", "Polarity", "Retention"),
        *((f"J2.{pin}", net, f"{x:.2f}", f"{y:.2f}", w, h, "", "", "") for pin, net, x, y, w, h in J2),
    ])
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    buy = []
    for refs, maker, mpn, sku, url, note in BUY:
        buy.append(f'<tr><td>{" ".join(refs)}<small>{html.escape(maker)}</small></td>'
                   f'<td><strong>{html.escape(mpn)}</strong><br><a href="{html.escape(url)}">{sku}</a></td>'
                   f'<td data-qty="{len(refs)}">{len(refs) * 2}</td><td>{html.escape(note)}</td></tr>')
    pins = "".join(f"<tr><td>J2.{pin}</td><td>{net[1:]}</td><td>{x:.2f}</td><td>{y:.2f}</td><td>{w} × {h}</td></tr>"
                   for pin, net, x, y, w, h in J2)
    html_out = template.replace("{{BUY}}", "".join(buy)).replace("{{PINS}}", pins)
    if "{{" in html_out or not all(path.name in html_out for path in paths):
        raise ValueError("Check PDB1 order sheet and file links")
    (root / "PDB1-order.html").write_text(html_out, encoding="utf-8")
    return info

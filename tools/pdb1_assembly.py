"""Generate the offline assembly drawing and population matrix for PDB1.

Called after KiCad has validated the project, positions and X2 data. Render
plots as inert SVG images and keep coordinates in the KiCad page frame.
"""

import base64
import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from tokoguma.onboard import boards, pdb1

LAYERS = ("F.Cu", "B.Cu", "F.Mask", "B.Mask", "F.Paste", "F.Silkscreen")
SECTIONS = ("12 V", *(f"M{n} {leg}" for n, leg in enumerate(pdb1.LEGS, 1)))


def page(x, y):
    return round(pdb1.ORIGIN[0] + x, 5), round(pdb1.ORIGIN[1] - y, 5)


def plot(path):
    # Use the page coordinates of the PCB. No fit-to-page or mirrored plots.
    data = path.read_text()
    data = data[data.index("<svg") :]
    view = list(map(float, ET.fromstring(data).attrib["viewBox"].split()))
    if view[:2] != [0, 0] or not (296 < view[2] < 298 and 209 < view[3] < 211):
        raise ValueError("Expected A4 page at the unmodified KiCad origin")
    return [*view[2:], base64.b64encode(data.encode()).decode()]


def components(bom, netlist, pads, pin_net):
    """One row per fitted part, lead pair or test point. No placement of copper."""
    with bom.open(encoding="utf-8-sig", newline="") as stream:
        parts = {
            p: row for row in csv.DictReader(stream) if row["scope"] == "fit" for p in row["ref"].split()
        }
    specs = {e.get("ref"): e for e in ET.parse(netlist).findall(".//components/comp")}
    pinmap = {}
    for key, xy in pads.items():
        ref, num = key.split(".")
        pinmap.setdefault(ref, []).append([int(num.removesuffix("b")), *page(*xy), pin_net[key.removesuffix("b")]])

    def section_of(ref):
        return int(re.search(r"\d+", ref)[0]) // 100

    for ref in sorted(pinmap, key=lambda r: (section_of(r), r)):
        section = section_of(ref)
        if ref in parts:
            row = parts[ref]
            note, mpn, maker = row["note"], row["mpn"], row["manufacturer"]
            if ref == "J1":
                note += "。1 入力＋、2 戻り。PWR1のF5、J7を経由。"
            elif ref == "J2":
                note += "。赤をPD1の＋、黒を−へ。PiのGPIOには接続しません。"
        else:
            mpn, maker = "", ""
            if ref.startswith("TP"):
                note = {
                    "TP5": "U2のIMON。TP4基準。高インピーダンスで観測。実電流は別途計測します。",
                    "TP6": "U1出力、U2の手前。TP4基準。TP3と比較します。電力供給に使いません。",
                }.get(ref, "基板上の測定点。電力供給には使いません。計測器の接地に注意。")
            else:
                note = {
                    "01": f"PWR1からXT{section}経由（基板表記PB M{section}）。1 BUS＋、2 RTN。",
                    "02": "脚側のモータ3台へ。1 BUS＋、2 RTN。",
                    "03": "RD専用。2 Ω、14 AWG。1 BUS＋、2 SW。2番はRTNに接続しないこと。",
                }[ref[-2:]]
        yield {
            "ref": ref,
            "scope": SECTIONS[section],
            "value": specs[ref].findtext("value"),
            "package": specs[ref].findtext("footprint").split(":")[-1],
            "manufacturer": maker,
            "mpn": mpn,
            "note": note,
            "pins": sorted(pinmap[ref]),
        }


def populate(path, parts):
    """Explicitly exclude the 12 V island and other legs from the M1-only sample."""
    fields = ("ref", "scope", "value", "manufacturer", "mpn", "package")
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=[*fields, "full", "M1_only", "12V_only"], lineterminator="\n")
        wr.writeheader()
        for part in parts:
            if part["mpn"]:
                wr.writerow(
                    {
                        **{k: part[k] for k in fields},
                        "full": 1,
                        "M1_only": int(part["scope"] == SECTIONS[1]),
                        "12V_only": int(part["scope"] == SECTIONS[0]),
                    }
                )


def add_mounting(parts, full, smd):
    """Cross-check the fitted parts against KiCad, including the through-hole side."""
    with full.open(encoding="utf-8-sig", newline="") as stream:
        sides = {}
        for r in csv.DictReader(stream, strict=True):
            ref = r["Ref"]
            if ref in sides or r["Side"] != "top":
                raise ValueError(f"PDB1: unexpected footprint or side {ref}")
            sides[ref] = "F"
    with smd.open(encoding="utf-8-sig", newline="") as stream:
        surface = {r["Ref"] for r in csv.DictReader(stream, strict=True)}
    fitted = {p["ref"] for p in parts if p["mpn"]}
    leads = {f"J{n}0{i}" for n in range(1, 5) for i in range(1, 4)}
    if sides.keys() != fitted | leads or not surface <= fitted:
        raise ValueError("PDB1: wrong placement inventory")
    for p in parts:
        if p["mpn"]:
            p["side"] = sides[p["ref"]]
            p["through"] = p["ref"] not in surface


def generate(tmp, board, cli, pads, nets, vias):
    plots = tmp / "plots"
    cli(
        "pcb",
        "export",
        "svg",
        "-l",
        ",".join(LAYERS),
        "--mode-multi",
        "--page-size-mode",
        "1",
        "--exclude-drawing-sheet",
        "--drill-shape-opt",
        "0",
        "-o",
        plots,
        board,
    )
    parts = list(components(board.with_name("bom.csv"), tmp / "PDB1.xml", pads, nets))
    counts = [sum(p["scope"] == s and bool(p["mpn"]) for p in parts) for s in SECTIONS]
    if counts != [14, 24, 24, 24, 24] or len(parts) != 144:
        raise ValueError("Unexpected PDB1 population")
    full = tmp / "PDB1-positions.csv"
    cli("pcb", "export", "pos", "--units", "mm", "--format", "csv", "--side", "both", "-o", full, board)
    add_mounting(parts, full, tmp / "PDB1-smd-origins.csv")
    full.unlink()
    populate(tmp / "PDB1-population.csv", parts)
    drawings = {k: plot(plots / ("PDB1-" + k.replace(".", "_") + ".svg")) for k in LAYERS}
    holes = [[*page(x, y), d] for x, y, d, _ in pdb1.bores()]
    holes += [[*page(x, y), diameter / 2] for (x, y), (_, diameter) in vias.items()]
    data = {
        "layers": drawings,
        "outline": [page(*pt) for pt in pdb1.OUTLINE],
        "holes": holes,
        "parts": parts,
        "sections": SECTIONS,
    }
    write_view(tmp / "PDB1-assembly.html", "PDB1", "183 × 164", data, board.parent)


def write_view(destination, name, size, data, source):
    """Shared offline viewer. Plot data are in KiCad A4 coordinates."""
    html = Path(__file__).with_suffix(".html").read_text()
    rev = boards.revision(source, name)
    html = html.replace("{{BOARD}}", name).replace("{{SIZE}}", size).replace("{{REVISION}}", rev)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    html = html.replace("{{DRAWING}}", payload)
    boards.drawing_parts(html, name, rev)
    destination.write_text(html, encoding="utf-8")

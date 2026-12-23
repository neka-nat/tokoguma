# /// script
# requires-python = ">=3.11"
# dependencies = ["gerbonara==1.6.3", "shapely==2.2.0"]
# ///
"""Build and check the two JLCPCB web file sets locally. No network or order API.

The KiCad 9 interpreter runs separately from the geometry dependencies. The
native board is authoritative. Only a copy is used for the internal routing.
"""

import argparse
import csv
import hashlib
import html
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from tokoguma.onboard import boards
from tools import pdb1_order

REV = "r06"
BOARD_REV = {"PWR1": "r05", "PDB1": REV}
PASSAGES = ((129, -144), (160, -139))  # H9, H10 in the Gerber coordinate system
BOM_HEADER = ("Comment", "Designator", "Footprint", "JLCPCB Part #")
CPL_HEADER = ("Designator", "Mid X", "Mid Y", "Rotation", "Layer")
# Expected counts are independent of the input files. Wire pads and test
# points are never placements. A blank match still needs procurement and fit.
SPECS = {
    "PWR1": dict(size=(174, 112), layers=4, thickness=2.0, top=24, bottom=166, tht=18, pth=340, npth=7),
    "PDB1": dict(size=(183, 164), layers=2, thickness=1.6, top=104, bottom=0, tht=6, pth=173, npth=33),
}
# The printed order guide states these per-board quantities even without JS.
POPULATION = {
    "PWR1": {"Basic": 87, "Extended": 109, "Check": 12},
    "PDB1": {"Basic": 24, "Extended": 81, "Check": 5},
}
UNMATCHED = {
    "PWR1": {"C11", "C12", "C13", "C14", "D1", "D2", "F7", "K1", "K2", "K3", "RS1", "RS2"},
    "PDB1": {"U1", "C106", "C206", "C306", "C406"},
}
ASSEMBLY_NOTES = {
    "EKZN800ELL152MMP1S": "80 V、1500 µF。極性と圧力弁の上部空間",
    "XFD11K45CA-M3/I": "双方向、45 V、DO-218AC。端子1はPACK、放熱面2はGND",
    "TPSMB64A-L": "末尾 -L、単方向、54.4 V。帯はパッド1（BLOCK）側",
    "0885002.DR": "885シリーズ、2 A。DC遮断定格",
    "AHEV2291": "12 Vコイル。端子配列とはんだ付け、重量物の保持",
    "WSLP39212L500FEA": "RS1は2.5 mΩ、5 W。RS2と同じ外形",
    "WSLP39214L000FEA": "RS2は4 mΩ、5 W。RS1と同じ外形",
    "RP50-4812SAW/P": "12 V 4.2 A 正論理 /P。上面図と照合し3・5番は開放",
    "EKYC800ELL122MM25S": "80 V、1200 µF。極性と上部空間、Ø18 × 25 mm、ピッチ7.5 mm",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def write_csv(path, header, data):
    with path.open("w", encoding="utf-8-sig" if path.name == "sourcing.csv" else "ascii", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(data)


def order(ref):
    letters, digits = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
    return letters, int(digits)


def load_bom(name, entries):
    parts = {}
    for row in entries:
        fitted = row["type"] in ("SMD", "THT") if name == "PWR1" else row["scope"] == "fit"
        if not fitted:
            continue
        refs = row.get("refs", row.get("ref")).split()
        code, category = row["jlcpcb"], row["jlc_class"]
        require(refs and len(refs) == int(row["qty"]), f"Quantity mismatch {refs}")
        require(row["manufacturer"] and row["mpn"] not in ("", "-"), f"Missing MPN {refs}")
        if category == "Check":
            require(not code, f"Unconfirmed number {refs}")
        else:
            require(category in ("Basic", "Extended") and re.fullmatch(r"C[1-9]\d+", code),
                    f"Invalid JLCPCB number or class {refs}")
        for ref in refs:
            require(ref not in parts and re.fullmatch(r"[A-Z]+\d+", ref), f"Invalid designator {ref}")
            parts[ref] = row
    require({r for r, v in parts.items() if not v["jlcpcb"]} == UNMATCHED[name],
            f"{name} sourcing status changed. Review all unresolved references.")
    require(Counter(v["jlc_class"] for v in parts.values()) == POPULATION[name],
            f"{name} parts classification changed. Review the order guide.")
    return parts


def review(name, source, folder, version):
    report = json.loads((folder / "review.json").read_text())
    require(report["hardware"] == "UNTESTED" and report["kicad"] == version, f"{name} review required")
    if name == "PWR1":
        require(report["release"] is False and report["schematic_parity"]
                and report["erc"] == report["drc"] == 0, "PWR1 review failed")
    else:
        require(report["issues"] == dict(erc=0, drc=0, parity=0, unconnected=0), "PDB1 review failed")
        require("PDB1-F_Paste.gbr" in report["outputs"] and
                report.get("stencil", {}).get("status") == "FOR_DFM_REVIEW", "Recheck PDB1 paste and foil")
    for key in (name + ".kicad_pcb", name + ".kicad_sch", name + ".kicad_pro", "bom.csv"):
        require(key in report["sha256"], f"Missing review input {key}")
    for key, checksum in report["sha256"].items():
        base = ROOT / "src/tokoguma/onboard" if key == "pwr1_layout.csv" else source
        require(digest(base / key) == checksum, f"Re-run {name} checks after changing {key}")
    for key, checksum in report["outputs"].items():
        require(digest(folder / key) == checksum, f"Stale {name} output {key}")
    require((source / "bom.csv").read_bytes() == (folder / "bom.csv").read_bytes(), f"Stale {name} BOM")
    rev = boards.revision(source, name)
    require(BOARD_REV[name] == "r" + rev.replace(".", ""), f"{name} kit revision")
    drawing = f"{name}-assembly.html"
    require(drawing in report["outputs"], f"Missing assembly drawing: {name}")
    boards.drawing_parts((folder / drawing).read_text(encoding="utf-8"), name, rev)
    return report["sha256"]


def center(fp):
    body = fp["body"]
    if len(body) == 3:
        return body[:2]
    x, y, u, v = body
    return [round((x + u) / 2, 6), round((y + v) / 2, 6)]


def check_positions(name, bom, parts, raw, checked):
    spec = SPECS[name]
    wires = {f"J{n}0{j}" for n in range(1, 5) for j in range(1, 4)} if name == "PDB1" else set()
    positions = {r["Ref"]: r for r in raw}
    require(len(raw) == len(positions) and set(positions) == set(bom) | wires
            and set(parts) == set(bom), f"{name} placement list mismatch")
    compare = {r for r, f in parts.items() if name == "PWR1" or f["mount"] == "SMD"}
    require(len(checked) == len(compare) and {r["Ref"] for r in checked} == compare
            and all(r == positions[r["Ref"]] for r in checked), f"{name} review POS mismatch")
    counts = Counter((f["mount"], f["layer"]) for f in parts.values())
    require(counts == Counter({("SMD", "Top"): spec["top"], ("SMD", "Bottom"): spec["bottom"],
                       ("THT", "Top"): spec["tht"]}), f"{name} side or population mismatch")
    for ref, fp in parts.items():
        r = positions[ref]
        require(r["Package"] == fp["package"] and r["Side"].title() == fp["layer"]
                and r["Val"] == fp["value"] and float(r["Rot"]) % 360 == fp["rotation"]
                and [float(r["PosX"]), float(r["PosY"])] == fp["origin"] and fp["pin1"]
                and fp["number"] == bom[ref]["jlcpcb"], f"Position, part or orientation mismatch {name} {ref}")
        if name == "PWR1":
            require(bom[ref]["type"] == fp["mount"], f"Incorrect mounting {ref}")
        fp["center"] = center(fp)
    if name == "PDB1":
        pdb1_order.check_polarity(parts)
        require(parts["J2"]["value"] == bom["J2"]["mpn"] == "2060-452/998-404", "Check J2 MPN")


def upload_rows(bom, parts):
    groups = {}
    cpl = []
    for ref in sorted(parts, key=order):
        fp, item = parts[ref], bom[ref]
        key = (item["mpn"], item["manufacturer"], fp["package"], item["jlcpcb"])
        groups.setdefault(key, []).append(ref)
        cpl.append([ref, *(f"{x:.6f}" for x in fp["center"]), f"{fp['rotation']:.6f}", fp["layer"]])
    # Manufacturer is essential for unlisted parts, especially PWR1 D1.
    rows = [[mpn if number else f"{maker} {mpn}", ",".join(refs), package, number]
            for (mpn, maker, package, number), refs in groups.items()]
    return rows, cpl


def cli(*args):
    subprocess.run(["kicad-cli", *args], check=True, stdout=subprocess.DEVNULL)


def drill_map(path):
    """Read the separate, metric, round-hole Excellon programs produced by KiCad 9."""
    text = path.read_text()
    require("METRIC" in text and "G90" in text and "G85" not in text, "Check drill units or slots")
    tools = {}
    tool = None
    holes = Counter()
    for line in text.splitlines():
        if m := re.fullmatch(r"T(\d+)C([\d.]+)", line):
            tools[m[1]] = float(m[2])
        elif m := re.fullmatch(r"T(\d+)", line):
            tool = tools[m[1]]
        elif line.startswith(("X", "Y")):
            m = re.fullmatch(r"X(-?[\d.]+)Y(-?[\d.]+)", line)
            require(m and tool, f"Unexpected drill {line}")
            holes[float(m[1]), float(m[2]), tool] += 1
    require(holes and max(holes.values()) == 1, f"Empty or duplicate drills in {path.name}")
    return holes


def silk_width(text):
    """Widen only drawing apertures in the Legend plots. Never change a pad flash."""
    require("%TF.FileFunction,Legend," in text, "Not a legend plot")
    for aperture, value in re.findall(r"^%ADD(\d+)C,([\d.]+)\*%$", text, re.M):
        if float(value) >= 0.15:
            continue
        require(value in ("0.120000", "0.140000"), f"Unexpected thin stroke {value}")
        for block in text.split(f"\nD{aperture}*\n")[1:]:
            group = re.split(r"\nD\d+\*", block, maxsplit=1)[0]
            require("D03*" not in group, "Thin aperture also used as a flash")
        text = text.replace(f"%ADD{aperture}C,{value}*%", f"%ADD{aperture}C,0.150000*%")
    return text


def plot(pcb, dest, layers):
    cli("pcb", "export", "gerbers", "--no-protel-ext", "--subtract-soldermask", "--precision", "6",
        "-l", ",".join(layers), "-o", str(dest) + "/", pcb)
    cli("pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
        "--excellon-separate-th", "-o", str(dest) + "/", pcb)


def fabrication(name, pcb, dest, routed):
    layers = ["F.Cu", "B.Cu", "F.Mask", "B.Mask", "F.Silkscreen", "B.Silkscreen", "F.Paste", "Edge.Cuts"]
    if name == "PWR1":
        layers.extend(["In1.Cu", "In2.Cu", "B.Paste"])
    dest.mkdir()
    plot(pcb, dest, layers)
    holes = {t: f"{name}-{t}.drl" for t in ("PTH", "NPTH")}
    if name == "PDB1":
        # Keep the original copper, solder mask, paste and legends. Only the
        # profile and NPTH program may come from the routing drawing.
        cli("pcb", "drc", "--severity-all", "--all-track-errors", "--exit-code-violations",
            "--format", "json", "-o", routed / "route.json", routed / pcb.name)
        plot(routed / pcb.name, routed, ["Edge.Cuts"])
        for t, file in holes.items():
            expected = drill_map(dest / file)
            if t == "NPTH":
                for x, y in PASSAGES:
                    require(expected.pop((x, y, 13), 0) == 1, "Missing PDB1 clearance hole")
            require(expected == drill_map(routed / file), f"PDB1 {t} routing delta")
        for file in (holes["NPTH"], "PDB1-Edge_Cuts.gbr"):
            shutil.copyfile(routed / file, dest / file)
    for t, file in holes.items():
        program = drill_map(dest / file)
        require(len(program) == SPECS[name][t.lower()] and all(0.2 <= d <= 6.3 for x, y, d in program),
                f"Check {name} {t} drill count and size")
        if name == "PDB1" and t == "PTH":
            pdb1_order.check_drills(program)
    files = [dest / f"{name}-{v.replace('.', '_')}.gbr" for v in layers]
    for file in files:
        if file.name.endswith("Silkscreen.gbr"):
            file.write_text(silk_width(file.read_text()))
    return files + [dest / path for path in holes.values()]


def check_edges(name, geometry, profile):
    import shapely as s
    from gerbonara import graphic_primitives as graphic
    from gerbonara.utils import MM

    def key(p, q):
        return tuple(sorted((tuple(p), tuple(q))))

    edges = Counter(key(a, b) for a, b in geometry["edges"])
    arcs = Counter()
    for item in profile.objects:
        (draw,) = item.to_primitives(MM)
        a, b = (draw.x1, draw.y1), (draw.x2, draw.y2)
        if isinstance(draw, graphic.Line):
            edges[key(a, b)] -= 1
        else:
            require(isinstance(draw, graphic.Arc) and draw.clockwise, "Unexpected milling operation")
            arcs[draw.cx, draw.cy, a, b] += 1
    expected, passages = Counter(), []
    if name == "PDB1":
        for x, y in PASSAGES:
            passages.append((s.Point(x, y), 6.5))
            for delta in (6.5, -6.5):
                expected[x, y, (x + delta, y), (x - delta, y)] = 1
    require(not any(edges.values()) and arcs == expected, "Gerber profile differs from design")
    (board,) = s.get_parts(s.polygonize([s.LineString(line) for line in geometry["edges"]]))
    x, y, u, v = board.bounds
    require(board.is_valid and (u - x, v - y) == SPECS[name]["size"], f"{name} outline size")
    def clearance(box):
        shape = s.Point(*box[:2]) if len(box) == 3 else s.box(*box)
        if not board.contains(shape):
            return -1.0
        gaps = [board.boundary.distance(shape)]
        gaps.extend(point.distance(shape) - radius for point, radius in passages)
        return min(gaps) - (box[2] if len(box) == 3 else 0)

    for ref, fp in geometry["parts"].items():
        for drawing, field in (("courtyard", "edge_mm"), ("body", "body_edge_mm")):
            gap = clearance(fp[drawing])
            require(gap >= 2.5, f"Edge clearance {name} {ref} {drawing} {gap} mm")
            fp[field] = round(gap, 5)
    return list(board.exterior.coords)


def spacing(a, b):
    """Applicable cells of JLCPCB's minimum SMD spacing table, in mm.

    https://jlcpcb.com/help/article/minimum-spacing-for-smd-components
    The table does not specify larger passives or power packages.
    """
    kinds = ("0805", "1206", "TQFP", "SOIC", "SOT", "QFN")
    limits = ((0.18, 0.25, 0.50, 0.40, 0.20, 1.0),
              (0.25, 0.35, 0.50, 0.40, 0.20, 1.0),
              (0.50, 0.50, 1.25, 1.25, 1.00, 1.0),
              (0.40, 0.40, 1.25, 0.50, 0.40, 1.0),
              (0.20, 0.20, 1.00, 0.40, 0.40, 1.0),
              (1.00, 1.00, 1.00, 1.00, 1.00, 1.0))
    i, j = (next((n for n, k in enumerate(kinds) if k in v), None) for v in (a, b))
    return limits[i][j] if None not in (i, j) else None


def check_print(mask, silk, paste, geometry, side):
    """Measure the plotted ink before negative mask clipping, in millimetres."""
    import shapely as s
    from gerbonara import graphic_primitives as g
    from gerbonara.utils import MM

    def primitive(p):
        if isinstance(p, g.Circle):
            return s.Point(p.x, p.y).buffer(p.r, quad_segs=64)
        if isinstance(p, g.Line):
            return s.LineString([(p.x1, p.y1), (p.x2, p.y2)]).buffer(p.width / 2, quad_segs=32)
        if isinstance(p, g.Arc):
            # Walk the centreline explicitly, including a full circle. The
            # inside radius of a silkscreen dot can be zero.
            start = math.atan2(p.y1 - p.cy, p.x1 - p.cx)
            end = math.atan2(p.y2 - p.cy, p.x2 - p.cx)
            sign = -1 if p.clockwise else 1
            span = ((end - start) * sign) % math.tau or math.tau
            radius = math.hypot(p.x1 - p.cx, p.y1 - p.cy)
            points = [(p.cx + radius * math.cos(a), p.cy + radius * math.sin(a))
                      for a in (start + sign * span * i / 1024 for i in range(1025))]
            return s.LineString(points).buffer(p.width / 2, quad_segs=32)
        outline = p.to_arc_poly()
        require(not any(outline.arc_centers), "Check curved region")
        return s.Polygon(outline.outline)

    openings = []
    parts = geometry["parts"]
    mounted = {ref: [] for ref, p in parts.items()
               if p["mount"] == "SMD" and p["layer"] == ("Top" if side == "F" else "Bottom")}
    leads = {ref: [] for ref, p in parts.items() if p["mount"] == "THT"}
    for item in mask.objects:
        require(item.polarity_dark, "Unsupported subtractive mask feature")
        openings.append(s.union_all([primitive(p) for p in item.to_primitives(MM)]))
        ref = item.attrs.get(".C", ("",))[0]
        if ref in mounted:
            mounted[ref].append(openings[-1])
        elif ref in leads:
            leads[ref].append(openings[-1])
    require(all(mounted.values()), "Missing SMD pads on placement side")
    require(all(leads.values()), "Missing through-hole component pads")
    by_ref = {r: s.union_all(v) for r, v in mounted.items()}
    stencil = Counter()
    for item in paste.objects if paste is not None else ():
        ref = item.attrs[".C"][0]
        aperture = s.union_all([primitive(p) for p in item.to_primitives(MM)])
        require(ref in by_ref and item.polarity_dark and aperture.area > 0
                and by_ref[ref].buffer(0.0005).covers(aperture), f"Check paste opening {side} {ref}")
        stencil[ref] += 1
    require(set(stencil) == set(mounted), f"Missing or extra paste on {side}")
    envelopes = {r: s.union_all([pad, s.box(*parts[r]["body"])]).envelope for r, pad in by_ref.items()}
    # Screen for wave access to the inserted leads. The bounding rectangle
    # includes both the SMT body and its pads. Check each through-hole land,
    # including on the back of the board. Wire ports are soldered separately.
    # https://jlcpcb.com/blog/mixed-technology-pcb-assembly-combining-smt-and-tht
    mixed = min(((round(box.distance(land), 5), r, ref)
                 for r, box in envelopes.items() for ref, pads in leads.items() for land in pads),
                default=None)
    if mixed:
        require(mixed[0] >= 2.5, f"Check through-hole solder access on {side}: {mixed}")
    bodies = []
    if side == "F":
        for ref in leads:
            body = parts[ref]["body"]
            radial = len(body) == 3
            solid = s.Point(*body[:2]) if radial else s.box(*body)
            for r in mounted:
                gap = s.box(*parts[r]["body"]).distance(solid) - (body[2] if radial else 0)
                bodies.append((round(gap, 5), r, ref))
        require(min(bodies)[0] >= 2.5, f"Check mixed assembly component bodies: {min(bodies)}")
    closest = None
    checked = 0
    for a, b in combinations(mounted, 2):
        distance = envelopes[a].distance(envelopes[b])
        minimum = spacing(parts[a]["package"], parts[b]["package"])
        checked += minimum is not None
        require(distance >= (minimum or 0.2) - 1e-6, f"Check SMD spacing {a} {b} {distance} mm")
        if closest is None or distance < closest[0]:
            closest = (round(distance, 5), a, b)
    tree = s.STRtree(openings)
    via_gap = min(s.Point(x, y).distance(openings[tree.nearest(s.Point(x, y))]) - diameter / 2
                  for x, y, diameter in geometry["vias"])
    # A project margin, also for tented vias. Do not rely on via filling.
    require(via_gap >= 0.35 - 1e-6, f"Via drill too close to mask opening on {side}")
    _, gaps = tree.query_nearest(openings, exclusive=True, return_distance=True)
    bridge = float(min(gaps))
    require(bridge >= 0.2 - 1e-6, f"Check 2 oz mask web {bridge} mm")
    # Keep straight strokes as centre lines and subtract half the aperture
    # width. This avoids polygon approximations at the nearest end of a line.
    ink, radii = [], []
    for item in silk.objects:
        if not item.polarity_dark:
            continue
        for p in item.to_primitives(MM):
            if isinstance(p, (g.Line, g.Arc)):
                require(p.width >= 0.15, f"Thin ink stroke {p.width} mm")
            if isinstance(p, g.Line):
                ink.append(s.LineString([(p.x1, p.y1), (p.x2, p.y2)]))
                radii.append(p.width / 2)
            else:
                ink.append(primitive(p))
                radii.append(0)
    pairs, distances = tree.query_nearest(ink, return_distance=True)
    gap = min(float(d) - radii[i] for d, i in zip(distances, pairs[0]))
    require(gap >= 0.15 - 1e-6, f"Legend too close to mask {gap} mm")
    return {"mask_web_mm": round(bridge, 5), "silk_to_mask_mm": round(gap, 5),
            "via_drill_to_mask_mm": round(via_gap, 5), "paste_windows": stencil.total(),
            "smd_to_tht_land_mm_refs": mixed, "smd_to_tht_body_mm_refs": min(bodies, default=None),
            "smd_min_mm_refs": closest, "smd_table_pairs": checked}


def pack(path, files, base):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(files):
            archive.write(file, file.relative_to(base))
    with zipfile.ZipFile(path) as archive:
        require(archive.testzip() is None and len(archive.namelist()) == len(files), f"Bad archive {path}")


def check_pin1(parts, side, flashes):
    """Compare the placement map against pin 1 in the actual X2 copper.

    A through-hole pin must appear on both faces. Keep duplicate contacts on
    the power relays distinct, even if they carry the same pin number.
    """
    expected = Counter((ref, x, y) for ref, p in parts.items()
                       if p["mount"] == "THT" or p["layer"] == side for x, y in p["pin1"])
    actual = Counter((ref, round(x, 6), round(y, 6)) for ref, number, x, y in flashes
                     if ref in parts and number == "1")
    require(actual == expected, f"{side} copper pin 1 mismatch: {expected - actual}, {actual - expected}")
    return actual.total()


def check_tvs_land_pattern(fp, copper, mask, paste):
    """PWR1 D1 in top-view coordinates. Vishay 98838 p.4 and our split stencil."""
    require(fp["package"] == "DO-218AC_XFD11K" and fp["layer"] == "Top" and fp["rotation"] == 180,
            "Recheck D1 land pattern after package or orientation change")
    x, y = fp["center"]

    def rect(dx, dy, w, h):
        return round(x + dx, 6), round(y + dy, 6), w, h

    lead = rect(-7.625, 0, 2.15, 2.60)
    tab = rect(1.70, 0, 9.80, 10.70)
    windows = [rect(dx, dy, 2.70, 2.95) for dx in (-1.50, 1.70, 4.90) for dy in (-3.5, 0, 3.5)]
    require(Counter(copper) == Counter([("1", "/PACK", *lead), ("2", "/GND", *tab)]),
            "D1 copper size, position or connection mismatch")
    require(Counter(mask) == Counter([lead, tab]), "D1 solder mask mismatch")
    require(Counter(paste) == Counter([lead, *windows]), "D1 lead or 3 x 3 tab stencil mismatch")


def check_shunt_land_pattern(fp, copper, mask, paste):
    """WSLP3921 4 mΩ in top-view coordinates, two separate high-current pads."""
    require(fp["package"] == "WSLP3921" and fp["layer"] == "Bottom" and fp["rotation"] == 0,
            "Recheck RS2 land pattern after package or orientation change")
    x, y = fp["center"]
    pads = [(round(x + dx, 6), round(y, 6), 5.6, 6.2) for dx in (-4.15, 4.15)]
    require(Counter(copper) == Counter([("1", "/LINK2", *pads[0]), ("2", "/LINK2B", *pads[1])]),
            "RS2 copper size, position or connection mismatch")
    require(Counter(mask) == Counter(pads), "RS2 solder mask mismatch")
    require(Counter(paste) == Counter(pads), "RS2 stencil mismatch")


def rect_flashes(layer, ref, copper=False):
    from gerbonara.apertures import RectangleAperture
    from gerbonara.graphic_objects import Flash
    from gerbonara.utils import MM

    for item in layer.objects:
        # Copper pours can be regions without aperture attributes.
        if not isinstance(item, Flash):
            continue
        attr = item.attrs.get(".P" if copper else ".C")
        if not attr or attr[0] != ref:
            continue
        require(item.polarity_dark and item.unit == MM
                and isinstance(item.aperture, RectangleAperture) and not item.aperture.hole_dia,
                f"Unexpected {ref} aperture")
        pin = (attr[1], item.attrs[".N"][0]) if copper else ()
        yield (*pin, round(item.x, 6), round(item.y, 6), item.aperture.w, item.aperture.h)


def check_upload(folder, name, geometry, bom_rows, cpl_rows):
    import gerbonara as ger
    from gerbonara.graphic_objects import Flash
    from gerbonara.utils import MM

    prefix = f"{name}-{BOARD_REV[name]}"
    bom_path, cpl_path = (folder / f"{prefix}-{kind}.csv" for kind in ("BOM", "CPL"))
    require(rows(bom_path) == [dict(zip(BOM_HEADER, v, strict=True)) for v in bom_rows], "BOM encoding")
    require(rows(cpl_path) == [dict(zip(CPL_HEADER, v, strict=True)) for v in cpl_rows], "CPL encoding")
    listed = [r for part in rows(bom_path) for r in part["Designator"].split(",")]
    require(Counter(listed) == Counter(item["Designator"] for item in rows(cpl_path))
            == Counter(geometry["parts"].keys()), "BOM and CPL do not cover the same placements")
    with zipfile.ZipFile(folder / f"{prefix}-Gerber.zip") as archive:
        def layer(suffix):
            return ger.GerberFile.from_string(archive.read(f"{name}-{suffix}.gbr").decode())
        shape = check_edges(name, geometry, layer("Edge_Cuts"))
        checks = {}
        for side, face in (("F", "Top"), ("B", "Bottom")):
            mask = layer(side + "_Mask")
            paste = layer(side + "_Paste") if side == "F" or name == "PWR1" else None
            copper = layer(side + "_Cu")
            checks[side] = check_print(mask, layer(side + "_Silkscreen"), paste, geometry, side)
            if name == "PWR1":
                ref, check = ("D1", check_tvs_land_pattern) if side == "F" else ("RS2", check_shunt_land_pattern)
                check(geometry["parts"][ref], rect_flashes(copper, ref, copper=True),
                      rect_flashes(mask, ref), rect_flashes(paste, ref))
            pads = []
            j2 = []
            for item in copper.objects:
                if isinstance(item, Flash) and ".P" in item.attrs:
                    require(item.unit == MM and item.polarity_dark, "Check copper flash units and polarity")
                    pads.append((*item.attrs[".P"][:2], item.x, item.y))
                    if name == "PDB1" and item.attrs[".P"][0] == "J2":
                        j2.append((item.attrs[".P"][1], item.attrs[".N"][0], item.x, item.y))
            if name == "PDB1":
                pdb1_order.check_j2_copper(j2, side)
                if side == "F":
                    pdb1_order.check_lands(rect_flashes(copper, "J2", True), rect_flashes(mask, "J2"),
                                           rect_flashes(paste, "J2"))
            checks[side]["pin1_flashes"] = check_pin1(geometry["parts"], face, pads)
    return shape, checks


def check_stencil_copy(reviewed, packaged):
    """Verify that the two PDB1 builds differ only in plot timestamps."""
    def contents(data):
        return [line for line in data.splitlines()
                if not line.startswith(("%TF.CreationDate,", "G04 Created by KiCad "))]

    require(contents(reviewed) == contents(packaged), "PDB1 paste differs from reviewed stencil")


def export(name, reviews, target, version, interpreter):
    source = ROOT / "electronics" / name
    folder = reviews / name
    inputs = review(name, source, folder, version)
    bom = load_bom(name, rows(source / "bom.csv"))
    upload = target / name
    upload.mkdir()
    prefix = f"{name}-{BOARD_REV[name]}"
    with tempfile.TemporaryDirectory() as root:
        base = Path(root)
        master, routed = base / "master", base / "route"
        for copy in (master, routed):
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns(
                ".history", "*-backups", "*.kicad_prl", "*.kicad_*-bak", "~*", "firmware"))
        pcb = master / f"{name}.kicad_pcb"
        subprocess.run([interpreter, Path(__file__).with_name("jlcpcb_board.py"), pcb, routed], check=True)
        geometry = json.loads((routed / "geometry.json").read_text())
        parts = geometry["parts"]
        cli("pcb", "export", "pos", "--units", "mm", "--format", "csv", "--side", "both",
            "-o", master / "full.csv", pcb)
        checked = rows(folder / ("positions.csv" if name == "PWR1" else "PDB1-smd-origins.csv"))
        check_positions(name, bom, parts, rows(master / "full.csv"), checked)
        bom_rows, cpl_rows = upload_rows(bom, parts)
        write_csv(upload / f"{prefix}-BOM.csv", BOM_HEADER, bom_rows)
        write_csv(upload / f"{prefix}-CPL.csv", CPL_HEADER, cpl_rows)
        gerbers = fabrication(name, pcb, base / "plots", routed)
        pack(upload / f"{prefix}-Gerber.zip", gerbers, base / "plots")
        if name == "PDB1":
            plot_name = "PDB1-F_Paste.gbr"
            with zipfile.ZipFile(upload / f"{prefix}-Gerber.zip") as archive:
                check_stencil_copy((folder / plot_name).read_text(), archive.read(plot_name).decode())
            subset = pdb1_order.first_stage(bom, parts)
            first = target / "PDB1-105"
            first.mkdir()
            stem = first / f"{prefix}-105"
            first_bom, first_cpl = upload_rows(bom, subset)
            write_csv(stem.with_name(stem.name + "-BOM.csv"), BOM_HEADER, first_bom)
            write_csv(stem.with_name(stem.name + "-CPL.csv"), CPL_HEADER, first_cpl)
            # All five omitted placements are THT, so the reviewed plots are identical.
            shutil.copyfile(upload / f"{prefix}-Gerber.zip", first / f"{prefix}-105-Gerber.zip")
            pdb1_order.check_csv(first, prefix, bom_rows, cpl_rows, subset)
    shape, clearances = check_upload(upload, name, geometry, bom_rows, cpl_rows)
    for ref, fp in parts.items():
        fp.update({k: bom[ref][k] for k in ("manufacturer", "mpn", "jlcpcb", "jlc_class")})
    for file in (name + ".pdf", name + "-assembly.html"):
        require(file in json.loads((folder / "review.json").read_text())["outputs"], f"Missing {file}")
        shutil.copyfile(folder / file, target / file)
    return dict(revision=BOARD_REV[name], spec=SPECS[name], outline=shape, parts=parts,
                passages=PASSAGES if name == "PDB1" else (), print_mm=clearances, sources=inputs,
                files={p.name: digest(p) for p in sorted(upload.iterdir())})


def pending_table(inventory):
    """Keep unmatched MPNs visible even in a script-free preview."""
    result = []
    pending = [row[5] for row in inventory if row[6] == "Check"]
    require(Counter(pending) == Counter(ASSEMBLY_NOTES.keys()), "Review the unresolved MPNs")
    for name, refs, qty, _, maker, mpn, category, *_ in inventory:
        if category == "Check":
            data = (name, refs, f"{maker} {mpn}", str(qty), str(2 * qty), str(5 * qty), ASSEMBLY_NOTES[mpn])
            result.append("<tr>" + "".join(f"<td>{html.escape(v)}</td>" for v in data) + "</tr>")
    return "\n".join(result)


def order_guide(kit, inventory):
    """Print the same placement counts as sourcing.csv, including unnumbered parts."""
    page = Path(__file__).with_name("jlcpcb_guide.html").read_text()
    total = sum(row[2] for row in inventory)
    pending = [row for row in inventory if not row[7]]
    missing = sum(row[2] for row in pending)
    fields = {
        "POPULATION": (f"全{total}点のうち{total - missing}点に部品番号を指定しました。"
                       f"残る{len(pending)}品種{missing}点も実装対象です。"),
        "PENDING": pending_table(inventory),
    }
    for name, spec in SPECS.items():
        counts = Counter()
        for board, _, qty, _, _, _, category, code, *_ in inventory:
            if name == board:
                require(bool(code) == (category != "Check"), f"{name}: inconsistent part number")
                counts[category] += qty
        require(counts == POPULATION[name], f"{name}: guide quantities differ from reviewed BOM")
        side = f"表{spec['top']}"
        if spec["bottom"]:
            side += f"＋裏{spec['bottom']}"
        fields[name + "_SIDE"] = f"{side}＋挿入{spec['tht']}点"
        fields[name + "_CLASS"] = (f"Basic {counts['Basic']}点・Extended {counts['Extended']}点・"
                                    f"調達確認 {counts['Check']}点")
        fields[name + "_TOTAL"] = str(sum(counts.values()))
        fields[name + "_THT"] = str(spec["tht"])
    require(page.count("{{KIT}}") == 1, "Check JLCPCB guide data")
    for key, value in fields.items():
        token = "{{" + key + "}}"
        require(page.count(token) == (2 if key.endswith("_TOTAL") else 1), f"Check guide field {key}")
        page = page.replace(token, value)
    return page.replace("{{KIT}}", json.dumps(kit).replace("<", "\\u003c"))


def compile_kit(reviews, target, interpreter):
    version = subprocess.check_output(["kicad-cli", "version"], text=True).strip()
    require(version.startswith("9.0."), "Use KiCad 9.0.x")
    kit = {"revision": REV, "hardware": "UNTESTED", "release": False, "kicad": version, "boards": {}}
    numbers, inventory = {}, []
    for name in SPECS:
        board = export(name, reviews, target, version, interpreter)
        kit["boards"][name] = board
        group = {}
        for ref in sorted(board["parts"], key=order):
            item = board["parts"][ref]
            code = item["jlcpcb"]
            product = (item["manufacturer"], item["mpn"], item["jlc_class"])
            if code:
                require(numbers.setdefault(code, product) == product, f"Conflicting product for {code}")
            group.setdefault((*product, code, item["mount"]), []).append(ref)
        for (maker, mpn, category, code, mount), refs in group.items():
            sides = Counter(board["parts"][ref]["layer"] for ref in refs)
            inventory.append([name, " ".join(refs), len(refs), mount, maker, mpn, category, code,
                              sides["Top"], sides["Bottom"]])
        print(name, len(group), "MPNs", len(board["parts"]), "placements", len(UNMATCHED[name]), "to source")
    write_csv(target / "sourcing.csv",
              ["Board", "Designators", "Qty per board", "Mount", "Manufacturer", "MPN", "Class", "JLCPCB Part #",
               "Top per board", "Bottom per board"],
              sorted(inventory, key=lambda row: row[6] != "Check"))
    kit["pdb1_order"] = pdb1_order.write(target, kit["boards"]["PDB1"], inventory)
    (target / "review.json").write_text(json.dumps(kit, indent=2, sort_keys=True) + "\n")
    (target / "index.html").write_text(order_guide(kit, inventory))
    shutil.copyfile(ROOT / "LICENSE", target / "LICENSE")
    (target / "LICENSES").mkdir()
    for license_name in ("CERN-OHL-P-2.0.txt", "MIT.txt", "CC-BY-4.0.txt"):
        shutil.copyfile(ROOT / "LICENSES" / license_name, target / "LICENSES" / license_name)
    files = [p for p in target.rglob("*") if p.is_file()]
    (target / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p.relative_to(target)}\n" for p in sorted(files)))
    pack(target / f"Tokoguma-{REV}-JLCPCB.zip", files + [target / "SHA256SUMS"], target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviews", type=Path, default=ROOT / "out/main")
    parser.add_argument("--out", type=Path, default=ROOT / "out/JLCPCB" / REV)
    parser.add_argument("--kicad-python", default="/usr/bin/python3", help="Python with KiCad 9 pcbnew")
    args = parser.parse_args()
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as work:
        stage = Path(work)
        compile_kit(args.reviews, stage, args.kicad_python)
        if out.exists():
            # Update only generated paths. Never delete or mix in user files.
            extra = {p.relative_to(out) for p in out.rglob("*") if p.is_file() and not (stage / p.relative_to(out)).is_file()}
            require(not extra, f"Use a clean output directory. Unexpected files: {extra}")
        shutil.copytree(stage, out, dirs_exist_ok=True)
    print(out / "index.html")
    print("UNTESTED. Verify the unresolved MPNs and all final assembly placements before payment.")


if __name__ == "__main__":
    main()

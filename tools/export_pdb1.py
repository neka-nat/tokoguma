"""Check and export the PDB1 KiCad 9 engineering sample locally.

Cross-check the schematic, X2 Gerbers, drills and placement file separately.
No fab upload, power-on approval or automated substitution.
"""

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from tokoguma.onboard import boards, pdb1, shunt
from tools import pdb1_assembly

SOURCE = ROOT / "electronics/PDB1"
J2_FOOTPRINT = "Tokoguma:WAGO_2060-452_998-404"
GERBERS = ("F_Cu", "B_Cu", "F_Mask", "B_Mask", "F_Silkscreen", "B_Silkscreen", "Edge_Cuts")
BARE = {f"PDB1-{layer}.gbr" for layer in GERBERS} | {"PDB1-PTH.drl", "PDB1-NPTH.drl"}
# Schematic value and orderable part are two separate fields. Check both
# against the revision under review, including the cable-side contacts.
CONTROL_PARTS = {
    "J1": ("B2P-VH-FB-B", "JST", "B2P-VH-FB-B(LF)(SN)"),
    "U1": ("RP50-4812SAW_P", "RECOM Power", "RP50-4812SAW/P"),
    "U2": ("TPS25944L", "Texas Instruments", "TPS25944LRVCR"),
    "J2": ("2060-452/998-404", "WAGO", "2060-452/998-404"),
    "C1": ("22u 25V", "Murata", "GRM32ER71E226KE15L"),
    "C2": ("33u 35V", "Würth Elektronik", "875115655013"),
    "C3": ("33n C0G", "TDK", "C2012C0G1H333JT000N"),
    "C4": ("1u 100V", "Samsung Electro-Mechanics", "CL32B105KCJNNNE"),
    "D1": ("PMEG4050EP", "Nexperia", "PMEG4050EP,115"),
    "R1": ("150k", "YAGEO", "RT0805BRD07150KL"),
    "R2": ("5k62", "YAGEO", "RT0805BRD075K62L"),
    "R3": ("12k", "YAGEO", "RT0805BRD0712KL"),
    "R5": ("10.5k", "YAGEO", "RT0805BRD0710K5L"),
    "R4": ("24k9", "UNI-ROYAL", "0805W8D2492T5E"),
}
CONTROL_NETS = {
    "/BAT_F": {"J1.1", "U1.1", "TP1.1"},
    "/BAT_RTN": {"J1.2", "U1.2", "TP2.1"},
    "/ISO_12V": {"U1.4", "C1.1", "C2.1", "R1.1", "U2.9", "U2.10", "U2.11", "U2.12", "U2.13", "TP6.1"},
    "/PD_12V": {"U2.4", "U2.5", "U2.6", "U2.7", "U2.8", "C4.1", "D1.1", "J2.1", "TP3.1"},
    "/PD_RTN": {
        "U1.6", "C1.2", "C2.2", "C3.2", "C4.2", "U2.1", "U2.3", "U2.16", "U2.21",
        "R3.2", "R4.2", "R5.2", "D1.2", "J2.2", "TP4.1",
    },
    "/PD_EN": {"R1.2", "R2.1", "U2.14"},
    "/PD_OV": {"R2.2", "R3.1", "U2.15"},
    "/ILIM": {"U2.17", "R4.1"},
    "/SLEW": {"U2.18", "C3.1"},
    "unconnected-(U1-Trim-Pad5)": {"U1.5"},
    "unconnected-(U1-RC-Pad3)": {"U1.3"},
    "unconnected-(U2-PGOOD-Pad2)": {"U2.2"},
    "/IMON": {"U2.19", "R5.1", "TP5.1"},
    "unconnected-(U2-FLT-Pad20)": {"U2.20"},
}


TI, ST, Y = "Texas Instruments", "STMicroelectronics", "YAGEO"
# Manufacturing check independent of PCB and symbol pin numbering.
# Local key -> schematic text, maker, orderable part, local net of pins 1..N.
CHANNEL = {
    "Q01": ("STB100N10F7", ST, "STB100N10F7", "G SW RTN"),
    "D01": ("STPS41H100CG", ST, "STPS41H100CG-TR", "SW BUS SW"),
    "D02": ("BZT52H-B12", "Nexperia", "BZT52H-B12,115", "BIAS RTN"),
    "U01": ("TLV1805DBVR", TI, "TLV1805DBVR", "OUT RTN REF VS SD BIAS"),
    "U02": ("LM4040A25", TI, "LM4040A25IDBZR", "REF RTN RTN"),
    "U03": ("TPS3700DDCR", TI, "TPS3700DDCR", "NC RTN RTN UV BIAS SD"),
    "R01": ("1k5", "TE Connectivity", "35221K5FT", "BUS B_MID"),
    "R02": ("1k5", "TE Connectivity", "35221K5FT", "B_MID BIAS"),
    "R03": ("68k", Y, "RC1206FR-0768KL", "BUS REF"),
    "R04": ("180k", Y, "RT0805BRD07180KL", "BUS VS"),
    "R05": ("10.5k", Y, "RT0805BRD0710K5L", "VS RTN"),
    "R06": ("1.5M", Y, "RT0805BRD071M5L", "VS OUT"),
    "R07": ("47R", "UNI-ROYAL", "0805W8F470JT5E", "OUT G"),
    "R08": ("22k", "UNI-ROYAL", "0805W8F2202T5E", "G RTN"),
    "R09": ("261k", Y, "RT0805BRD07261KL", "BIAS UV"),
    "R10": ("10k", Y, "RT0805BRD0710KL", "UV RTN"),
    "R11": ("22k", "UNI-ROYAL", "0805W8F2202T5E", "REF SD"),
    "R12": ("10k", Y, "RC2512FK-0710KL", "BUS RTN"),
    "C06": ("1200u 80V", "Nippon Chemi-Con", "EKYC800ELL122MM25S", "BUS RTN"),
    "C01": ("470n 100V", Y, "CC1210KKX7R0BB474", "BIAS RTN"),
    "C02": ("100n 50V", Y, "CC0805KRX7R9BB104", "BIAS RTN"),
    "C03": ("2.2n C0G", "Samsung Electro-Mechanics", "CL21C222JBFNNNE", "VS RTN"),
    "C04": ("1u 100V", "Samsung Electro-Mechanics", "CL32B105KCJNNNE", "BUS RTN"),
    "C05": ("100n 50V", Y, "CC0805KRX7R9BB104", "BIAS RTN"),
}


def ref(n, key):
    return f"{key[:-2]}{n}{key[-2:]}"


def expected():
    values = dict(CONTROL_PARTS)
    nets = {name: set(pins) for name, pins in CONTROL_NETS.items()}
    for n in range(1, 5):
        for key, (val, maker, mpn, _) in CHANNEL.items():
            values[ref(n, key)] = val, maker, mpn
        pins = {key: d[-1] for key, d in CHANNEL.items()}
        pins.update(J01="BUS RTN", J02="BUS RTN", J03="BUS SW", TP01="BIAS", TP02="RTN", TP03="G", TP04="REF")
        for key, connections in pins.items():
            part = ref(n, key)
            for j, net in enumerate(connections.split(), 1):
                name = f"/M{n}_{net}" if net != "NC" else f"unconnected-({part}-OUTA-Pad1)"
                nets.setdefault(name, set()).add(f"{part}.{j}")
    return values, nets


FITTED, NETS = expected()
PIN_NET = {pin: name for name, pins in NETS.items() for pin in pins}


def check_bom(path):
    pending = {k: ("fit", 1, maker, mpn) for k, (_, maker, mpn) in FITTED.items()}
    pending.update(
        {
            "PCB": ("board", 1, "custom", "PDB1-r06"),
            "W12": ("harness", 1, "JST", "VHR-2N"),
            "W12_contacts": ("harness", 2, "JST", "SVH-21T-P1.1"),
            "W13": ("harness", 2, "UL1007", "AWG20"),
            "TP": ("copper", 0, "PCB", "test pads"),
            "H": ("copper", 0, "PCB", "NPTH"),
            "Jx01-03": ("copper", 0, "PCB", "PTH"),
        }
    )
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, strict=True):
            refs = row["ref"].split()
            count = int(row["qty"])
            if not refs or (len(refs) > 1 and (count != len(refs) or row["scope"] != "fit")):
                raise ValueError(f"Invalid BOM quantity {refs}")
            for key in refs:
                actual = (row["scope"], 1 if len(refs) > 1 else count, row["manufacturer"], row["mpn"])
                if pending.pop(key, None) != actual:
                    raise ValueError(f"Unapproved BOM entry {key}")
                code = {"J2": "C2765055", "U2": "C2653826", "R4": "C422846", "R5": "C865136", "C1": "C21397", "C3": "C76628", "U1": ""}.get(key)
                if key in {f"R{n}12" for n in range(1, 5)}:
                    code = "C309604"
                if code is not None and row["jlcpcb"] != code:
                    raise ValueError(f"Unexpected assembly part for {key}")
    if pending:
        raise ValueError(f"Incomplete BOM {sorted(pending)}")


def part_numbers(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {ref: row["jlcpcb"] for row in csv.DictReader(f, strict=True)
                if row["scope"] == "fit" for ref in row["ref"].split()}


def check_nets(path):
    tree = ET.parse(path)
    numbers = part_numbers(SOURCE / "bom.csv")
    conns = tree.findall(".//nets/net")
    nets = {n.get("name"): {f"{p.get('ref')}.{p.get('pin')}" for p in n.findall("node")} for n in conns}
    if nets != NETS or len(conns) != len(NETS) or sum(len(n.findall("node")) for n in conns) != len(PIN_NET):
        raise ValueError("PDB1 connections changed, including separate returns and switched outputs")
    if tree.findtext(".//comp[@ref='J2']/footprint") != J2_FOOTPRINT:
        raise ValueError("Unexpected PDB1 J2 footprint")
    for key, (value, maker, mpn) in FITTED.items():
        part = tree.find(f".//comp[@ref='{key}']")
        if part is None or any(part.findtext(k, "") != v for k, v in (
            ("value", value), ("fields/field[@name='Manufacturer']", maker), ("fields/field[@name='MPN']", mpn),
            ("fields/field[@name='LCSC Part #']", numbers[key]),
        )):
            raise ValueError(f"Wrong component {key}")
    for n, leg in enumerate(pdb1.LEGS, 1):
        for j, value in enumerate((f"PB M{n}", f"W1P {leg}", f"RD{n} 2R0 EXT"), 1):
            if tree.findtext(f".//comp[@ref='J{n}0{j}']/value") != value:
                raise ValueError(f"Channel {n} is not {leg}")


def check_rules(project):
    rules = project["board"]["design_settings"]
    limits = {
        "min_clearance": 0.25,
        "min_track_width": 0.25,
        "min_copper_edge_clearance": 0.6,
        "min_hole_clearance": 0.35,
        "min_hole_to_hole": 0.5,
        "min_silk_clearance": 0.17,
        "min_text_height": 1.0,
        "min_text_thickness": 0.15,
    }
    settings = project["net_settings"]
    classes = {x["name"]: x["clearance"] for x in settings["classes"]}
    patterns = {x["pattern"] for x in settings["netclass_patterns"] if x["netclass"] == "Bus"}
    if (
        rules["drc_exclusions"]
        or any(rules["rules"][k] < v for k, v in limits.items())
        or classes.get("Bus", 0) < 0.55
        or classes.get("Default", 0) < 0.25
        or not {"/M*_BUS", "/M*_SW", "/M*_B_MID", "/BAT_F", "/BAT_RTN"} <= patterns
    ):
        raise ValueError("PDB1 layout rules missing or relaxed")
    if shunt.LOCAL_MF != 1.2:
        raise ValueError("PDB1 capacitance no longer agrees with the analysis")
    if (shunt.RH, shunt.RL, shunt.RF, shunt.UV_R, shunt.UV_LOW_R, shunt.BIAS_R, shunt.REF_R, shunt.SHDN_R, shunt.PULL_R) != (
        180000,
        10500,
        1500000,
        261000,
        10000,
        3000,
        68000,
        22000,
        22000,
    ):
        raise ValueError("PDB1 values no longer agree with the analysis")


def point(x, y):
    """Absolute, 4.6 metric Gerber coordinates to robot frame."""
    ox, oy = pdb1.ORIGIN
    return round(int(x) * 1e-6 - ox, 5), round(int(y) * 1e-6 + oy, 5)


def rotated(x, y, angle):
    return ((x, y), (y, -x), (-x, -y), (-y, x))[(angle // 90) % 4]


def offsets(key, kind):
    if kind == "WQFN20":
        # TI RVC0020A, top view starting at DMODE. Pin 21 is the thermal pad.
        return (
            *((-1.4, -1.25 + .5*i) for i in range(6)),
            *((-.75 + .5*i, 1.9) for i in range(4)),
            *((1.4, 1.25 - .5*i) for i in range(6)),
            *((.75 - .5*i, -1.9) for i in range(4)),
            (0, 0),
        )
    if kind == "D2PAK":
        return ((-10.275, -2.54), (0, 0), (-10.275, 2.54))
    if key == "U02":
        return ((-0.9375, -0.95), (-0.9375, 0.95), (0.9375, 0))
    if kind == "SOT23":
        return tuple([(-1.1375, y) for y in (-0.95, 0, 0.95)] + [(1.1375, y) for y in (0.95, 0, -0.95)])
    half = {
        "WCAP": 3.5,
        "SOD128": 2.2,
        "2512": 2.9625,
        "1206": 1.4625,
        "0805": 0.95 if key.startswith("C") else 0.9125,
        "1210": 1.475,
        "SOD123F": 1.4,
    }[kind]
    return ((-half, 0), (half, 0))


def positions():
    """Package origin and angle, not pick coordinates. D2PAK origin is the tab."""
    result = {k: (round(x, 5), round(y, 5), a % 360) for k, (x, y), a, _ in pdb1.control_smd()}
    for n in range(1, 5):
        result[ref(n, "R12")] = (*pdb1.reservoir(n)[2], 180 if n < 3 else 0)
        for key, (x, y, a, _) in pdb1.LANDS.items():
            result[ref(n, key)] = (*pdb1.channel(n, x, y), (a + (180 if n > 2 else 0)) % 360)
    return result


def check_pos(path):
    wanted = positions()
    ox, oy = pdb1.ORIGIN
    with path.open(newline="") as f:
        for row in csv.DictReader(f, strict=True):
            part = row["Ref"]
            pos = (
                round(float(row["PosX"]) - ox, 5),
                round(float(row["PosY"]) + oy, 5),
                float(row["Rot"]) % 360,
            )
            if wanted.pop(part, None) != pos or row["Val"] != FITTED[part][0] or row["Side"] != "top":
                raise ValueError(f"Wrong SMD value, position or orientation {part}")
    if wanted:
        raise ValueError(f"Missing SMD positions {sorted(wanted)}")


def pad_centres(top):
    result = {}

    def put(key, i, xy):
        result[f"{key}.{i}"] = tuple(round(v, 5) for v in xy)

    for key, points in pdb1.CTRL_THT.items():
        for i, xy in enumerate(points, 1):
            put(key, i, pdb1.control(*xy))
    for i, xy in enumerate(pdb1.CTRL_TESTS, 1):
        put(f"TP{i}", 1, pdb1.control(*xy))
    if top:
        for key, (x, y, a, kind) in pdb1.CTRL_SMD.items():
            if key == "J2":
                # WAGO. Both lands of one pole carry the same electrical pin number.
                for i, dx in enumerate((-2, 2), 1):
                    put(key, i, pdb1.control(x + dx, y - 5.25))
                    put(key, f"{i}b", pdb1.control(x + dx, y + 4))
                continue
            for i, (dx, dy) in enumerate(offsets(key, kind), 1):
                u, v = rotated(dx, dy, a)
                put(key, i, pdb1.control(x + u, y + v))
    for n in range(1, 5):
        plus, minus, bleed = pdb1.reservoir(n)
        put(ref(n, "C06"), 1, plus)
        put(ref(n, "C06"), 2, minus)
        if top:
            for i, (dx, _) in enumerate(offsets("R12", "2512"), 1):
                put(ref(n, "R12"), i, (bleed[0] + (-dx if n < 3 else dx), bleed[1]))
        for j, pair in enumerate(pdb1.terminals(n), 1):
            for i, xy in enumerate(pair, 1):
                put(f"J{n}0{j}", i, pdb1.channel(n, *xy))
        if top:
            for j, xy in enumerate(pdb1.TESTS, 1):
                put(f"TP{n}0{j}", 1, pdb1.channel(n, *xy))
            for key, (x, y, a, kind) in pdb1.LANDS.items():
                for i, (dx, dy) in enumerate(offsets(key, kind), 1):
                    u, v = rotated(dx, dy, a)
                    put(ref(n, key), i, pdb1.channel(n, x + u, y + v))
    return result


def apertures(data):
    return {
        n: (kind, *map(float, sizes.split("X")))
        for n, kind, sizes in re.findall(r"%ADD(\d+)(C|R|RoundRect),([^*]+)\*%", data)
    }


def check_u2(pin, shape, paste=False):
    """RVC0020A. Copper widened to 250 µm, TI paste kept at 200 µm."""
    num = int(pin.split(".")[1])
    if num == 21 and not paste:
        if shape != ("R", 1.6, 2.6):
            raise ValueError("Incorrect U2 thermal pad")
        return
    short = 0.05 if paste else 0.075
    expected = (0.25, short, 0.05) if 1 <= num <= 6 or 11 <= num <= 16 else (short, 0.25, 0.05)
    if not 1 <= num <= 20 or not shape or mask_core(shape) != expected:
        raise ValueError(f"Incorrect {pin} {'paste' if paste else 'land'} aperture")


def check_land(pin, shape, hole):
    # JLCPCB 2 oz finished copper. PTH lands are distinct from tented vias.
    if not shape:
        raise ValueError(f"Unknown aperture for {pin}")
    x, y, r = mask_core(shape)
    width = 2 * (min(x, y) + r)
    if hole is None:
        if width < 0.25 - 1e-6:
            raise ValueError(f"Narrow SMD land {pin}")
    elif (width - hole) / 2 < 0.254 - 1e-6:
        raise ValueError(f"Insufficient PTH annular ring {pin}")
    if pin.startswith("U2."):
        check_u2(pin, shape)


def gerber(data):
    """Read KiCad X2 pad flashes and straight segments, ignoring filled polygons."""
    if "%MOMM*%" not in data or "%FSLAX46Y46*%" not in data or "M02*" not in data:
        raise ValueError("PDB1 requires metric X2, six decimal places")
    key = net = start = aperture = diameter = None
    region = False
    sizes = apertures(data)
    for line in data.splitlines():
        if line == "%TD*%":
            key = net = None
        elif line in ("G36*", "G37*"):
            region = line == "G36*"
        elif line in ("G02*", "G03*"):
            raise ValueError("Unexpected curved PDB1 segment")
        elif match := re.fullmatch(r"%TO\.P,(\w+),(\d+)(?:,.*)?\*%", line):
            key = f"{match[1]}.{match[2]}"
        elif match := re.fullmatch(r"%TO\.N,(.+)\*%", line):
            net = match[1]
        elif match := re.fullmatch(r"D(\d+)\*", line):
            aperture = sizes.get(match[1])
            diameter = aperture[1] if aperture and aperture[0] == "C" else None
        elif not region and (match := re.fullmatch(r"X(-?\d+)Y(-?\d+)D0([123])\*", line)):
            here = point(match[1], match[2])
            if match[3] == "3":
                yield key, net, here, None, aperture if key else diameter
            elif match[3] == "1":
                if start is None:
                    raise ValueError("No start to Gerber stroke")
                yield key, net, here, start, diameter
            start = here


def check_copper(data, top):
    pads = pad_centres(top)
    pth = {(round(x, 5), round(y, 5)): d for x, y, d, plated in pdb1.bores() if plated}
    # Demand the drawn high-current spines on the right layers. A narrow
    # connection with a valid netlist must not pass this test.
    spines = set()
    # Include both J2 lands, U1 to U2 and the main return on the lower plane.
    paths = {
        ("/ISO_12V", 2.6, (1.475, -8.845), (7.16, -3.16)),
        ("/PD_12V", 1.6, (11.55, -18.25), (16, -18.25)),
        ("/PD_12V", 2, (18, -11), (18, -1.75)),
        ("/PD_RTN", 2, (22, -11), (22, -1.75)),
    } if top else {("/PD_RTN", 3, (22, -8.5), (22, 11.16))}
    for n in range(1, 5):
        for a, b in [(7, 26), (26, 45)] if top else [(7, 45)]:
            p, q = (pdb1.channel(n, 42 if top else 50, y) for y in (a, b))
            spines.add((f"/M{n}_" + ("BUS" if top else "RTN"), *sorted((p, q))))
    vias = {}
    for pin, net, here, start, aperture in gerber(data):
        if start is not None:
            width = aperture
            if width == 7:
                spines.discard((net, *sorted((start, here))))
            paths.discard((net, width, *sorted((start, here))))
        elif pin:
            check_land(pin, aperture, pth.get(here))
            land = pin + "b" if pin.startswith("J2.") and here == pads.get(pin + "b") else pin
            if pads.pop(land, None) != here or PIN_NET[pin] != net:
                raise ValueError(f"Pad, pinout or net mismatch {pin} {net} at {here}")
        else:
            width = aperture
            if here in vias or width not in (0.8, 0.9, 1.0):
                raise ValueError(f"Unexpected flash or via {here}")
            vias[here] = (net, width)
    if paths:
        raise ValueError(f"Missing control power traces {paths}")
    if pads or spines:
        raise ValueError(f"Missing pads or bus segments {sorted(pads)} {spines}")
    return vias


def read_drill(data, origin):
    if "METRIC" not in data or "G90" not in data or "M30" not in data:
        raise ValueError("Absolute metric Excellon expected")
    tools = {n: float(d) for n, d in re.findall(r"^T(\d+)C([\d.]+)$", data, re.MULTILINE)}
    holes = Counter()
    ox, oy = origin
    drill = None
    for line in data.splitlines():
        if m := re.fullmatch(r"T(\d+)", line):
            drill = tools.get(m[1])
        elif m := re.fullmatch(r"X([-\d.]+)Y([-\d.]+)", line):
            if drill is None:
                raise ValueError("hole with unknown tool")
            holes[round(float(m[1]) - ox, 5), round(-float(m[2]) - oy, 5), drill] += 1
        elif not line.startswith(";") and re.search(r"[XY]|G85|G91", line):
            raise ValueError(f"unexpected hole {line}")
    return holes


def check_stack(job):
    specs = job["GeneralSpecs"]
    layers = job["MaterialStackup"]
    copper = [(r["Name"], r["Thickness"]) for r in layers if r["Type"] == "Copper"]
    core = [(r["Material"], r["Thickness"]) for r in layers if r["Type"] == "Dielectric"]
    if (
        specs["LayerNumber"] != 2
        or specs["BoardThickness"] != 1.6
        or copper != [("F.Cu", 0.07), ("B.Cu", 0.07)]
        or core != [("FR4", 1.44)]
    ):
        raise ValueError("Unexpected layer stack")


def check_fab(files):
    if set(files) != BARE:
        raise ValueError("Bare board requires seven Gerbers and two drills")
    edges = pdb1.OUTLINE
    outline = Counter(tuple(sorted(pair)) for pair in zip(edges, edges[1:] + edges[:1]))
    for _, _, here, start, _ in gerber(files["PDB1-Edge_Cuts.gbr"]):
        if not start:
            raise ValueError("Extra outline flash")
        outline[tuple(sorted((here, start)))] -= 1
    if any(outline.values()):
        raise ValueError("PDB1 outline does not agree with installed CAD")
    vias = check_copper(files["PDB1-F_Cu.gbr"], True)
    if check_copper(files["PDB1-B_Cu.gbr"], False) != vias:
        raise ValueError("Inconsistent vias")
    # This board uses drills half the via diameter. The PTH check below
    # independently verifies the sizes and positions against Excellon.
    drills = {xy: width / 2 for xy, (_, width) in vias.items()}
    check_mask(files["PDB1-F_Mask.gbr"], True, drills)
    check_mask(files["PDB1-B_Mask.gbr"], False, drills)
    for x in (2.45, 3.4, 6.6, 7.55):
        if vias.get((x, -16.4)) != ("/PD_RTN", .8):
            raise ValueError("U2 thermal return via bank changed")
    counts = Counter(vias.values())
    if counts != Counter(
        {
            (f"/M{n}_{name}", dia): qty
            for n in range(1, 5)
            for name, dia, qty in (("RTN", 1.0, 21), ("RTN", 0.8, 1), ("SD", 0.9, 3), ("OUT", 1.0, 2))
        }
    ) + Counter({("/PD_RTN", 1.0): 15, ("/PD_RTN", .8): 4}):
        raise ValueError(f"Check branch and supply via banks {counts}")
    for n in range(1, 5):
        for x in (17.325, 18.725, 20.125):
            for y in (19.1, 20.5, 21.9):
                at = tuple(round(v, 5) for v in pdb1.channel(n, x, y))
                if vias.get(at) != (f"/M{n}_RTN", 1.0):
                    raise ValueError("Source via bank changed")
    for name, plated in (("PTH", True), ("NPTH", False)):
        want = Counter((round(x, 5), round(y, 5), d) for x, y, d, p in pdb1.bores() if p == plated)
        if plated:
            want.update((x, y, w / 2) for (x, y), (_, w) in vias.items())
        drills = read_drill(files[f"PDB1-{name}.drl"], pdb1.ORIGIN)
        actual = Counter({(x, -y, d): qty for (x, y, d), qty in drills.items()})
        if actual != want:
            raise ValueError(f"{name} discrepancy, extra {actual - want}, missing {want - actual}")
    return len(vias)


def openings(data, layer):
    """Return flash coordinates and apertures for KiCad's mask and paste plots."""
    if f"%TF.FileFunction,{layer}*%" not in data:
        raise ValueError(f"Incorrect layer {layer}")
    if "%MOMM*%" not in data or "%FSLAX46Y46*%" not in data or "M02*" not in data:
        raise ValueError("Invalid fabrication plot units or trailer")
    shapes, result = apertures(data), {}
    aperture = part = None
    for line in data.splitlines():
        if m := re.fullmatch(r"D(\d+)\*", line):
            aperture = shapes[m[1]]
        elif m := re.fullmatch(r"%TO\.C,(\w+)\*%", line):
            part = m[1]
        elif line == "%TD*%":
            part = None
        elif m := re.fullmatch(r"X(-?\d+)Y(-?\d+)D03\*", line):
            at = point(m[1], m[2])
            if at in result or not part or not aperture:
                raise ValueError(f"Duplicate or incomplete {layer} flash at {at}")
            result[at] = part, aperture
        elif line.startswith(("X", "Y", "G36", "G37")):
            raise ValueError(f"Unexpected {layer} stroke")
    return result


def mask_core(shape):
    """Axis-aligned core half-extents and corner radius of a KiCad mask flash."""
    if shape[0] == "C":
        return 0, 0, shape[1] / 2
    if shape[0] == "R":
        return shape[1] / 2, shape[2] / 2, 0
    if shape[0] == "RoundRect" and len(shape) == 11 and shape[-1] == 0:
        # The macro encodes the four arc centres, already rotated by KiCad.
        corners = set(zip(shape[2:10:2], shape[3:10:2]))
        x, y = abs(shape[2]), abs(shape[3])
        if corners == {(i, j) for i in (-x, x) for j in (-y, y)}:
            return x, y, shape[1]
    raise ValueError(f"Unsupported mask aperture {shape}")


def check_mask(data, top, via_drills=None):
    pads = pad_centres(top)
    holes = {(round(x, 5), round(y, 5)): d for x, y, d, plated in pdb1.bores() if not plated}
    actual = openings(data, "Soldermask,Top" if top else "Soldermask,Bot")
    if set(actual) != set(pads.values()) | set(holes):
        raise ValueError("Mask must expose all pads and mechanical holes, tent all vias")
    for at, d in holes.items():
        if actual[at][1] != ("C", d):
            raise ValueError(f"Wrong mechanical hole opening {at}")
    for pin, at in pads.items():
        refdes, num = pin.split(".")
        part, shape = actual[at]
        if part == "U2":
            check_u2(pin, shape)
        if part != refdes:
            raise ValueError(f"Mask registration changed for {pin}")
        if re.fullmatch(r"J[1-4]0[123]", part) and shape != (("R", 6.0, 6.0) if num == "1" else ("C", 6.0)):
            raise ValueError(f"Wire pad polarity marker or opening changed on {part}")
    # A drill can clip an adjacent opening even with no flash at the via
    # centre. Same-net routing DRC does not catch solder wicking there.
    for (x, y), (part, shape) in actual.items():
        half_x, half_y, radius = mask_core(shape)
        for (vx, vy), drill in (via_drills or {}).items():
            dx = max(abs(vx - x) - half_x, 0)
            dy = max(abs(vy - y) - half_y, 0)
            gap = math.hypot(dx, dy) - radius - drill / 2
            if gap <= 1e-9:
                face = "top" if top else "bottom"
                raise ValueError(f"Via {(vx, vy)} intersects {part} {face} mask opening (gap {gap:.4f} mm)")
    return len(actual)


def stencil_plan(windows):
    """Screen one possible stepped foil. The assembler must approve the process.

    Gerber X2 coordinates (mm), with negative Y. Only the U2 group is
    recessed. Use the whole flash envelope for conservative edge distances,
    but the true rounded perimeter and area for the paste-release ratio.
    """
    left, bottom, right, top = 140.5, -125.5, 166.25, -107.5
    recessed = {"U2", "C1", "C3", "C4", "D1", "R1", "R2", "R3", "R4", "R5"}
    ox, oy = pdb1.ORIGIN
    stats = {}
    for (x, y), (ref, shape) in windows.items():
        x, y = x + ox, y - oy
        a, b, r = mask_core(shape)
        w, h = 2 * (a + r), 2 * (b + r)
        if min(w, h) <= 0 or r < 0:
            raise ValueError(f"Invalid stencil dimensions for {ref}")
        if ref in recessed:
            thickness, keepout = 100, 2.0
            gap = min(x - left - w / 2, right - x - w / 2, y - bottom - h / 2, top - y - h / 2)
        else:
            thickness, keepout = 150, 0.65
            gap = math.hypot(max(0, left - x - w / 2, x - right - w / 2),
                             max(0, bottom - y - h / 2, y - top - h / 2))
        if gap + 1e-9 < keepout:
            raise ValueError(f"Review stencil step at {ref} ({gap:.3f} mm)")
        area = w * h - (4 - math.pi) * r**2
        perimeter = 2 * (w + h) - (8 - 2 * math.pi) * r
        ratio = 1000 * area / (perimeter * thickness)
        if ratio < 0.66:
            raise ValueError(f"Review stencil area ratio at {ref} ({ratio:.3f})")
        zone = stats.setdefault(str(thickness), {"windows": 0, "min_gap_mm": math.inf, "min_ratio": math.inf})
        zone["windows"] += 1
        zone["min_gap_mm"] = min(zone["min_gap_mm"], round(gap, 5))
        zone["min_ratio"] = min(zone["min_ratio"], round(ratio, 5))
    return {"status": "FOR_DFM_REVIEW", "recess_xyxy_mm": [left, bottom, right, top], "foil_um": stats}


def check_paste(data):
    """Match every window against the SMD placement, including split D²PAK tabs."""
    actual = openings(data, "Paste,Top")
    plan = stencil_plan(actual)
    smd = positions()
    for pin, at in pad_centres(True).items():
        part, num = pin.split(".")
        if part not in smd:
            continue
        if pin == "U2.21":
            for dy in (-.675, .675):
                centre = at[0], round(at[1] + dy, 5)
                if actual.pop(centre, None) != ("U2", ("R", 1.47, 1.15)):
                    raise ValueError("Incorrect U2 split thermal pad stencil")
        elif part == "U2":
            refdes, shape = actual.pop(at, (None, None))
            if refdes != part:
                raise ValueError(f"Missing paste aperture {pin}")
            check_u2(pin, shape, paste=True)
        elif part == "J2":
            length = 6.0 if num.endswith("b") else 3.5
            if actual.pop(at, None) != ("J2", ("R", 2.0, length)):
                raise ValueError(f"Incorrect terminal opening for {pin}")
        elif re.fullmatch(r"[DQ][1-4]01", part) and num == "2":
            # Q and D are rotated a quarter turn with respect to each other.
            dx, dy, w, h = 2.3, 2.85, 4.1, 5.2
            if smd[part][2] % 180:
                dx, dy, w, h = dy, dx, h, w
            for i in (-dx, dx):
                for j in (-dy, dy):
                    centre = round(at[0] + i, 5), round(at[1] + j, 5)
                    if actual.pop(centre, None) != (part, ("R", w, h)):
                        raise ValueError(f"Incorrect exposed tab stencil {part}")
        elif actual.pop(at, (None,))[0] != part:
            raise ValueError(f"Incorrect paste opening for {pin}")
    if actual:
        raise ValueError(f"Unexpected stencil apertures {sorted(actual)}")
    return plan


def check_step(path, drills):
    """Compare the KiCad FR4 core with MCAD datums and both checked Excellon layers."""
    from math import pi

    from build123d import GeomType, import_step

    model = import_step(path)
    board = max(model.solids(), key=lambda solid: solid.volume)
    box = board.bounding_box()
    if not model.is_valid or tuple(round(v, 5) for v in box.size) != (183, 164, 1.44):
        raise ValueError("Unexpected KiCad STEP geometry")
    expected = Counter()
    for file in drills:
        for (x, y, d), count in read_drill(file, pdb1.ORIGIN).items():
            expected[x, -y, d] += count
    bores = Counter()
    for face in board.faces().filter_by(GeomType.CYLINDER):
        b = face.bounding_box()
        if abs(b.size.Z - 1.44) > 1e-5:
            raise ValueError("Partial bore in PCB STEP")
        x, y, _ = b.center()
        bores[round(x, 5), round(y, 5), round(2 * face.radius, 5)] += 1
    if bores != expected:
        raise ValueError("KiCad STEP, CAD and drill holes differ")
    outline = pdb1.OUTLINE
    area = abs(sum(x * v - u * y for (x, y), (u, v) in zip(outline, outline[1:] + outline[:1]))) / 2
    area -= sum(pi * d**2 / 4 for _, _, d in bores.elements())
    if abs(board.volume - 1.44 * area) > 0.001:
        raise ValueError("KiCad STEP core volume differs from mechanical drawing")


def cli(*args):
    return subprocess.run(["kicad-cli", *args], check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def run_checks(src, tmp):
    sch, board = src / "PDB1.kicad_sch", src / "PDB1.kicad_pcb"
    common = ["--format", "json", "--severity-all", "--exit-code-violations"]
    cli("sch", "erc", *common, "-o", tmp / "erc.json", sch)
    cli("pcb", "drc", *common, "--all-track-errors", "--schematic-parity", "-o", tmp / "drc.json", board)
    erc = json.loads((tmp / "erc.json").read_text())
    drc = json.loads((tmp / "drc.json").read_text())
    if (
        not erc["sheets"]
        or any(s["violations"] for s in erc["sheets"])
        or any(drc[k] for k in ("violations", "schematic_parity", "unconnected_items"))
    ):
        raise ValueError("PDB1 KiCad checks failed")
    netlist = tmp / "PDB1.xml"
    cli("sch", "export", "netlist", "--format", "kicadxml", "-o", netlist, sch)
    tree = ET.parse(netlist)
    for tag in ("source", "uri"):
        for elem in tree.iter(tag):
            if elem.text:
                elem.text = Path(elem.text).name
    tree.write(netlist, encoding="utf-8", xml_declaration=True)
    check_nets(netlist)
    cli("sch", "export", "pdf", "-o", tmp / "PDB1.pdf", sch)
    cli(
        "pcb",
        "export",
        "pos",
        "--units",
        "mm",
        "--format",
        "csv",
        "--side",
        "front",
        "--smd-only",
        "-o",
        tmp / "PDB1-smd-origins.csv",
        board,
    )
    check_pos(tmp / "PDB1-smd-origins.csv")
    layers = "F.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,F.Paste,Edge.Cuts"
    cli(
        "pcb",
        "export",
        "gerbers",
        "-l",
        layers,
        "--no-protel-ext",
        "--subtract-soldermask",
        "--precision",
        "6",
        "-o",
        tmp,
        board,
    )
    cli(
        "pcb",
        "export",
        "drill",
        "--format",
        "excellon",
        "--excellon-units",
        "mm",
        "--excellon-separate-th",
        "-o",
        tmp,
        board,
    )
    actual = {p.name for p in tmp.iterdir() if p.suffix in (".gbr", ".drl")}
    if actual != BARE | {"PDB1-F_Paste.gbr"}:
        raise ValueError(f"Unexpected fabrication files: {actual}")
    stencil = check_paste((tmp / "PDB1-F_Paste.gbr").read_text())
    check_stack(json.loads((tmp / "PDB1-job.gbrjob").read_text()))
    archive = tmp / "PDB1-r06-bare-review.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        for name in sorted(BARE):
            z.write(tmp / name, name)
    with ZipFile(archive) as z:
        files = {key: z.read(key).decode() for key in z.namelist()}
        vias = check_fab(files)
    step = tmp / "PDB1-bare.step"
    ox, oy = pdb1.ORIGIN
    cli(
        "pcb",
        "export",
        "step",
        "--no-components",
        "--include-tracks",
        "--include-pads",
        "--include-zones",
        "--include-soldermask",
        "--cut-vias-in-body",
        "--user-origin",
        f"{ox}x{oy}mm",
        "-o",
        step,
        board,
    )
    check_step(step, [files["PDB1-PTH.drl"], files["PDB1-NPTH.drl"]])
    pdb1_assembly.generate(
        tmp, board, cli, pad_centres(True), PIN_NET, check_copper(files["PDB1-F_Cu.gbr"], True)
    )
    return archive, vias, stencil


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(out):
    out.mkdir(parents=True, exist_ok=True)
    report = out / "review.json"
    report.write_text('{"status":"INCOMPLETE","hardware":"UNTESTED"}\n')
    version = cli("version")
    if not version.startswith("9."):
        raise ValueError("KiCad 9 with matching standard libraries required")
    boards.revision(SOURCE, "PDB1")
    check_bom(SOURCE / "bom.csv")
    check_rules(json.loads((SOURCE / "PDB1.kicad_pro").read_text()))
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        # Protect the authoritative project from .prl churn and plugin defaults.
        src = tmp / "source"
        shutil.copytree(SOURCE, src, ignore=shutil.ignore_patterns(
            ".history", "*-backups", "*.kicad_prl", "*.kicad_*-bak", "~*"))
        archive, vias, stencil = run_checks(src, tmp)
        for p in tmp.iterdir():
            if p.is_file() and p.name not in BARE:
                shutil.copyfile(p, out / p.name)
        shutil.copyfile(src / "bom.csv", out / "bom.csv")
        result = {
            "name": "PDB1",
            "status": "CAD_CHECKS_ONLY",
            "hardware": "UNTESTED",
            "kicad": version,
            "outline_mm": [183, 164],
            "pcb_mm": pdb1.THICKNESS,
            "outer_copper_um": 70,
            "stencil": stencil,
            "nets": len(NETS),
            "pins": len(PIN_NET),
            "fitted": len(FITTED),
            "smd": len(positions()),
            "pth": sum(p for *_, p in pdb1.bores()) + vias,
            "vias": vias,
            "npth": sum(not p for *_, p in pdb1.bores()),
            "outputs": {
                p.name: digest(out / p.name)
                for p in sorted(tmp.iterdir())
                if p.is_file() and p.name not in BARE
            },
            "issues": {"erc": 0, "drc": 0, "parity": 0, "unconnected": 0},
            "archive_sha256": digest(out / archive.name),
            "sha256": {
                str(p.relative_to(src)): digest(p)
                for p in sorted(src.rglob("*"))
                # The public drawing can be replaced by this export after review.
                # package.py compares its page contents with the checked output.
                if p.is_file() and p.name != "PDB1.pdf" and p.suffix not in (".kicad_prl", ".md")
            },
        }
        report.write_text(json.dumps(result, indent=2) + "\n")
        print(
            f"PDB1 review only. {result['nets']} nets, {result['pins']} pins, {vias} vias. Hardware untested."
        )
        print(out / archive.name)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, nargs="?", default=ROOT / "out/main/PDB1")
    export(parser.parse_args().out)

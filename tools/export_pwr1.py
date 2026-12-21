"""Offline PWR1 design review. Needs KiCad 9 CLI and stock footprint libraries.

Keep the checks separate from the editable board. Compare ECAD netlist, IPC-D-356
test points, placement, procurement and the MCAD gauges before publishing outputs.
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

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from tokoguma.onboard import battery
from tokoguma.onboard import pwr1 as m
from tools import pwr1_assembly

SOURCE = ROOT / "electronics/PWR1"
PCB, SCH = "PWR1.kicad_pcb", "PWR1.kicad_sch"
POWER = set("PACK PACK_D BLOCK KS IGATE VCP VB LINK1 LINK2 LINK3 MID BUS PRE L1 L2 L3 L4 FCTRL FAUX BIAS COIL1 COIL2 COIL3 BOOSTD EQR PG PM PULL SW2 PG2 PM2 PULL2".split())
POWER.update("K2_D LINK2B TEST_A TEST_B TEST_C TEST_E TEST_F TEST_H TEST_J TEST_D".split())
# Independent pin contracts. In particular, LM74700D-Q1 SOIC pin 8 is
# CATHODE and the MCP6549 uses the quad op-amp pin arrangement.
PINOUT = {
    "RS2": "LINK2 LINK2B", "U14": "LINK2B GND GND GND K2_I VCC GND LINK2",
    "U15": "K2_OK K2_LO K2_F GND K2_HI K2_I K2_OK VCC",
    "U16": "DRV3 SCK GND TEST_DRV VCC", "Q12": "TEST_G GND TEST_D",
    "U17": "CLEAR_N GND K2_P K2_N VCC", "C51": "K2_P GND", "C52": "VCC GND",
    "R106": "LINK2B K2_D", "R107": "K2_D K2_P", "R108": "K2_P GND",
    "R109": "VCC K2_P", "R110": "DRV3 K2_P", "R111": "CMD2 K2_N",
    "R112": "K2_N GND", "R113": "K2_P GND",
    "C50": "K2_F GND", "R85": "LINK2B GND", "R86": "K2_I GND", "R87": "K2_I K2_F",
    "R88": "K2_OK K2_F", "R89": "VCC K2_LO", "R90": "K2_LO GND",
    "R91": "VCC K2_HI", "R92": "K2_HI GND", "R93": "VCC K2_OK",
    "R94": "K2_OK MOSI", "R95": "MOSI GND", "R96": "TEST_DRV TEST_G", "R97": "TEST_G GND",
    "U13": "CLEAR_N GND S_UV S_OV VCC CLEAR_N", "C46": "VCC GND",
    "R81": "PACK_D S_UV", "R82": "S_UV S_OV", "R83": "S_OV GND",
    "D10": "PACK NC PACK_D", "R84": "PACK GND",
    "U1": "GND PACK NC VCP PACK IGATE NC KS",
    "U2": "VB GND GND GND ISENSE VCC GND BLOCK",
    "U3": "GND NC NC AUX12 GND FAUX",  # 1 7 8 9 10 16
    "U4": "AUX12 GND VCC",
    "U5": "CLEAR_N LIMIT S_A VCC S_B LIMIT CLEAR_N CLEAR_N ISENSE LIMIT GND S_VB LIMIT CLEAR_N",
    "U6": "CLEAR_N GND GND WDI VCC",
    "U7": "CLEAR_N VCC ARM_CLK VCC ARMED NC GND NC RUN VCC GO_CLK ARMED CLEAR_N VCC",
    "U8": "RUN CMD1 DRV1 RUN CMD2 DRV2 GND DRV3 CMD3 RUN BOOST DRV3 SCK VCC",
    "U9": (
        "OK_FB ARM_FB GND VCC GND VCC CMD2 CMD3 GO_FB WDI INHIBIT ARM_CLK GO_CLK CMD1 "
        "MOSI MISO SCK VCC S_A AREF GND S_B S_VB S_MID S_BUS ISENSE HOT BOARD RESET_N ARM_N START_N HB_N"
    ),
    "U10": "HB_LED PI_GND GND HB_N", "R48": "PI_HB HB_LED", "R49": "VCC HB_N",
    "R74": "VCC TH_LOOP", "R75": "TH_LOOP TH_GATE",
    "Q9": "TH_GATE GND CLEAR_N", "C44": "TH_GATE GND",
    "U11": "EQP GND EQN EN2 VCC",
    "U12": "RDY_A RDY_K PI_GND RDY_C", "Q8": "RDY_G GND RDY_K",
    "R69": "MISO RDY_A", "R70": "RUN RDY_G", "R71": "RDY_G GND",
    "R72": "PI_3V3 RDY_C", "R73": "RDY_C PI_RDY",
    "F7": "BOOSTD EQR", "Q6": "PG SW2 PRE", "Q7": "EN2 GND PULL",
    "Q10": "PG2 BOOSTD SW2", "Q11": "EN2 GND PULL2",
    "R77": "SW2 PG2", "D9": "SW2 PG2", "C45": "SW2 PG2", "R78": "PG2 PM2", "R79": "PM2 PULL2",
    "R80": "EN2 GND",
    "R57": "PRE PG", "D7": "PRE PG", "C42": "PRE PG", "R58": "PG PM", "R59": "PM PULL",
    "R60": "BOOST EN2", "R61": "EN2 GND", "R62": "SCK GND",
    "R63": "PRE EQN", "R64": "EQN GND", "R65": "EQN GND",
    "R66": "BUS EQP", "R67": "VCC EQP", "R68": "EQP GND",
    "J1": "PACK GND", "J2": "PRE BUS", "J7": "FCTRL GND", "J8": "AUX12 NC_A AUX12 NC_B",
    "J9": "GND ARM_N START_N HOT GND TH_LOOP GND", "J10": "PI_HB PI_GND NC NC PI_3V3 PI_RDY", "J11": "MISO VCC SCK MOSI RESET_N GND",
    "F5": "VB FCTRL", "F6": "VB FAUX", "Q1": "IGATE BLOCK PACK", "RS1": "BLOCK VB",
    "D1": "PACK GND", "D2": "BLOCK GND", "D3": "AUX12 NC BIAS",
    "Q5": "INHIBIT GND CLEAR_N", "R7": "BIAS MID", "R8": "MID GND",
    "K1": "VB LINK1 LINK1 MID COIL1 NC_A", "K2": "MID LINK2 LINK2B BUS COIL2 NC_B",
    "K3": "MID LINK3 LINK3 PRE COIL3 NC_B",
    "C1": "PACK GND", "C2": "VCP PACK", "C3": "BLOCK GND", "C5": "FAUX GND",
    "C6": "AUX12 GND", "C7": "AUX12 GND", "C25": "LIMIT GND", "C37": "AREF GND",
    "R30": "VCC LIMIT", "R31": "LIMIT GND", "R32": "VCC CLEAR_N", "R33": "VCC INHIBIT",
    "R40": "CLEAR_N OK_FB", "R41": "ARMED ARM_FB", "R42": "RUN GO_FB", "R43": "VCC RESET_N",
    "RT1": "BOARD GND", "R76": "KS BLOCK", "D8": "KS PACK",
}


def check_pins(layout):
    contracts = PINOUT.copy()
    series = "BUS TEST_A TEST_B TEST_C TEST_E TEST_F TEST_H TEST_J TEST_D".split()
    for i, (left, right) in enumerate(zip(series, series[1:]), 98):
        contracts[f"R{i}"] = f"{left} {right}"
    for n in range(1, 5):
        contracts[f"F{n}"] = f"BUS L{n}"
        contracts[f"R{52+n}"] = "EQR BUS"
        for ref in (f"J{n+2}", f"C{n+10}", f"R{n+10}"):
            contracts[ref] = f"L{n} GND"
    for n, ch in enumerate("ABB", 1):
        contracts[f"R{2*n-1}"] = f"DRV{n} G{n}"
        contracts[f"R{2*n}"] = f"G{n} GND"
        contracts[f"Q{n+1}"] = f"G{n} GND COIL{n}"
        contracts[f"RV{n}"] = f"NC_{ch} COIL{n}"
    for n, net in enumerate(("ARMED", "RUN", "AUX12")):
        contracts[f"R{50+n}"] = f"{net} IND{n}"
        contracts[f"D{4+n}"] = f"GND IND{n}"
    for n, (source, signal) in enumerate((
        ("VB", "S_VB"), ("MID", "S_MID"), ("BUS", "S_BUS"), ("NC_A", "S_A"), ("NC_B", "S_B"),
    )):
        contracts[f"R{20+2*n}"] = f"{source} {signal}"
        contracts[f"R{21+2*n}"] = contracts[f"C{20+n}"] = f"{signal} GND"
    for n, net in enumerate(("ARM_N", "START_N", "HOT", "BOARD")):
        contracts[f"R{44+n}"] = f"VCC {net}"
        contracts[f"C{38+n}"] = f"{net} GND"
    for n, net in enumerate(("ARM_CLK", "GO_CLK", "CMD1", "CMD2", "CMD3", "WDI")):
        contracts[f"R{34+n}"] = f"{net} GND"
        contracts[f"H{1+n}"] = ""
    for n in (4, 8, 9, *range(30, 37), 43, 47, 48, 49):
        contracts[f"C{n}"] = "VCC GND"
    if contracts.keys() != layout.keys():
        raise ValueError(f"unmatched PWR1 references: {contracts.keys() ^ layout.keys()}")
    for ref, nets in contracts.items():
        if layout[ref].nets != tuple(nets.split()):
            raise ValueError(f"{ref}: check pin numbering against datasheet")
    if tuple((layout[f"H{i}"].x, layout[f"H{i}"].y) for i in range(1, 7)) != m.MOUNTS:
        raise ValueError("mount centres")


def read_bom(path):
    if (battery.TOP, battery.MID, battery.LOW, battery.BLEED) != (120_000, 560, 1130, 10_000):
        raise ValueError("PACK window model and R81–R84 BOM contract disagree")
    parts = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, strict=True):
            refs = row["refs"].split()
            if not refs or int(row["qty"]) != len(refs) or not row["mpn"]:
                raise ValueError(f"part count or MPN: {refs}")
            for ref in refs:
                if ref in parts or ref not in m.LAYOUT or row["footprint"].split(":")[-1] != m.LAYOUT[ref].package:
                    raise ValueError(f"BOM reference or package: {ref}")
                if (row["mpn"] == "-") != (row["type"] in ("WIRE", "NPTH")):
                    raise ValueError(f"assembly status: {ref}")
                parts[ref] = row
    if parts.keys() != m.LAYOUT.keys() or Counter(r["type"] for r in parts.values()) != {
        "SMD": 190, "THT": 18, "WIRE": 6, "NPTH": 6
    }:
        raise ValueError("placement inventory")
    # A schematic and a BOM copied together can still belong to an older
    # current scale, auxiliary limit or panel harness.
    for group, value, mpn in (
        ("RS1", "2.5m 5W 1%", "WSLP39212L500FEA"),
        ("RS2", "4m 5W 1%", "WSLP39214L000FEA"),
        ("U14", "INA240A4", "INA240A4DR"), ("U15", "TLV9022", "TLV9022DR"),
        ("U16", "SN74LVC1G125", "SN74LVC1G125DBVR"),
        ("U5", "MCP6549", "MCP6549-I/SL"),
        ("U7", "SN74HCS74", "SN74HCS74DR"), ("U8", "SN74HC08", "SN74HC08DR"),
        ("R6 R32", "4.7k", "0805W8F4701T5E"), ("R5", "100R", "0805W8F1000T5E"),
        ("U17", "TLV9021", "TLV9021DBVR"), ("R85 R110", "39k", "0805W8F3902T5E"),
        ("R86 R93", "10k", "0805W8F1002T5E"), ("R87", "1k", "0805W8F1001T5E"),
        ("R88", "1M", "0805W8F1004T5E"), ("R92 R112", "10k", "RT0805BRD0710KL"),
        ("R94", "2.2k", "0805W8F2201T5E"), ("R95 R97 R111", "47k", "0805W8F4702T5E"),
        ("R96", "100R", "0805W8F1000T5E"),
        ("R98 R99 R100 R101 R102 R103 R104 R105", "30R 3W", "352230RFT"),
        ("R30 R91 R108 R113", "17.8k", "RT0805BRD0717K8L"),
        ("U13", "TPS3700DDCR", "TPS3700DDCR"), ("D10", "BAS21", "BAS21,215"),
        ("R81 R106 R107", "120k", "RT0805BRD07120KL"),
        ("R82", "560R", "RT0805BRD07560RL"), ("R83 R90", "1.13k", "RT0805BRD071K13L"),
        ("R11 R12 R13 R14 R84", "10k", "CRCW201010K0FKEFHP"),
        ("R53 R54 R55 R56", "1.5R HP", "CRCW25121R50FKEGHP"),
        ("Q6 Q10", "IRF5210S", "IRF5210STRLPBF"), ("Q4 Q7 Q11 Q12", "IRLML0100", "IRLML0100TRPBF"),
        ("R58 R59 R78 R79", "2.2k", "FRP2010F2201TS"), ("D7 D9", "12V VGS", "BZT52H-B12,115"),
        ("R64 R67 R89 R109", "100k", "RT0805BRD07100KL"),
        ("F1 F2 F3 F4", "5A DC", "0885005.DR"), ("F5", "3.15A DC", "08853.15DR"),
        ("F6", "1A DC", "0885001.DR"), ("F7", "2A DC", "0885002.DR"),
        ("D1", "XFD11K45CA", "XFD11K45CA-M3/I"), ("D2", "TPSMB64A-L", "TPSMB64A-L"),
        ("K1 K2 K3", "HEV2aN 12V", "AHEV2291"), ("J9", "W18 PANEL", "B7B-XH-A(LF)(SN)"),
        ("D8", "62V Zener", "1SMB5944BT3G"), ("R76", "1.5k 3W", "35221K5FT"),
        ("Q1", "IPB048N15N5LF", "IPB048N15N5LFATMA1"),
        ("Q9", "2N7002", "2N7002,215"), ("R74", "2.2k", "0805W8F2201T5E"),
        ("R75", "1k", "0805W8F1001T5E"),
        ("C1 C2 C3 C4 C44 C46 C47 C48 C49 C52", "100n 100V", "CL21B104KCFNNNE"),
        ("C20 C21 C22 C23 C24", "10n 50V", "CL21B103KBANNNC"),
        ("C50 C51", "2.2n C0G", "CL21C222JBFNNNE"),
    ):
        for ref in group.split():
            if (parts[ref]["value"], parts[ref]["mpn"]) != (value, mpn):
                raise ValueError(f"protection BOM mismatch: {ref}")
    # The -VR diode is electrically different. The comparator reel and
    # tube share silicon and a footprint, but have distinct catalogue IDs.
    for ref, manufacturer, code in (("D2", "Littelfuse", ""), ("U5", "Microchip", "C640923")):
        if (parts[ref]["manufacturer"], parts[ref]["jlcpcb"]) != (manufacturer, code):
            raise ValueError(f"protection sourcing mismatch: {ref}")
    return parts


def check_schematic(path, parts):
    tree = ET.parse(path)
    seen = set()
    for item in tree.findall(".//comp"):
        ref = item.get("ref")
        info = parts[ref]
        if ref in seen or any(item.findtext(k) != info[v] for k, v in (
            ("value", "value"), ("footprint", "footprint"), ("fields/field[@name='MPN']", "mpn"),
            ("fields/field[@name='Manufacturer']", "manufacturer")
        )):
            raise ValueError(f"schematic part: {ref}")
        if item.findtext("fields/field[@name='LCSC Part #']", "") != info["jlcpcb"]:
            raise ValueError(f"JLCPCB part: {ref}")
        seen.add(ref)
    if seen != parts.keys():
        raise ValueError("schematic inventory")
    expected = {(p.ref, i): net for p in m.LAYOUT.values() for i, net in p.pins().items()}
    for el in tree.findall(".//net"):
        name = el.get("name").removeprefix("/")
        if (name in POWER) != (el.get("class") == "Power"):
            raise ValueError(f"netclass: {name}")
        if name.startswith("unconnected-"):
            if len(el.findall("node")) != 1:
                raise ValueError("joined NC contacts")
            name = "NC"
        for node in el.findall("node"):
            pad = node.get("ref"), int(node.get("pin"))
            if expected.pop(pad, None) != name:
                raise ValueError(f"wrong net {name} at {pad}")
    if expected:
        raise ValueError(f"missing connections {expected}")


def check_positions(path, parts):
    missing = {k for k, v in parts.items() if v["type"] in ("SMD", "THT")}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            ref = row["Ref"]
            p = m.LAYOUT[ref]
            x, y = m.ORIGIN[0] - float(row["PosX"]), -float(row["PosY"]) - m.ORIGIN[1]
            if (ref not in missing or p.package != row["Package"] or row["Val"] != parts[ref]["value"]
                    or {"F": "top", "B": "bottom"}[p.side] != row["Side"]
                    or not math.dist((p.x, p.y), (x, y)) < 0.001
                    or not abs(math.remainder(float(row["Rot"]) - p.angle, 360)) < 0.001):
                raise ValueError(f"placement: {ref}")
            missing.remove(ref)
    if missing:
        raise ValueError(f"missing placement {missing}")


def check_ipc(path):
    holes = []
    counts = Counter()
    for line in path.read_text().splitlines():
        if line[:3] not in ("317", "327", "367"):
            continue
        ref = line[20:26].strip()
        if ref == "VIA":
            continue
        pin = int(line[27:31].strip() or "0")
        net = line[3:20].strip()
        if pin:
            key = m.LAYOUT[ref].pins()[pin]
            if (key == "NC" and not net.endswith(f"-PAD{pin})")) or (key != "NC" and net != "/" + key):
                raise ValueError(f"PCB net: {ref}.{pin} = {net}")
            counts[ref, pin] += 1
        if line.startswith("327"):
            continue
        if (line[37] == "P") != bool(pin):
            raise ValueError(f"plating: {ref}")
        d, x, y = (int(s) * 0.00254 for s in (line[33:37], line[42:49], line[50:57]))
        holes.append((ref, pin, m.ORIGIN[0] - x, -y - m.ORIGIN[1], d))
    pads = Counter((p.ref, n) for p in m.LAYOUT.values() for n in p.pins())
    pads.update((f"K{j}", n) for j in range(1, 4) for n in range(1, 5))
    pads.update([("Q1", 2), ("Q6", 2), ("Q10", 2), ("U4", 2)])
    if counts != pads:
        raise ValueError(f"pad count: {pads-counts}, {counts-pads}")
    for a, b in zip(sorted(holes), sorted(m.bores()), strict=True):
        if a[:2] != b[:2] or math.dist(a[2:], b[2:]) > 0.0045:
            raise ValueError(f"hole {a} vs {b}")
    return len(holes)


def check_markings(data, parts):
    # Free text does not participate in KiCad's schematic parity test.
    labels = re.findall(r'\(gr_text "([^"]+)"\s+\(at ([-.\d]+) ([-.\d]+) [-.\d]+\)\s+\(layer "([FB])\.SilkS"\)', data)
    for ref, expected, x, y, face in (
        ("revision", "r0.5  /  10S", 155.5, 149.5, "F"),
        ("revision", "10S    42V MAX     0.5", 134, 51.4, "B"),
        ("U17", "U17", 156.8, 54.75, "B"),
        ("RS2", "RS2   4m", 150, 84.7, "B"),
        ("J9", "0   R   S   T   0   H   0", 196.5, 142.6, "F"),
        ("RS1", "RS1  2m5", 102, 128.5, "F"),
    ):
        if not any(s == expected and side == face and (float(px), float(py)) == (x, y)
                   for s, px, py, side in labels):
            raise ValueError(f"silkscreen {ref}: expected {expected}")
    for ref in [*(f"C{i}" for i in range(11, 15)), *(f"F{i}" for i in range(1, 8))]:
        p = m.LAYOUT[ref]
        origin = m.ORIGIN[0] - p.x, m.ORIGIN[1] + p.y
        around = [s for s, x, y, side in labels if side == p.side and math.dist((float(x), float(y)), origin) < 9]
        if ref.startswith("C"):
            expected = parts[ref]["value"].split()[-1]
            ok = ref in around and [s for s in around if re.fullmatch(r"\d+V", s)] == [expected]
        else:
            expected = parts[ref]["value"].split()[0]
            ok = any(s.split()[0] == ref and s.split()[-1] == expected for s in around)
        if not ok:
            raise ValueError(f"silkscreen {ref}: expected {expected}")


def check_board(source):
    project = json.loads((source / "PWR1.kicad_pro").read_text())
    cfg = project["board"]["design_settings"]
    rules = cfg["rules"]
    classes = {c["name"]: c["clearance"] for c in project["net_settings"]["classes"]}
    if (cfg["drc_exclusions"] or classes["Power"] < 0.45 or classes["Default"] < 0.2
            or rules["min_track_width"] < 0.2 or rules["min_hole_clearance"] < 0.3
            or rules["min_silk_clearance"] < 0.17 or rules["min_text_height"] < 1.0
            or rules["min_text_thickness"] < 0.15):
        raise ValueError("relaxed fabrication rules")
    data = (source / PCB).read_text()
    check_markings(data, read_bom(source / "bom.csv"))
    if float(re.search(r"\(general\s+\(thickness (\S+)\)", data)[1]) != m.THICKNESS:
        raise ValueError("board thickness")
    stack = re.findall(r'\(layer "([^.]+\.Cu)"\s+\(type "copper"\)\s+\(thickness ([.\d]+)\)', data)
    if stack != [("F.Cu", "0.07"), ("In1.Cu", "0.035"), ("In2.Cu", "0.035"), ("B.Cu", "0.07")]:
        raise ValueError("board stack")
    edges = set()
    for section in re.findall(r"\n\t\(gr_line\n(.*?)\n\t\)", data, re.S):
        if '(layer "Edge.Cuts")' in section:
            edge = re.findall(r"\((?:start|end) ([\d.]+) ([\d.]+)\)", section)
            edges.add(frozenset((m.ORIGIN[0]-float(x), float(y)-m.ORIGIN[1]) for x, y in edge))
    if edges != {frozenset((u, v)) for u, v in zip(m.OUTLINE, m.OUTLINE[1:] + m.OUTLINE[:1])}:
        raise ValueError("PCB outline")


def export(target):
    check_pins(m.LAYOUT)
    check_board(SOURCE)
    parts = read_bom(SOURCE / "bom.csv")
    with tempfile.TemporaryDirectory() as temp:
        src = Path(temp) / "PWR1"
        shutil.copytree(SOURCE, src, ignore=shutil.ignore_patterns(
            ".history", "*-backups", "*.kicad_prl", "*.kicad_*-bak", "~*", "firmware"))
        out = Path(temp) / "review"
        out.mkdir()

        def run(*args):
            subprocess.run(["kicad-cli", *args], cwd=src, check=True)

        for domain, check, design in [("sch", "erc", SCH), ("pcb", "drc", PCB)]:
            extra = ["--schematic-parity", "--all-track-errors"] if domain == "pcb" else []
            run(domain, check, "--severity-all", "--exit-code-violations", *extra, "-o", out / f"{check}.rpt", design)
        xml = src / "nets.xml"
        run("sch", "export", "netlist", "--format", "kicadxml", "-o", xml, SCH)
        check_schematic(xml, parts)
        pos = out / "positions.csv"
        run("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "-o", pos, PCB)
        check_positions(pos, parts)
        ipc = out / "PWR1.d356"
        run("pcb", "export", "ipcd356", "-o", ipc, PCB)
        holes = check_ipc(ipc)
        pwr1_assembly.generate(src, PCB, run, ipc, parts)
        run("sch", "export", "pdf", "-o", out / "PWR1.pdf", SCH)
        run("pcb", "export", "pdf", "--mode-multipage", "--layers", "F.Silkscreen,F.Cu,In1.Cu,In2.Cu,B.Cu,B.Silkscreen",
            "--common-layers", "Edge.Cuts", "-o", src / "plots", PCB)
        shutil.move(src / "plots" / "PWR1.pdf", out / "layers.pdf")
        for side in ("top", "bottom"):
            run("pcb", "render", "--side", side, "--width", "2000", "--height", "1300",
                "--zoom", "1.28", "-o", out / f"bare-{side}.png", PCB)
        shutil.copy(SOURCE / "bom.csv", out)
        sources = [SOURCE / name for name in [
            PCB, SCH, "PWR1.kicad_pro", "bom.csv", "TokogumaPower.kicad_sym", "fp-lib-table", "sym-lib-table",
        ]]
        sources.extend(sorted((SOURCE / "TokogumaPower.pretty").glob("*.kicad_mod")))
        summary = {
            "status": "DESIGN_REVIEW", "hardware": "UNTESTED", "release": False,
            "erc": 0, "drc": 0, "schematic_parity": True, "non_via_drills": holes,
            "parts": dict(Counter(v["type"] for v in parts.values())),
            "sha256": {
                **{str(path.relative_to(SOURCE)): hashlib.sha256(path.read_bytes()).hexdigest() for path in sources},
                "pwr1_layout.csv": hashlib.sha256(Path(m.__file__).with_name("pwr1_layout.csv").read_bytes()).hexdigest(),
            },
            "outputs": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(out.iterdir()) if f.is_file()},
            "kicad": subprocess.check_output(["kicad-cli", "version"], text=True).strip(),
        }
        (out / "review.json").write_text(json.dumps(summary, indent=2) + "\n")
        shutil.copytree(out, target, dirs_exist_ok=True)
        print(f"Checked {holes} bores, {len(parts)} references. Prototype review only.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=ROOT / "out/main/PWR1")
    export(parser.parse_args().directory)

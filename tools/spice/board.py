"""Check the port mapping and the passive values used in the reduced decks."""

import csv
import re
from functools import cache

from tokoguma.onboard import battery, pd, pdb1, power, shunt
from tools import export_pdb1, export_pwr1

from . import charge
from .engine import ROOT


def pads(file):
    """Read numbered pads in the project's KiCad 9 output, including tab duplicates."""
    result = {}
    for fp in file.read_text().split("\n\t(footprint ")[1:]:
        props = dict(re.findall(r'\(property "(Reference|Value)" "([^"]+)"', fp))
        ref = props["Reference"]
        nets = {}
        for pad in fp.split("\n\t\t(pad ")[1:]:
            number = pad.split('"')[1]
            if not number:
                continue
            net = re.search(r'\(net \d+ "([^"]+)"', pad.split("\n\t\t)", 1)[0])
            if net:
                name = net[1].removeprefix("/")
                if nets.setdefault(int(number), name) != name:
                    raise ValueError(f"{ref}: multiple pad nets")
        if ref in result:
            raise ValueError(f"{ref}: duplicate footprint")
        result[ref] = props.get("Value"), nets
    return result


def validate():
    export_pdb1.check_bom(export_pdb1.SOURCE / "bom.csv")
    export_pwr1.check_pins(export_pwr1.m.LAYOUT)
    bom = export_pwr1.read_bom(export_pwr1.SOURCE / "bom.csv")
    pwr = pads(export_pwr1.SOURCE / "PWR1.kicad_pcb")
    pdb = pads(export_pdb1.SOURCE / "PDB1.kicad_pcb")
    check_values(pwr, pdb)
    controller_wires()
    for ref, (value, _, _) in export_pdb1.FITTED.items():
        if pdb[ref][0] != value:
            raise ValueError(f"PDB1 {ref}: value mismatch")
    for pin, net in export_pdb1.PIN_NET.items():
        ref, num = pin.split(".")
        if pdb[ref][1][int(num)] != net.removeprefix("/"):
            raise ValueError(f"PDB1 {pin}: net mismatch")
    for ref, row in bom.items():
        value, pins = pwr[ref]
        if value != row["value"]:
            raise ValueError(f"PWR1 {ref}: {value}, expected {row['value']}")
        expected = export_pwr1.m.LAYOUT[ref].nets
        for num, net in zip(sorted(pins), expected, strict=True):
            actual = pins[num]
            if actual != net and not (
                net == "NC" and actual.startswith("unconnected-")
            ):
                raise ValueError(f"PWR1 {ref}.{num}: {actual}, expected {net}")


def wires():
    path = ROOT / "docs/main/wire_stock.csv"
    with path.open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    return {r["route"]: int(r["stock_mm"]) / 1000 for r in rows}


def controller_wires():
    """Primary and secondary must not trade endpoints, polarities or wire sizes."""
    stock = wires()
    if stock["W12"] != 0.300 or stock["W13"] != pdb1.W13_LEAD_MM / 1000:
        raise ValueError("review F5 and W13 impedances against wire stock")
    with (ROOT / "docs/main/terminations.csv").open(encoding="utf-8-sig") as stream:
        ends = [
            (r["route"], r["awg"], r["signal"], r["source"], r["dest"])
            for r in csv.DictReader(stream) if r["route"] in ("W12", "W13")
        ]
    if ends != [
        ("W12", "22", "FCTRL", "J7.1", "PDB1.J1.1"),
        ("W12", "22", "GND", "J7.2", "PDB1.J1.2"),
        ("W13", "20", "PD_12V", "PDB1.J2.1", "PD1.+"),
        ("W13", "20", "PD_RTN", "PDB1.J2.2", "PD1.-"),
    ]:
        raise ValueError("review W12 and W13 connections")


@cache
def length(name):
    return wires()[name]


def check_values(pwr, pdb):
    """Explicit contract for the modeled paths, separate from the exporter."""

    def expect(board, groups):
        for refs, value in groups.items():
            for ref in refs.split():
                if board[ref][0] != value:
                    raise ValueError(f"{ref}: transient model expects {value}")

    expect(
        pwr,
        {
            "C1 C3 C42 C45 C47 C48 C49 C52": "100n 100V",
            "C5": "1u 100V",
            "C20 C21 C22 C23 C24": "10n 50V",
            "C51": f"{charge.C51_NF:g}n C0G",
            "C50": f"{charge.C50_NF:g}n C0G",
            "C11 C12 C13 C14": f"{shunt.PWR_MF * 1000:g}u 80V",
            "R7 R8": "22k",
            "R11 R12 R13 R14": f"{power.BLEED / 1000:g}k",
            "R20 R22 R24 R63 R66 R106 R107": "120k",
            "R21 R23 R25 R31 R65 R68 R86 R92 R93 R112": "10k",
            "R30 R91 R108 R113": f"{power.LIMIT_TOP_K:g}k",
            "R6 R32 R57 R77": "4.7k",
            "R53 R54 R55 R56": f"{power.ASSIST_CHIP_R:g}R HP",
            "R58 R59 R60 R78 R79 R94": "2.2k",
            "R61 R80 R95 R97 R111": "47k",
            "R64 R67 R89 R109": "100k",
            "R81": f"{battery.TOP / 1000:g}k",
            "R82": f"{battery.MID}R",
            "R83 R90": f"{battery.LOW / 1000:g}k",
            "R84": f"{battery.BLEED / 1000:g}k",
            "RS1": "2.5m 5W 1%",
            "RS2": "4m 5W 1%",
            "R87": "1k",
            "R88": "1M",
            "R5 R96": "100R",
            "R85 R110": "39k",
            "R98 R99 R100 R101 R102 R103 R104 R105": "30R 3W",
            "D3 D10": "BAS21",
            "D7 D9": "12V VGS",
            "Q1": "IPB048N15N5LF",
            "Q6 Q10": "IRF5210S",
            "Q4 Q7 Q11 Q12": "IRLML0100",
            "U1": "LM74700D-Q1",
            "U2": "INA240A2",
            "U5": "MCP6549",
            "U7": "SN74HCS74",
            "U8": "SN74HC08",
            "U9": "ATmega328P",
            "U11": "TLV1701",
            "U13": "TPS3700DDCR",
            "U14": "INA240A4",
            "U15": "TLV9022",
            "U16": "SN74LVC1G125",
            "U17": "TLV9021",
            "D1": "XFD11K45CA",
            "K1 K2 K3": "HEV2aN 12V",
            "F1 F2 F3 F4": "5A DC",
            "F5": "3.15A DC",
            "F6": "1A DC",
            "F7": "2A DC",
        },
    )
    expect(
        pdb,
        {
            "U1": "RP50-4812SAW_P",
            "U2": "TPS25944L",
            "J2": "2060-452/998-404",
            "C1": f"{pd.C1_UF:g}u 25V",
            "C2": f"{pd.C2_UF:g}u 35V",
            "C3": f"{pd.C3_NF:g}n C0G",
            "C4": f"{pd.C4_UF:g}u 100V",
            "R1": f"{pd.R1_K:g}k",
            "R2": f"{pd.R2_K:g}".replace(".", "k"),
            "R3": f"{pd.R3_K:g}k",
            "R5": f"{pd.R5_K:g}k",
            "R4": f"{pd.R4_K:g}".replace(".", "k"),
            "D1": "PMEG4050EP",
            "R101 R102": "1k5",
            "R103": f"{shunt.REF_R / 1000:g}k",
            "R104": f"{shunt.RH / 1000:g}k",
            "R105": f"{shunt.RL / 1000:g}k",
            "R106": f"{shunt.RF / 1e6:g}M",
            "R107": "47R",
            "R108": f"{shunt.PULL_R / 1000:g}k",
            "R109": f"{shunt.UV_R / 1000:g}k",
            "R110": f"{shunt.UV_LOW_R / 1000:g}k",
            "R111": f"{shunt.SHDN_R / 1000:g}k",
            "R112": "10k",
            "C101": "470n 100V",
            "C102 C105": "100n 50V",
            "C103": f"{shunt.FILTER_PF / 1000:g}n C0G",
            "C104": "1u 100V",
            "C106": f"{shunt.LOCAL_MF * 1000:g}u 80V",
            "Q101": "STB100N10F7",
            "D101": "STPS41H100CG",
            "U101": "TLV1805DBVR",
            "U102": "LM4040A25",
            "U103": "TPS3700DDCR",
        },
    )
    with (ROOT / "docs/main/purchases.csv").open(encoding="utf-8-sig") as f:
        parts = {r["id"]: r["spec"] for r in csv.DictReader(f)}
    if pd.R4_K != 24.9 or "YB-MPP01-V1.0" not in parts["PD1"]:
        raise ValueError("review U2 thresholds and PD1 assumptions")
    if (parts["W11"], parts["RD"], power.PRECHARGE_R, power.RESISTOR) != (
        "Vishay LPS0300H4R70JB",
        "Vishay LPS0300H2R00FB",
        4.7,
        2.0,
    ):
        raise ValueError("verify W11 and RD part codes against the transient models")

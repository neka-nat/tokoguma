"""PWR1 Rev 0.5. Robot X = 150 − KiCad X, robot Y = KiCad Y − 100.

The board is rotated 180° relative to PDB1. The placement table uses robot
coordinates in mm and original top-view KiCad angles. tools/export_pwr1.py
checks the table and the separate hole definitions against the native files.
"""

import csv
from dataclasses import dataclass
from math import cos, radians, sin
from pathlib import Path

BOTTOM, THICKNESS = -40.0, 2.0
TOP = BOTTOM + THICKNESS
ORIGIN = (150, 100)
OUTLINE = ((-87, -53), (-84, -56), (84, -56), (87, -53), (87, 53), (84, 56), (-84, 56), (-87, 53))
MOUNTS = ((-78, -40), (-78, 40), (22, -40), (22, 40), (82, -51), (82, 51))
TEL_PINS = (1, 7, 8, 9, 10, 16)


@dataclass(frozen=True)
class Placement:
    ref: str
    side: str
    x: float
    y: float
    angle: float
    package: str
    nets: tuple[str, ...]

    def point(self, u, v):
        """Footprint plane, in front-view KiCad coordinates."""
        c, s = cos(radians(self.angle)), sin(radians(self.angle))
        return round(self.x - c * u - s * v, 5), round(self.y - s * u + c * v, 5)

    def pins(self):
        ids = TEL_PINS if self.ref == "U3" else range(1, len(self.nets) + 1)
        return dict(zip(ids, self.nets, strict=True))


def _layout():
    with Path(__file__).with_name("pwr1_layout.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            yield Placement(
                row["ref"], row["side"], float(row["x_mm"]), float(row["y_mm"]),
                float(row["rotation_deg"]), row["package"], tuple(row["nets"].split()),
            )


def _by_reference(placements):
    layout = {}
    for p in placements:
        if p.ref in layout or p.side not in ("F", "B"):
            raise ValueError(f"invalid or duplicate PWR1 reference {p.ref}")
        layout[p.ref] = p
    return layout


LAYOUT = _by_reference(_layout())


def _pattern(p):
    """Pin, local u, v, finished bore. Pin zero is non-plated."""
    ref = p.ref
    if p.package == "M3":
        yield 0, 0, 0, 3.4
    elif p.package == "LeadPair":
        yield 1, -4, 0, 3.2
        yield 2, 4, 0, 3.2
    elif ref == "J7":
        yield 0, -1.5, -3.4, 1.45
        yield 1, 0, 0, 1.7
        yield 2, 3.96, 0, 1.7
    elif ref in ("J8", "J9", "J10"):
        for i in p.pins():
            yield i, 2.5 * (i - 1), 0, 0.95
    elif ref == "J11":
        for i in p.pins():
            yield i, 2.54 * ((i - 1) % 2), 2.54 * ((i - 1) // 2), 1
    elif ref.startswith("K"):
        # HE-V datasheet p. 4, bottom view reflected about the X axis.
        # Poles 1-2 and 3-4 each have two legs per contact. Coil 5-6.
        yield 6, -20, 14.25, 2.1
        yield 5, 20, 14.25, 2.1
        for pin, mid in enumerate((-18.8, -6.6, 6.6, 18.8), 1):
            for sign in (-1, 1):
                yield pin, mid + sign * 2.2, -11.15, 2.1
    elif ref.startswith("RV"):
        yield 1, -2.5, -0.7, 1
        yield 2, 2.5, 0.7, 1
    elif p.package.startswith("CP_Radial"):
        yield 1, 0, 0, 1.2
        yield 2, 7.5, 0, 1.2
    elif ref == "U3":
        for i, u in zip(TEL_PINS, (-8.89, 6.35, 8.89, 8.89, 6.35, -8.89), strict=True):
            yield i, u, 5.08 if i < 9 else -5.08, 1
    elif ref in ("U10", "U12"):
        for i, (u, v) in enumerate(((0, 0), (0, 2.54), (7.62, 2.54), (7.62, 0)), 1):
            yield i, u, v, 0.8


def bores():
    """All physical holes other than vias, including duplicate relay tabs."""
    for p in LAYOUT.values():
        for pin, u, v, d in _pattern(p):
            yield p.ref, pin, *p.point(u, v), d


def leads():
    """Stable CAD member labels for each physical lead, including twin relay tabs."""
    pads = set()
    for ref, pin, x, y, d in bores():
        if pin:
            key = f"{ref}_{pin}"
            label = key + ("_b" if key in pads else "")
            if label in pads:
                raise ValueError(f"duplicate PWR1 lead {label}")
            pads.add(label)
            yield ref, label, x, y, d


def exit_point(n):
    """Centre of the pair or header. Z is where the routed bundle begins."""
    p = LAYOUT[f"J{n}"]
    if n <= 6:
        return p.x, p.y, TOP + 10
    u = 1.98 if n == 7 else 1.25 * (len(p.nets) - 1)
    return *p.point(u, 0), TOP + (22 if n == 7 else 20)


# Package gauges with board-side local offsets. Allow for the mated harness.
_GAUGES = {
    "SOIC-8": (6.2, 5.0, 1.8),
    "SOIC-14": (6.2, 8.8, 1.8),
    "TO-263-3": (15.7, 10.6, 5),
    "TO-252-3": (10.7, 6.7, 2.5),
    "TQFP-32": (9.2, 9.2, 1.6),
    "TSOT-23-6": (3.1, 3.1, 1.2),
    "SOT-23": (2.95, 3.1, 1.5),
    "SOT-23-5": (2.95, 3.1, 1.5),
    "C_0805_2012Metric": (2.1, 1.35, 1.5),
    "C_1210_3225Metric": (3.4, 2.7, 2.8),
    "R_0805_2012Metric": (2.1, 1.35, 0.9),
    "R_2010_5025Metric": (5.1, 2.6, 0.9),
    "LED_0805_2012Metric": (2.1, 1.4, 1.3),
    "R_2512_6332Metric": (6.8, 3.6, 1.0),
    "D_SOD-123F": (3.8, 1.9, 1.3),
    "D_SMB": (5.6, 3.95, 2.6),
    "NANO2_885": (10.86, 4.78, 4.8),
    "S07K17": (9, 3.6, 13),
    "WSLP3921": (10.25, 5.6, 1.5),
    "TEL10WI": (23.8, 13.7, 8),
}


def _gauge(p):
    """Centre offsets and maximum envelope. Includes plugs on J7 to J10."""
    if p.package == "DO-218AC_XFD11K":
        # Vishay 98838, p.4. Origin at body centre. Include lead 1 at +u.
        return 1.25, 0, 16.2, 10.5, 5.1
    if p.package == "TO-263-3_TabPin2":
        # KiCad's asymmetric reference spans u = -10.2 .. +6.45 at the courtyard.
        return -1.875, 0, *_GAUGES["TO-263-3"]
    if p.ref == "J7":
        return 1.98, 0, 10.0, 10.5, 17
    if p.ref in ("J8", "J9", "J10"):
        span = (len(p.nets) - 1) * 2.5
        return span / 2, 0, span + 5.2, 7, 14
    if p.ref == "J11":
        return 1.27, 2.54, 5.1, 7.65, 9
    if p.ref in ("U10", "U12"):
        return 3.81, 1.27, 8.6, 4.7, 5
    if p.ref in ("R76", "R98", "R99", "R100", "R101", "R102", "R103", "R104", "R105"):
        return 0, 0, 6.8, 3.6, 1.4  # CGS 3522, taller than the precharge resistors.
    key = p.package if p.package in _GAUGES else p.package.split("_")[0]
    return 0, 0, *_GAUGES[key]


def model():
    """THT legs and cable tails included. The 3D shapes are contact envelopes."""
    from build123d import Polygon, Pos, Rot, extrude

    from ..body import rounded
    from ..geom import COL, box, cut, cyl_z, group, named

    shell = extrude(Polygon(*OUTLINE, align=None), amount=THICKNESS, dir=(0, 0, 1))
    holes = [cyl_z(d, -1, 3, x, y) for _, _, x, y, d in bores()]
    parts = []
    for ref, label, x, y, d in leads():
        wire = LAYOUT[ref].package == "LeadPair"
        length = 3.3 if ref.startswith("K") else 2
        tail = cyl_z(d - 0.2, -length, THICKNESS + (4 if wire else 0), x, y)
        if wire:
            tail += cyl_z(6, 2, 2.07, x, y) - cyl_z(d, 1, 3, x, y)
        parts.append(named(tail, label, COL["brass"]))
    parts.insert(0, named(cut(shell, holes), "PWR1_FR4", COL["pcb"]))
    for p in LAYOUT.values():
        if p.package in ("LeadPair", "M3"):
            continue
        z = THICKNESS
        if p.ref.startswith("K"):
            block = rounded(p.x-25, p.x+25, p.y-20.5, p.y+20.5, z, z+39.4, 1.5)
            parts.append(named(block, p.ref, COL["pcb_black"]))
        elif p.package.startswith("CP_Radial"):
            pos = p.point(3.75, 0)
            parts.append(named(cyl_z(18, z, z+37, *pos), p.ref, COL["conn_black"]))
            parts.append(named(cyl_z(16, z+37, z+37.5, *pos), p.ref+"_vent", COL["steel"]))
        else:
            u, v, w, h, height = _gauge(p)
            a, b = (z, z+height) if p.side == "F" else (-height, 0)
            block = Pos(*p.point(u, v), 0) * Rot(0, 0, p.angle) * box(-w/2, w/2, -h/2, h/2, a, b)
            color = {"J": "motor_face", "F": "frame2", "C": "brass", "RV": "batt", "RS": "steel"}
            parts.append(named(block, p.ref, COL[color.get(p.ref.rstrip("0123456789"), "conn_black")]))
    return Pos(0, 0, BOTTOM) * group("PWR1", parts)

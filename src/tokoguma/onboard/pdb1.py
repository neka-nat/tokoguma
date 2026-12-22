"""PDB1 Rev 0.4. Common mechanical datums for KiCad, harness, fit sheet and assembly.

All coordinates below are mm in the robot frame, looking down from +Z. The
KiCad board centre is (150, 100) and KiCad +Y points towards robot -Y.
"""

BOTTOM, THICKNESS = 58.0, 1.6
TOP = BOTTOM + THICKNESS
POST = 32  # allow a 27 mm capacitor envelope and 5 mm vent space
SPREADER = TOP + POST
ORIGIN = (150, 100)
MOUNTS = ((-60, -76), (-60, 76), (60, -76), (60, 76))
LOGIC = tuple((x, y) for x in (-29, 29) for y in (26, 49))
PASSAGES = ((-21, -44), (21, -44))
# Local ears leave the rail screws accessible. No copper under the rails.
_CORNER = (
    (26, 60),
    (30, 64),
    (44, 78),
    (51, 78),
    (53, 80),
    (55, 82),
    (65, 82),
    (67, 80),
    (67, 64),
    (71, 60),
    (84, 54),
    (91.5, 54),
)
_HALF = _CORNER + tuple((x, -y) for x, y in reversed(_CORNER))
OUTLINE = _HALF + tuple((-x, -y) for x, y in _HALF)
LEGS = ("FL", "FR", "RR", "RL")  # PWR1 J3..J6
LEAD_DRILL = 3.2
TESTS = ((4, 26), (14, 26), (19.5, 6.5), (22.5, 4))  # BIAS, RTN, gate, reference
TIES = tuple((55.8, y) for y in (4.5, 11, 22.5, 29.5, 41, 47.5))


# Supply footprint coordinates use a local top-left origin, +Y down.
CTRL_WIDTH, CTRL_HEIGHT = 54, 46
CTRL_PITCH = 3.96
CTRL_BOSSES = ((3.1, 26.48), (44.1, 30.44))
CTRL_TESTS = ((6.5, 33.5), (6.5, 12.5), (34, 38), (46.1, 37.7))
CTRL_THT = {
    # U1 is the *single* output version. Drawing bottom view, reflected once.
    "U1": ((16.84, 25.54), (16.84, 20.46), (37.16, 33.16), (37.16, 23), (37.16, 12.84), (16.84, 12.84)),
    "J1": ((6.5, 24.98), (6.5, 21.02)),
    "J2": ((47.5, 28.94), (47.5, 24.98), (47.5, 21.02), (47.5, 17.06)),
}
CTRL_DRILL = {"U1": 1.6, "J1": 1.7, "J2": 1.7}
CTRL_C1 = (41.5, 39.75)


def control(x, y):
    """Map local supply footprints into the PDB1 frame."""
    return x - CTRL_WIDTH / 2, CTRL_HEIGHT / 2 - 9 - y


def channel(n, x, y):
    """Identical copper on each island. Rotate M3 and M4 by 180 degrees."""
    sign = (1, 1, -1, -1)[n - 1]
    return sign * (32 + x), sign * ((53 if n in (1, 3) else -1) - y)


def terminals(n):
    """Local coordinates of positive, negative or switched pads. Jn01 is the branch input."""
    feed, motor = (45, 7) if n in (1, 3) else (7, 45)
    return (((42, feed), (50, feed)), ((42, motor), (50, motor)), ((42, 26), (34, 26)))


def exit_point(n, index):
    (x, y), (xx, yy) = terminals(n)[index]
    return channel(n, (x + xx) / 2, (y + yy) / 2)


def reservoir(n):
    """C x06 pin 1 (+), pin 2 and R x12 centre. Pin 1 towards the leg."""
    sx, sy = (1 if n < 3 else -1), (1 if n in (1, 4) else -1)
    # The lead tails must also clear the printed ledge below the board.
    return (sx * 48.5, sy * 61.25), (sx * 41, sy * 61.25), (sx * 30, sy * 55)


def bores():
    """All non-via holes. Yield location, diameter and plating."""
    for x, y in MOUNTS + LOGIC:
        yield x, y, 3.4, False
    for x, y in PASSAGES:
        yield x, y, 13, False
    for xy in CTRL_BOSSES:
        yield *control(*xy), 1.45, False
    for xy in CTRL_TESTS:
        yield *control(*xy), 1, True
    for ref, points in CTRL_THT.items():
        for xy in points:
            yield *control(*xy), CTRL_DRILL[ref], True
    for n in range(1, 5):
        for xy in reservoir(n)[:2]:
            yield *xy, 1.2, True
        for xy in TIES:
            yield *channel(n, *xy), 3, False
        for pair in terminals(n):
            for xy in pair:
                yield *channel(n, *xy), LEAD_DRILL, True


# Footprint origin, KiCad rotation and envelope. D2PAK origin is the tab.
# Values are assembly gauges, not MCAD reproductions of the packages.
LANDS = {
    "Q01": (29, 14.5, 0, "D2PAK"),
    "D01": (23.3, 39, -90, "D2PAK"),
    "D02": (8, 26, 0, "SOD123F"),
    "U01": (10, 11.01, 180, "SOT23"),
    "U02": (14, 7, 0, "SOT23"),
    "U03": (4, 34, 0, "SOT23"),
    "R01": (12.35, 45, 180, "2512"),
    "R02": (12.35, 39, 0, "2512"),
    "R09": (6.7, 38, -90, "0805"),
    "R10": (4, 42, -90, "0805"),
    "R11": (9.45, 4.1, 180, "0805"),
    "C05": (8.2, 34, 0, "0805"),
    "R03": (14, 4.1, 180, "1206"),
    "R04": (4, 5.5, -90, "0805"),
    "R05": (4, 10, -90, "0805"),
    "R06": (4, 15, -90, "0805"),
    "R07": (14.35, 11.96, 0, "0805"),
    "R08": (15, 16, -90, "0805"),
    "C01": (7, 20, 0, "1210"),
    "C02": (9, 14.5, 0, "0805"),
    "C03": (6.65, 9, 90, "0805"),
    "C04": (33, 5, 180, "1210"),
}
SIZES = {
    "D2PAK": (16.9, 12.2, 5),
    "SOT23": (3.65, 3.15, 1.55),
    "SOD123F": (4, 1.8, 1.35),
    "0805": (2.9, 1.45, 1.45),
    "1206": (4.05, 1.8, 1.2),
    "1210": (4.1, 2.7, 3.2),
    "2010": (5.85, 2.65, 1.1),
    "2512": (6.8, 3.6, 1.4),
}


def branch_smd(n):
    """SMD references and placements shared by the CAD model and its selection index."""
    yield f"R{n}12", reservoir(n)[2], 180 if n < 3 else 0, "2010"
    for key, (x, y, angle, kind) in LANDS.items():
        yield f"{key[0]}{n}{key[1:]}", channel(n, x, y), angle + (180 if n > 2 else 0), kind


def model():
    from build123d import Polygon, Pos, Rot, extrude

    from ..geom import COL, box, cut, cyl_z, group, named

    raw = extrude(Polygon(*OUTLINE, align=None), amount=THICKNESS, dir=(0, 0, 1))
    holes = [cyl_z(d, -1, 3, x, y) for x, y, d, _ in bores()]
    pieces = [named(cut(raw, holes), "PDB1_FR4", COL["pcb_green"])]
    for ref, coords in CTRL_THT.items():
        for i, xy in enumerate(coords, 1):
            pins = cyl_z(1 if ref == "U1" else 1.14, -4 if ref == "U1" else -1.6, THICKNESS, *control(*xy))
            pieces.append(named(pins, f"{ref}_{i}", COL["brass"]))
        if ref != "U1":
            x, y = control(coords[0][0], 23)
            half = (len(coords) - 1) * CTRL_PITCH / 2 + 2.95
            pieces.append(
                named(
                    box(x - 5.25, x + 5.25, y - half, y + half, THICKNESS, 18.1),
                    ref + "_mated",
                    COL["motor_face"],
                )
            )
    pieces.append(named(box(-12.7, 12.7, -21.7, 3.7, THICKNESS, 11.5), "U1_THN30", COL["conn_black"]))

    def smd(ref, xy, angle, kind):
        width, depth, height = SIZES[kind]
        dx = -3.575 if kind == "D2PAK" else 0
        block = box(dx - width / 2, dx + width / 2, -depth / 2, depth / 2, THICKNESS, THICKNESS + height)
        color = "brass" if ref.startswith("C") else "conn_black"
        pieces.append(named(Pos(*xy, 0) * Rot(0, 0, angle) * block, ref, COL[color]))

    smd("C1", control(*CTRL_C1), 0, "1210")
    for n in range(1, 5):
        plus, minus, _ = reservoir(n)
        x, y = (plus[0] + minus[0]) / 2, plus[1]
        z = THICKNESS + 27  # Ø18 × 25 mm nominal can, include dimensional allowance
        pieces.append(named(cyl_z(18.5, THICKNESS, z - 0.5, x, y), f"C{n}06", COL["conn_black"]))
        pieces.append(named(cyl_z(16, z - 0.5, z, x, y), f"C{n}06_vent", COL["steel"]))
        for j, xy in enumerate((plus, minus), 1):
            pieces.append(named(cyl_z(0.8, -2, THICKNESS, *xy), f"C{n}06_{j}", COL["brass"]))
        for placement in branch_smd(n):
            smd(*placement)
        for i, pair in enumerate(terminals(n), 1):
            for pin, xy in enumerate(pair, 1):
                x, y = channel(n, *xy)
                tail = cyl_z(2.8, -2, THICKNESS + 3, x, y)
                land = cyl_z(6.0, THICKNESS, THICKNESS + 0.07, x, y) - cyl_z(LEAD_DRILL, 0, 2, x, y)
                pieces.append(named(tail + land, f"J{n}0{i}_{pin}", COL["brass"]))
    return Pos(0, 0, BOTTOM) * group("PDB1", pieces)

"""Bundle centrelines, not pinouts. End at strain reliefs or mating datums."""

from itertools import pairwise
from math import ceil, cos, dist, radians, sin

from .. import assembly as a
from .. import body, harness, motion, vendor
from ..harness import Route
from ..params import STAND_HEIGHT
from . import cassette, pdb1, pwr1, radiator
from .pdb1 import W13_LEAD_MM, W13_PINS, W13_TOL_MM

def w13_trunk():
    """Pair through H10. Stop the sweep just short of both terminal faces."""
    x, y = pdb1.PASSAGES[1]
    return [
        (20, -17, 63), (20, -22, 65), (15, -30, 68), (11, -35, 66),
        (x, y+1, 63.5), (x, y, 60), (x, y, 52), (9, -32, 43),
        (6, -30, 31), (4, -34, 24), (6, -38.5, 20.8), (14, -38.5, 20.8),
    ]


def w13_paths():
    """Estimate each free length up to both wire entries, before stripping."""
    from build123d import Pos

    x, y = pdb1.control(*pdb1.CTRL_SMD["J2"][:2])
    u, v, z = vendor.PD_INPUT
    for sign in (-1, 1):
        start = x + sign * 2, y - pdb1.SIZES["WAGO2060"][1]/2, pdb1.TOP + 2
        end = tuple((body.PI_BASE * Pos(u + sign * 2.54, v, z)).position)
        yield [start, *w13_trunk(), end]


def w13_lengths():
    """Check that the cut length covers both terminals and dressing allowance."""
    extra = FIXED["W13"][2]
    for n, (path, (pin, label)) in enumerate(zip(w13_paths(), W13_PINS, strict=True), 1):
        length = sum(dist(a, b) for a, b in pairwise(path))
        estimate = length + extra
        yield {
            "label": label,
            "J2": n,
            "PD1_KF301": pin,
            "path_mm": length,
            "extra_mm": extra,
            "with_extra_mm": estimate,
            "lead_min_mm": W13_LEAD_MM - W13_TOL_MM,
            "reference_margin_mm": W13_LEAD_MM - W13_TOL_MM - estimate,
        }


def branches(name, haa):
    trunk, w2, w3, can = harness.leg_routes(name, haa)
    sx, sy = motion.signs(name)
    yield from (trunk, w2, w3, can)
    m = harness.BRANCH[name][0]
    n = int(m[1])
    if name != pdb1.LEGS[n - 1]:
        raise ValueError("PDB1 branch sequence")
    # Stop at the lead dress above the through holes. No free Y joint.
    z = pdb1.TOP + 10
    end = [(96 * sx, 43 * sy, z), (*pdb1.exit_point(n, 1), z)]
    yield Route("W1P_" + name, [trunk.points[-1], *end], 6, "pwr")
    tap = {
        "FL": [(71, -44, -18), (83.5, -36, -11), (83.5, 30, -9), (94, 59, -8), (105, 49, -6)],
        "FR": [(37, -62, -17), (87, -62, -9), (105, -43, -6)],
        "RL": [(-48, -50, -7), (-53, -55, 0), (-65, -59, 1.5),
               (-76, -57, 1.5), (-83, -49, 0), (-83, -16, -5), (-83, 35, -5),
               (-91, 65, -10), (-105, 48, -6)],
        "RR": [(-18, -60, -16), (-89, -56.7, -7), (-104, -41, -6)],
    }
    x, y = body.FEEDS[n]
    # Turn towards the plug axis before the insulated solder cups.
    elbow = [(x, y + sy * 12 * (1 - sin(radians(a))), body.FEED_Z[0] - 5 - 12 * cos(radians(a)))
             for a in (0, 22.5, 45, 67.5, 90)]
    yield Route("feed_" + m, [pwr1.exit_point(n + 2), *tap[name], *elbow], 6, "pwr")
    yield Route(
        "feed_" + m + "_top",
        [
            (x, y, body.FEED_Z[2] + 6),
            (97 * sx, 11 * sy, z),
            (*pdb1.exit_point(n, 0), z),
        ],
        6,
        "pwr",
    )
    hot = "RD" + m[1]
    x, y = radiator.RETURNS[hot]
    h = radiator.HOT_Z
    yield Route(
        hot,
        [
            (*pdb1.exit_point(n, 2), z),
            (97 * sx, 27 * sy, z + 2),
            (x, y, h - 13),
            (x, y, h + 33),
            (96 * sx, y, h + 38),
            (70 * sx, y, h + 38),
        ],
        7,
        "pwr",
    )


def fixed():
    h = radiator.HOT_Z
    j = pdb1.TOP + 22
    yield from harness.auxiliary()
    # Quarter bend with R15 centreline. Leave a short termination at both ends.
    x0, y0, z0 = cassette.OUTLET
    radius = cassette.PLUG[0] - x0
    curve = [(x0 + radius * sin(radians(a)), y0 + radius * (1 - cos(radians(a))), z0)
             for a in (22.5, 45, 67.5, 90)]
    yield Route("W10_pack", [*curve, (cassette.PLUG[0], -31, z0)], 8, "pwr")
    yield Route(
        "W10_in",
        [
            (90, 31, -78),
            (86, 45, -75),
            (85, 51, -68),
            (88, 44, -60),
            (96, 34, -59),
            (*cassette.PASSAGE, -55),
            (*cassette.PASSAGE, -37),
            (96, 35, -29),
            (87, 39, -26),
            pwr1.exit_point(1),
        ],
        8,
        "pwr",
    )
    yield Route(
        "W11",
        [
            pwr1.exit_point(2),
            (-83, -24, -21),
            (-85, -53, -18),
            (-78, -66, -16),
            (-74, -69, 8),
            (-85, -64, 23),
            (-97, -49, 31),
            (-106, -38, 45),
            (-106, -38, 66),
            (-103, -47, 75),
            (-94, -59, 77),
            (-70, -53, 74), (-45, -44, 74), (-28, -54, 74),
            (0, -73, h - 19),
            (0, -73, h + 34),
            (0, -55, h + 38),
            (0, -33, h + 38),
        ],
        6,
        "pwr",
    )
    yield Route(
        "W12",
        [
            pwr1.exit_point(7),
            (9, 35, 4),
            (1, 20, 5.7),
            (0, -12, 5.7),
            (-12, -28, 5.8),
            (-15, -35, 5.5),
            (*body.DECK_GLANDS["W12"], 6),
            (*body.DECK_GLANDS["W12"], 17),
            (-13, -49, 36),
            (-13, -49, 46),
            (*pdb1.PASSAGES[0], 54),
            (*pdb1.PASSAGES[0], j),
            (-20.5, 7, j),
        ],
        4,
        "aux",
    )
    yield Route("W13", w13_trunk(), 4, "aux")
    # Use the +Y edge of the Ø13 passage to clear the USB-C overmould.
    x19, y19 = body.DECK_GLANDS["W19"]
    yield Route(
        "W19",
        [pwr1.exit_point(10), (x19 + 0.5, y19 + 3.25, -1), (x19 + 0.5, y19 + 3.25, 38), (-45, 40, 41),
         (-13, 27, 40), (10, -3, 43), (11, -13, 47), (15, -19, 54), (22, -25, 54.5)],
        4, "aux",
    )
    # Cable ends stop short of their mating gauges. Upper control tails and
    # sensor branch lengths include the local splice and opening allowance.
    # Route the two upper runs inboard (y=47) of the C106 / C406 cans.
    yield Route(
        "W16",
        [pwr1.exit_point(8), (-25, 59, -12), (-20, 62, -6), (10, 62, -4),
         (58, 69, -6), (77, 69, 7), (84, 62, 21), (96, 48, 32),
         (106, 38, 45), (106, 38, 66), (103, 47, 75), (92, 56, 77), (55, 47, 74), (21, 41, 74), (13, 20, 76),
         (*radiator.PASSAGES["W16"], 81), (*radiator.PASSAGES["W16"], h + 7),
         (19, 14, h + 9), (24, 17, h + 9)],
        5, "aux",
    )
    yield Route("W16_stop", [(24, 58, h+9), (15, 60, h+12), (3, 49, h+14), (0, 33, h+14)], 5, "aux")
    yield Route(
        "W18",
        [pwr1.exit_point(9), (-47, 64, -9), (-68, 70, 4), (-84, 62, 22), (-96, 48, 32),
         (-106, 38, 45), (-106, 38, 66), (-103, 47, 75), (-92, 56, 77), (-53, 47, 74), (-19, 43, 74),
         (-13, 22, 77), (*radiator.PASSAGES["W18"], 81),
         (*radiator.PASSAGES["W18"], h+7), (-19, 14, h+9), (-24, 17, h+9)],
        6, "aux",
    )
    # Break the two loop wires out below the spreader. Termination lengths
    # include the final reach to the sleeved pins and the harness split.
    for key, (_, _, pts) in TAILS.items():
        yield Route(key, [(x, y, radiator.SPREADER-3.4) for x, y in pts], 1.5, "aux")
    yield Route("W18_ntc", [(-8, 13, h+6), (-3, 17, h+5), (0, 21, h+4)], 2.5, "aux")
    yield Route("W18_reset", [(-24, 58, h+9), (-24, 65, h+17)], 3, "aux")
    yield Route("W18_start", [(-18, 58, h+9), (-11, 69, h+10), (13, 69, h+12), (24, 65, h+17)], 3, "aux")


def routes(pose):
    for name in a.LEGS:
        yield from branches(name, pose.leg(name)[0])
    yield from fixed()


# Drawing endpoints, including the unmodelled length at service connectors.
TAILS = {
    "TS_A": ("splice.T", "TS1.A", [(-7, 11), (2, 16), (67.46, 14)]),
    "TS_B": ("TS1.B", "TS2.A", [(72.54, 14), (72.54, -14)]),
    "TS_C": ("TS2.B", "TS5.A", [(67.46, -14), (2.54, -14)]),
    "TS_D": ("TS5.B", "TS3.A", [(-2.54, -14), (-67.46, -14)]),
    "TS_E": ("TS3.B", "TS4.A", [(-72.54, -14), (-72.54, 14)]),
    "TS_F": ("TS4.B", "splice.0", [(-67.46, 14), (-19, 14)]),
}
FIXED = {
    **{key: (a, b, 35) for key, (a, b, _) in TAILS.items()},
    "W10_pack": ("Pack + integral protection", "PP-FP pack", 65),
    "W10_in": ("PP-FP machine", "PWR1 J1", 65),
    "W11": ("PWR1 J2", "W11 lugs", 120),
    "W12": ("PWR1 J7", "PDB1 J1", 55),
    "W13": ("PDB1 J2", "PD1 KF301", 45),
    # W14 length excludes plugs. Allow the final spans to both mouldings.
    "W14_USB": ("Pi USB-A", "Hub USB-C", 9),
    "W16": ("PWR1 J8", "SM4", 85),
    "W16_stop": ("SM4", "A165E 2NC", 95),
    "W17_IMU": ("Pi I2C", "IMU", 45),  # Includes the fan-out to Pi 1, 3, 5 and 25.
    "W18": ("PWR1 J9", "SM3 + NTC + TS", 85),
    "W18_ntc": ("NTC split", "103JT-025", 35),
    "W18_reset": ("SM3", "RESET NO", 90),
    "W18_start": ("SM3", "START NO", 90),
    "W19": ("Pi 16/14/17/18", "PWR1 J10", 55),
}


def endpoints():
    """Segments in terminal-table order. The polyline can run either way."""
    for name, (m, can) in harness.BRANCH.items():
        split, node = f"split_{name}", f"PDB1 J{m[1]}0"
        yield f"W1_{name}", (split, name + "_HAA_A", 18)
        yield f"W1P_{name}", (node + "2", split, 40)
        yield f"W1C_{name}", (can, split, 25)
        yield f"W2_{name}", (name + "_HAA_B", name + "_HFE_B", 26)
        yield f"W3_{name}", (name + "_HFE_A", name + "_KFE_A", 26)
        yield f"feed_{m}", ("PWR1 J" + str(int(m[1]) + 2), f"XT{m[1]} F", 55)
        yield f"feed_{m}_top", (f"XT{m[1]} M", node + "1", 65)
        yield "RD" + m[1], (node + "3", "RD" + m[1] + " lugs", 120)
    yield from FIXED.items()


# Conductor gauges for the first harness drawing. "USB" is a finished lead.
# A W1 pair goes straight on to its tail. The split is a change of sheath.
def conductors(key):
    kind = key.split("_")[0]
    if kind == "W10":
        return (12, 12)
    if kind in {"W1", "W2", "W3"}:
        return (16, 16, 24, 24)
    if kind.startswith("RD"):
        return (14, 14)
    if kind in {"feed", "W11", "W1P"}:
        return (16, 16)
    if kind == "W12":
        return (22, 22)
    if kind == "W13":
        return (20, 20)
    if kind == "W14":
        return ()
    if kind in {"W16", "W17", "W19"}:
        return (24,) * 4
    if key == "W18":
        return (24,) * 7
    if kind == "TS":
        return (24,)
    if kind in {"W18", "W1C"}:
        return (24, 24)
    raise KeyError(key)


def stock():
    lengths = {}
    for angle in range(motion.HAA[0], motion.HAA[1] + 1):
        for r in routes(a.Pose.stand(STAND_HEIGHT, angle)):
            lengths.setdefault(r.name, []).append(r.length())
    names = dict(endpoints())
    if names.keys() != lengths.keys():
        raise ValueError("wiring table drift")
    for key, (start, end, tail) in names.items():
        samples = lengths[key]
        if key == "W13":
            if any(row["reference_margin_mm"] < 0 for row in w13_lengths()):
                raise ValueError("W13: review lead length against the longest pin path")
            stock_mm = W13_LEAD_MM
        else:
            stock_mm = 5 * ceil((max(samples) + tail) / 5)
        yield {
            "route": key,
            "from": start,
            "to": end,
            "awg_per_wire": " ".join(map(str, conductors(key))) or "USB",
            "min_mm": min(samples),
            "max_mm": max(samples),
            "extra_mm": tail,
            "stock_mm": stock_mm,
        }


def terminations():
    """Point-to-point schedule. No guess at the vendor XT30 or hub pin numbers."""
    drawing = {}

    def add(route, a, b, signals):
        pairs = list(zip(a.split(), b.split(), signals.split(), strict=True))
        if route in drawing or len(pairs) != len(conductors(route)):
            raise ValueError(route)
        drawing[route] = pairs

    add("W10_pack", "PACK.+ PACK.-", "FP-A.red FP-A.black", "PACK GND")
    add("W10_in", "FP-B.red FP-B.black", "J1.1 J1.2", "PACK GND")
    add("W11", "J2.1 J2.2", "W11.A W11.B", "PRE BUS")
    add("W12", "J7.1 J7.2", "PDB1.J1.1 PDB1.J1.2", "FCTRL GND")
    add("W13", "PDB1.J2.1 PDB1.J2.2", "PD1.+ PD1.-", "PD_12V PD_RTN")
    add("W16", "J8.1 J8.2 J8.3 J8.4", "SM4.1 SM4.2 SM4.3 SM4.4", "AUX12 NC_A AUX12 NC_B")
    add("W16_stop", "SM4.1 SM4.2 SM4.3 SM4.4", "STOP.A1 STOP.A2 STOP.B1 STOP.B2", "AUX12 NC_A AUX12 NC_B")
    add("W17_IMU", "Pi.1 Pi.25 Pi.3 Pi.5", "IMU.VIN IMU.GND IMU.SDA IMU.SCL", "3V3 0V SDA SCL")
    add("W18", "J9.1 J9.2 J9.3 J9.4 J9.5 J9.6 J9.7", "SM3.1 SM3.2 SM3.3 splice.H splice.R splice.T splice.0",
        "GND ARM_N START_N HOT GND TH_LOOP GND")
    for key, (first, second, _) in TAILS.items():
        add(key, first, second, {"TS_A": "TH_LOOP", "TS_F": "GND"}.get(key, key))
    add("W18_ntc", "splice.H splice.R", "NTC.A NTC.B", "HOT GND")
    # The SM3.1 pigtail is part of W18_reset wire 1. Tap C after the single crimp.
    add("W18_reset", "SM3.1~splice.C SM3.2", "RESET.COM RESET.NO", "GND ARM_N")
    add("W18_start", "splice.C SM3.3", "START.COM START.NO", "GND START_N")
    add("W19", "Pi.16 Pi.14 Pi.17 Pi.18", "J10.1 J10.2 J10.5 J10.6", "PI_HB PI_GND PI_3V3 PI_RDY")

    def pins(prefix, suffixes):
        return " ".join(prefix + "." + s for s in suffixes.split())

    for leg_name, (branch, port) in harness.BRANCH.items():
        n = int(branch[1:])
        leg_id = leg_name + "."
        end = f"PDB1.J{n}0"
        signal = f"L{n} GND"
        via = leg_id + "split"
        lines = "+ - H L"
        add("feed_" + branch, pins(f"J{n+2}", "1 2"), pins(f"XT{n}_F", "+ -"), signal)
        add("feed_" + branch + "_top", pins(f"XT{n}_M", "+ -"), pins(end + "1", "1 2"), signal)
        add("RD" + str(n), pins(end + "3", "1 2"), pins("RD" + str(n), "A B"), f"L{n} SW{n}")
        add("W1P_" + leg_name, pins(end + "2", "1 2"), pins(via, "+ -"), signal)
        add("W1C_" + leg_name, pins(port, "H L"), pins(via, "H L"), "CAN_H CAN_L")
        for part, start, finish in [
            ("W1", via, leg_id + "HAA_A"),
            ("W2", leg_id + "HAA_B", leg_id + "HFE_B"),
            ("W3", leg_id + "HFE_A", leg_id + "KFE_A"),
        ]:
            add(part + "_" + leg_name, pins(start, lines), pins(finish, lines), signal + " CAN_H CAN_L")

    for route, _ in endpoints():
        if route == "W14_USB":
            yield dict(route=route, wire=1, awg="USB", signal="USB2", source="Pi.A", dest="Hub.C")
            continue
        for j, (awg, (source, dest, net)) in enumerate(zip(conductors(route), drawing.pop(route), strict=True), 1):
            for pin in (source, dest):
                if pin.startswith("J"):
                    ref, num = pin.split(".")
                    if pwr1.LAYOUT[ref].pins()[int(num)] != net:
                        raise ValueError(f"PWR1 {pin}: expected {net}")
            yield dict(route=route, wire=j, awg=awg, signal=net, source=source, dest=dest)
    if drawing:
        raise ValueError(drawing.keys())

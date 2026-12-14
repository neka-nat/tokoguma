"""One common printed shell. Install the second copy rotated 180° about Z."""

from functools import cache
from build123d import Pos, RectangleRounded, Polygon
from . import interfaces
from .body import DECK_X, DECK_Z, SIGNS
from .geom import box, cut, fuse, cyl_x, cyl_y, cyl_z, prism_xy, prism_xz, prism_yz
from .onboard import pwr1, cassette
from .params import P

B = P.body
FLOOR_HOLES = sorted({(x * s, y * s) for x, y in pwr1.MOUNTS for s in SIGNS if x * s > 0})


def slot_xz(x, z, w, h, lo, hi, r=2):
    return prism_xz(Pos(x, z) * RectangleRounded(w, h, min(r, w * 0.495, h * 0.495)), lo, hi)


def section_yz(x1, x2, pts):
    return prism_yz(Polygon(*pts, align=None), x1, x2)


def section_xz(y1, y2, pts):
    return prism_xz(Polygon(*pts, align=None), y1, y2)


def section_xy(z1, z2, pts):
    return prism_xy(Polygon(*pts, align=None), z1, z2)


def cut_all(m, tools):
    for i in range(0, len(tools), 18):
        m = cut(m, tools[i : i + 18])
    return m


@cache
def hip_wall():
    # Common diaphragm between the two RS02 M01 pockets.
    solid = [
        box(B.x_in, B.length / 2, -84, 84, B.z_bot, B.z_rim),
        box(123, 126, -40, 40, 54, 86),
        box(110, 118, -74, 74, -3, 3),
    ]
    holes = []
    for s in SIGNS:
        y = B.hip_y * s
        solid.extend(
            [
                box(121, 126, 76 * s, 84 * s, 54, 86),
                cyl_x(B.seat_pad_d, B.x_in - B.seat_pad_t, B.x_in, y, 0),
                box(110, 118, y - 6, y + 6, -45, 32),
            ]
        )
        holes.extend(
            [
                box(106, 127, y - 6, y + 6, 44, 55),
                cyl_x(B.cable_notch_w, 106, 127, y, B.cable_notch_z),
                interfaces.haa_frame(s) * interfaces.seat_pocket(interfaces.BACK + 11),
            ]
        )
    for u in range(-32, 33, 8):
        holes.append(prism_yz(Pos(u, 70) * RectangleRounded(4, 22, 1.95), 120, 127))
    for z0, z1 in [(-33, -9), (9, 45)]:
        holes.append(prism_yz(Pos(0, (z0 + z1) / 2) * RectangleRounded(32, z1 - z0, 5), 117, 121.5))
    return cut_all(fuse(solid), holes)


def side(s):
    # Continuous folded profile. The lower edge is drawn inboard for the shin.
    pts = [
        (75, -49),
        (77, -49),
        (80.5, -43),
        (80.5, 27),
        (79.3, 30),
        (79.3, 63),
        (80.5, 67),
        (80.5, B.z_screen),
        (77.8, B.z_screen),
        (77.8, -46.7),
        (75, -46.7),
    ]
    return section_yz(B.seam / 2, 123, [(s * y, z) for y, z in pts])


def deck_support(s):
    # Inclined approach to the M3 seat. Nothing hangs over the 112 mm-wide PWR1.
    pts = [(DECK_X - 6, 57), (DECK_X + 6, 57), (DECK_X + 26, 77), (DECK_X + 26, 78), (DECK_X - 6, 78)]
    return section_xy(18.5, 24.2, [(x, y * s) for x, y in pts])


def strap_bank():
    # The belt pulls through two closed loops under the floor, away from the PCB.
    base = []
    holes = []
    for s in SIGNS:
        base += [
            section_xz(31 * s, 51 * s, [(26, -48), (65, -48), (55, -57.5), (26, -57.5)]),
            section_xz(14 * s, 25 * s, [(11, -49), (74, -49), (64, -58), (11, -58)]),
            section_xz(2 * s, 27 * s, [(76.8, -49), (97, -49), (82, -64), (76.8, -64)]),
            section_xz(62 * s, 68 * s, [(6, -49), (30, -49), (14, -65), (6, -65)]),
            section_xz(62 * s, 68 * s, [(54, -49), (81, -49), (65, -65), (54, -65)]),
        ]
        holes.append(slot_xz(42, -52.85, 22, 2.7, 12 * s, 54 * s, 0.7))
    return base, holes


def add_joint(half):
    # One lap top and bottom per side. The same printed part rotates 180 around Z.
    # Two 3 mm layers close together over a 20-series M5 slot nut. The
    # shoulders are relieved 0.5 along X, >0.3 transverse; shear planes stay flat.
    holes = []
    lands = []
    for s in SIGNS:
        half = half - box(-12, 9.5, 57.5 * s, 82 * s, -54, -45.85)
        for z, st in ((B.upper_z + B.profile / 2, 1), (B.z_floor, -1)):
            first = 61 if st == 1 else 58
            lands.append(box(9.5, 25, first * s, (79 if st == 1 else 77.4) * s, z, z + 2 * B.lap_t * st))
            if st == 1:
                lands.append(
                    section_xy(
                        53,
                        59,
                        [
                            (24, 61 * s),
                            (25, 61 * s),
                            (42, 78 * s),
                            (42, 78.7 * s),
                            (24, 78.7 * s),
                        ],
                    )
                )
            # On the left front the tongue is closest to the rail.
            at = 0 if s == 1 else B.lap_t
            lands.append(box(-9, 11, (first + 0.45) * s, 76.6 * s, z + at * st, z + (at + B.lap_t) * st))
            holes.append(cyl_z(5.6, z - 7, z + 7, 0, s * B.rail_y))
        # A top-side guide locates the profile without an undercut. 0.45 per side.
        lands.append(
            box(10, 24, (B.rail_y - B.guide_width / 2) * s, (B.rail_y + B.guide_width / 2) * s, 50.6, 53.5)
        )
        lands.append(
            box(10, 24, (B.rail_y - B.guide_width / 2) * s, (B.rail_y + B.guide_width / 2) * s, -46.5, -43.6)
        )
    return cut(fuse([half, *lands]), holes)


@cache
def body_half():
    """Installed front half, including half the floor and both side walls."""
    # Allow a 0.7 mm non-bearing seam. Load crosses the lap fasteners and uncut rails.
    raw = [hip_wall().moved(Pos()), box(B.seam / 2, B.x_in + 1, -76.5, 76.5, B.z_bot, B.z_floor)]
    holes = []
    base, passages = strap_bank()
    raw += base
    holes += passages
    for x, y in FLOOR_HOLES:
        holes.append(cyl_z(3.4, -52, -44, x, y))
    holes.append(cyl_z(14, -52, -44, *cassette.PASSAGE))
    for s in SIGNS:
        wall = side(s)
        wall = wall - box(42, 78, 71 * s, 80.51 * s, 57, 87)
        raw += [wall, deck_support(s)]
        # Integrated PDB1 ledge. Only the M3 insert and the insulating washer remain.
        pad = section_xy(
            53.45,
            57,
            [
                (50, 69 * s),
                (52, 71 * s),
                (52, 81.5 * s),
                (68, 81.5 * s),
                (68, 70 * s),
                (73, 65 * s),
                (73, 63 * s),
                (50, 63 * s),
            ],
        )
        raw += [pad, box(51, 72, 73 * s, 79 * s, 53.6, 57)]
        # The lip stands clear of the PDB ear even on vertical removal.
        raw.append(section_xy(53.45, 57, [(71, 63 * s), (73, 63 * s), (89, 79 * s), (71, 79 * s)]))
        raw.append(
            section_xy(
                60,
                86,
                [
                    (40, 77.8 * s),
                    (42, 77.8 * s),
                    (49, 83 * s),
                    (71, 83 * s),
                    (78, 77.8 * s),
                    (80, 77.8 * s),
                    (80, 80.5 * s),
                    (78, 80.5 * s),
                    (71, B.width / 2 * s),
                    (49, B.width / 2 * s),
                    (42, 80.5 * s),
                    (40, 80.5 * s),
                ],
            )
        )
        holes += [
            cyl_z(4, 49.4, 58, 60, 76 * s),
            slot_xz(60, 58.5, 22, 3, 67 * s, 82 * s, 1),
        ]
        # M3 horizontal deck screw. Keep the access path below USB.
        holes += [
            cyl_y(3.6, 52 * s, 83 * s, DECK_X, DECK_Z),
            cyl_y(7, 75.5 * s, 85 * s, DECK_X, DECK_Z),
        ]
        # Slots run in the print direction so the ceilings only span 4 to 5 mm.
        for i, z in enumerate((-17, -9, -1, 7, 15)):
            for x, w in ((17.5, 24), (59.5, 29), (97.5, 29)):
                holes.append(slot_xz(x, z, w - (2 if i in (0, 4) else 0), 4.6, 74 * s, 84 * s, 2.25))
        for x in (22, 98):
            for z in (64, 71.5, 79):
                holes.append(slot_xz(x, z, 31, 4.4, 74 * s, 84 * s, 2.15))
        for z in (B.lower_z, B.upper_z):
            y = s * B.rail_y
            holes.extend([cyl_x(5.6, 117, 128, y, z), cyl_x(12.6, 122, 127, y, z)])
    # Two tie eyes for the XT30 plugs, clear of the vertical extraction path.
    for sy in SIGNS:
        raw.append(box(111.5, 123, 3.75 * sy, 12.75 * sy, 12, 28))
        holes.append(slot_xz(116.5, 20.5, 4, 4.2, 0, 17 * sy, 0.7))
        holes.append(
            section_yz(
                117,
                127,
                [(76.5 * sy, -51), (90 * sy, -51), (90 * sy, -17), (84 * sy, -17)],
            )
        )
    # Consolidate before openings to avoid slivers at the intersections of webs.
    half = fuse(raw)
    half = cut_all(half, holes)
    half = add_joint(half)
    return half

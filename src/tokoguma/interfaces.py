"""Positive drive at HAA and HFE. All turning hardware is in the output frame.

Threaded holes in custom part STEP files are drawn at nominal major diameter.
See the tap and fit schedule before any CAM. These are review solids.
"""

from functools import cache

from build123d import Pos, Rot

from . import parts_leg as pl
from .geom import COL, box, cut, cyl_y, disc, fuse, hull, named, pol, prism_xz
from .params import P

lg, m = P.leg, P.m
FACE = lg.y_min_flange + m.out_h  # 45.5
BACK = FACE + lg.hub_under_head  # 55.7
HAA_FACE = P.body.length / 2 + lg.bulkhead_boss_h  # 131
KEY_GAP = 0.05  # finished clearance per side. Match actual parts using J03.
PIN_DEPTH = 5.4  # flat bottom
PIN_LENGTH = 10.0
PIN_PROJECTION = 5.0  # exposed from the rotor after fitting, not driven to bottom
# M02, Tokosha SSS button. Model the maximum head envelope, see docs/main/parts.md.
KFE_LENGTH = 14
KFE_HEAD = (7.5, 2.6 + 0.15)
KFE_STACK = 8.2  # 5.0 mm into RS02 with 0.8 washer, 2.8 mm web over dowels
RETAIN = [pol(20, 45 + i * 90) for i in range(4)]
SCREWS = [pol(m.out_pcd / 2, -90 + m.out_hole_phase + i * 60) for i in range(6)]
PINS = [pol(m.out_pcd / 2, -90 + m.out_pin_phase + i * 120) for i in range(3)]


def key(y0, y1, clearance=0):
    a = 20.5 + clearance
    return cyl_y(46 + 2 * clearance, y0, y1) & box(-a, a, y0 - 1, y1 + 1, -24, 24)


def pattern(face, far, *, crank=False):
    """PCD24 viewed from the moving link. All pin bores start on the rotor side."""
    lo, hi = sorted((face, far))
    direction = -1 if crank else 1
    yield cyl_y(10, lo - 1, hi + 1)
    for x, z in SCREWS:
        yield cyl_y(P.f.snug_m4, lo - 1, hi + 1, x, z)
        if crank:
            yield cyl_y(lg.cbore_d, lo - 1, face - KFE_STACK, x, z)
    for x, z in PINS:
        yield cyl_y(m.out_pin_d, face - direction, face + direction * PIN_DEPTH, x, z)


@cache
def shoe():
    """M01. Same two-flat aluminium shoe on both joints."""
    raw = cyl_y(lg.hub_boss_d, FACE, lg.thigh_y0) + key(lg.thigh_y0, BACK)
    return cut(
        raw,
        [
            *pattern(FACE, BACK),
            *(cyl_y(3, lg.thigh_y0 - 1, BACK + 1, x, z) for x, z in RETAIN),
        ],
    )


def seat_pocket(y_end):
    return fuse(
        [
            key(FACE - 1, BACK, KEY_GAP),
            cyl_y(33.4, BACK, y_end + 1),
            *(cyl_y(3.4, BACK - 1, y_end + 1, x, z) for x, z in RETAIN),
        ]
    )


@cache
def thigh():
    # Ø54 thrust face with a 5 mm PA retaining web.
    # Flats for the PHS6 collar. 24 - (20.5 + 0.05) = 3.45 wall.
    pad = cyl_y(54, lg.thigh_y0, BACK + 5) & box(-24, 24, 48, 61, -28, 28)
    return cut(
        pl.thigh_blank() + pad,
        [
            seat_pocket(lg.y_thigh1),
            *(cyl_y(7, BACK + 5, lg.y_thigh1 + 1, x, z) for x, z in RETAIN),
        ],
    )


def haa_frame(side):
    """Map a shoe in HFE coordinates to the front bulkhead. Rear = Rz(180)."""
    return Pos(HAA_FACE, side * P.body.hip_y, 0) * Rot(0, 0, 90) * Rot(0, 180, 0) * Pos(0, -FACE, 0)


@cache
def crank():
    """M02. One-piece machined crank, r40. Tapped rather than a thin nut."""
    ya, yb = lg.crank_y0, lg.y_crank1
    face = lg.y_mout_flange - m.out_h
    profile = hull(disc(lg.hub_top_r), disc(9, 0, -lg.crank_r))
    blank = prism_xz(profile, ya, yb) + cyl_y(lg.hub_boss_d, yb, face)
    return cut(
        blank,
        [
            *pattern(face, ya, crank=True),
            cyl_y(5, ya - 1, yb + 1, 0, -lg.crank_r),
        ],
    )


@cache
def output_set(is_crank=False):
    """Exposed screws, washers and dowels only. No thread/rotor engagement solid."""
    origin = lg.y_mout_flange - m.out_h if is_crank else FACE
    sign = -1 if is_crank else 1
    stack = KFE_STACK if is_crank else lg.hub_under_head
    diameter, height = KFE_HEAD if is_crank else P.f.shcs_m4
    washer_d, washer_t = P.f.washer_m4

    def cylinder(d, a, b, x, z):
        return cyl_y(d, origin + sign * a, origin + sign * b, x, z)

    heads = []
    for x, z in SCREWS:
        heads.extend(
            [
                cylinder(4, 0, stack, x, z),
                cylinder(washer_d, stack, stack + washer_t, x, z),
                cylinder(diameter, stack + washer_t, stack + washer_t + height, x, z),
            ]
        )
    pins = [cylinder(m.out_pin_d, 0, PIN_PROJECTION, x, z) for x, z in PINS]
    return named(fuse(heads + pins), "M4_heads_dowels", COL["steel"])


@cache
def retainers(haa=False):
    # 5.0 (HFE) or 10.8 (HAA) PA, 0.5 washer, 10 or 16 mm M3.
    y = BACK + (10.8 if haa else 5)
    length = 16 if haa else 10
    pieces = []
    for x, z in RETAIN:
        pieces.extend(
            [
                cyl_y(3, y + 0.5 - length, y, x, z),
                cyl_y(6, y, y + 0.5, x, z),
                cyl_y(5.5, y + 0.5, y + 3.5, x, z),
            ]
        )
    return named(fuse(pieces), "M3_retaining_set", COL["steel"])


def haa_components(side):
    at = haa_frame(side)
    return {
        "HAA_shoe": named(at * shoe(), "HAA_M01", COL["motor_face"]),
        "HAA_M4": at * output_set(),
        "HAA_M3": at * retainers(True),
    }


def machining():
    """Hole schedule in each part STEP frame. Major tap diameters are not drills."""

    def row(part, kind, point, y0, y1, spec):
        return {
            "part": part,
            "feature": kind,
            "x_mm": point[0],
            "z_mm": point[1],
            "from_y_mm": y0,
            "to_y_mm": y1,
            "depth_mm": abs(y1 - y0),
            "finish": spec,
        }

    for part, y0, y1, sign in (
        ("M01", FACE, BACK, 1),
        ("M02", lg.y_mout_flange - m.out_h, lg.crank_y0, -1),
    ):
        yield row(part, "centre", (0, 0), y0, y1, "Ø10 通し")
        for point in SCREWS:
            yield row(part, "output", point, y0, y1, f"Ø{P.f.snug_m4:g} 通し")
            if part == "M02":
                yield row(
                    part, "head", point, y1, y0 - KFE_STACK, f"Ø{lg.cbore_d:g} 平座ぐり SSS M4×{KFE_LENGTH}"
                )
        for point in PINS:
            yield row(
                part, "dowel", point, y0, y0 + sign * PIN_DEPTH, f"Ø{m.out_pin_d:g} 平底・はめ合い要選定"
            )
    for point in RETAIN:
        yield row("M01", "retainer", point, BACK, lg.thigh_y0, "M3×0.5 通しタップ")
    yield row("M02", "rod", (0, -lg.crank_r), lg.crank_y0, lg.y_crank1, "M5×0.8 通しタップ")
    yield row("M03", "rod", (0, 0), 68.1, 77, "M5×0.8 通しタップ")

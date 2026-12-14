"""Knee and foot linkage. Lengths in millimetres, before right and rear transforms."""

from functools import cache

from build123d import Pos, Rot, Sphere, fillet

from . import parts_leg as pl
from .geom import (
    COL,
    TO_X,
    TO_Y,
    cut,
    cyl_x,
    cyl_y,
    cyl_z,
    fuse,
    group,
    hexagon,
    named,
)
from .params import P

lg = P.leg
FOOT_RADIUS = 10.0  # hemispherical fit to the catalogue envelope, not measured
FOOT_HEIGHT = 20.0
FOOT_SHIM = 3.0
SEAT_Z = -lg.l_shank + FOOT_HEIGHT - FOOT_RADIUS + FOOT_SHIM


def _edge_at(model, point):
    hits = [e for e in model.edges() if (e.center() - point).length < 0.01]
    if len(hits) != 1:
        raise ValueError(f"recheck fillet at {point}")
    return hits[0]


@cache
def shank():
    raw = pl.shank_blank(SEAT_Z)
    raw = fillet([_edge_at(raw, p) for p in [(-7.5, 48, -27.5), (-7.5, 68, -27.5)]], radius=2)
    return fillet([_edge_at(raw, (12, 72.5, 12.042))], radius=3)


@cache
def bush():
    # Flange on the outside, 0.1 mm nominal crush allowance on the PA.
    raw = cyl_y(10, 68.1, 74) + Pos(0, 74, 0) * TO_Y * hexagon(14, 3)
    return raw - cyl_y(5, 67, 78)


@cache
def foot():
    r = FOOT_RADIUS
    z = SEAT_Z - FOOT_SHIM
    centre = -lg.l_shank
    ball = Pos(0, 0, centre) * Sphere(r)
    rubber = ball + cyl_z(2 * r, centre, z)
    shim = cyl_z(20, z, SEAT_Z) - cyl_z(6.4, z - 1, SEAT_Z + 1)
    stud = cyl_z(6, z, z + 15)
    insert = cyl_z(8, SEAT_Z, SEAT_Z + 12.7) - cyl_z(6, SEAT_Z - 1, SEAT_Z + 13)
    return group(
        "RE4008A5_trial",
        [
            named(rubber, "R10_assumed", COL["rubber"]),
            named(shim, "seat_3mm", COL["motor_face"]),
            named(stud, "M6x15", COL["steel"]),
            named(insert, "M6_insert_nominal", COL["brass"]),
        ],
    )


@cache
def rod():
    # THK PHS6 feature envelopes including D2 and full-size jam nuts.
    # Conservatively cover the wrench flats with the Ø13 end cylinder.
    eye = fuse([cyl_y(18, -3.375, 3.375), cyl_y(12.7, -4.5, 4.5), cyl_x(10, 7, 25), cyl_x(13, 25, 30)])
    eye = cut(eye, [cyl_y(6, -6, 6), cyl_x(6, 16, 31)])
    nut = Pos(30, 0, 0) * TO_X * hexagon(10, 5) - cyl_x(6, 29, 36)
    length = lg.l_thigh
    other = Pos(length, 0, 0) * Rot(0, 0, 180)
    return group(
        "PHS6_pair",
        [
            named(eye, "PHS6_A", COL["rotor"]),
            named(other * eye, "PHS6_B", COL["rotor"]),
            named(nut, "jam_A", COL["steel"]),
            named(other * nut, "jam_B", COL["steel"]),
            named(cyl_x(6, 20, length - 20), "stud", COL["steel"]),
        ],
    )


@cache
def shoulder():
    """SBSM-M5-6-10. The shoulder crosses the ball, the thread is out of it."""
    face = lg.y_rod - 4.5
    return named(
        fuse([cyl_y(10, face - 4.5, face), cyl_y(6, face, face + 10), cyl_y(5, face + 10, face + 19.5)]),
        "SBSM_M5_6_10",
        COL["steel"],
    )


def ring(outer, inner, a, b):
    return named(cyl_y(outer, a, b) - cyl_y(inner, a - 1, b + 1), "ring", COL["steel"])


@cache
def rod_spacer():
    return ring(12, 6.4, lg.y_rod + 4.5, lg.crank_y0)


@cache
def knee_stack():
    """From the inboard cheek to the nut. Do not clamp the 608 shields."""
    lock = Pos(0, 78.6, 0) * TO_Y * hexagon(13, 8) - cyl_y(8, 78, 87)
    return {
        "shim_inner": ring(12, 8, 48, 48.5),
        "collar": ring(12, 8, 55.5, 59.5),
        "shim_outer_05": ring(12, 8, 66.5, 67),
        "shim_outer_10": ring(12, 8, 67, 68),
        "nut_washer": ring(16, 8.4, 77, 78.6),
        "knee_nut": named(lock, "M8_lock", COL["steel"]),
    }

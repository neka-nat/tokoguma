"""Cable envelopes and routing datums for the four motor chains and deck."""

from dataclasses import dataclass
from itertools import pairwise
from math import dist

from build123d import Cylinder, Location, Plane, Pos, Sphere, Vector, Wire

from . import assembly as a
from . import body
from . import vendor as v
from .geom import COL, CZ, named
from .params import P

BRANCH = {"FL": ("M1", "CAN5"), "FR": ("M2", "CAN1"), "RL": ("M4", "CAN4"), "RR": ("M3", "CAN2")}
COLKEY = {"pwr": "cable_pwr", "can": "cable_can", "usb": "cable_usb", "aux": "cable_aux"}


def tube(pts: list, d: float):
    parts = []
    for p, q in pairwise(pts):
        L = dist(p, q)
        if L < 1e-6:
            continue
        loc = Location(Plane(origin=Vector(*p), z_dir=Vector(q[0] - p[0], q[1] - p[1], q[2] - p[2])))
        parts.append(loc * Cylinder(d / 2, L, align=CZ))
    for p in pts[1:-1]:
        parts.append(Pos(*p) * Sphere(d / 2))
    out = parts[0]
    if len(parts) > 1:
        out = out + parts[1:]
    return out


@dataclass(frozen=True)
class Route:
    name: str
    points: list
    diameter: float
    kind: str

    def length(self):
        return sum(dist(p, q) for p, q in zip(self.points, self.points[1:]))

    def model(self):
        return named(tube(self.points, self.diameter), self.name, COL[COLKEY[self.kind]])

    def axis(self):
        return Wire.make_polygon(self.points, close=False)


def hub_tail(port):
    pt = v.HUB_PORTS[port][0]
    x, y, z = body.board_point("Hub", pt)
    return x, y - 14, z


def leg_routes(name, haa):
    side, yaw = a.LEG_CFG[name]
    sx, sy = (-1 if yaw else 1), (1 if name in ("FL", "RL") else -1)
    transform = a.leg_transform(name, haa)

    def at(x, y, z):
        return tuple((transform * Pos(x, side * y, z)).position)

    lg, m = P.leg, P.m
    xa = lg.x_haa_flange(m) + m.conn_zc
    yh = lg.y_min_flange - m.conn_zc
    yk = lg.y_mout_flange + m.conn_zc
    split = (97 * sx, 48 * sy, 52)
    trunk = [
        at(xa, 0, 43.5),
        at(xa - 10, 0, 48),
        at(xa - 26, 0, 54),
        (128 * sx, 48 * sy, 62),
        (116 * sx, 48 * sy, 49),
        split,
    ]
    routes = [
        Route("W1_" + name, trunk, 7, "pwr"),
        Route(
            "W2_" + name,
            [
                at(*p)
                for p in (
                    (xa + 3, 0, -42),
                    (xa + 20, -2, -46.5),
                    (-12, -7, -46.5),
                    (-2, -6, -44),
                    (0, yh - 4, -42),
                )
            ],
            7,
            "pwr",
        ),
        Route(
            "W3_" + name,
            [
                at(*p)
                for p in (
                    (0, yh - 0.6, 43),
                    (0, yh - 0.6, 50),
                    (0, 33.5, 62.5),
                    (0, 86.5, 62.5),
                    (0, 100, 48),
                    (0, yk - 1, 44),
                )
            ],
            7,
            "pwr",
        ),
    ]
    can = hub_tail(BRANCH[name][1])
    bends = {
        "FL": [(68, 27, 53), (35, 16, 53), (12, 13, 50), (-19, -40, 48), (can[0], -53, 37)],
        "FR": [(62, -54, 43.5), (-54, -54, 46), (can[0], -54.25, 36)],
        "RL": [(-49, 31, 52), (-27, -20, 49), (can[0], -52, 38)],
        "RR": [(-76, -49, 42), (can[0], -50, 36)],
    }
    routes.append(Route("W1C_" + name, [split, *bends[name], can], 3, "can"))
    return routes


def auxiliary():
    usb = body.board_point("Pi", v.PI_PORTS["USB2"][0])
    hub = body.board_point("Hub", v.HUB_PORTS["USB"][0])
    i2c = body.board_point("IMU", (0.2, 11.3, 3))
    return [
        Route(
            "W14_USB",
            [
                (usb[0] - 14.5, usb[1] + 11, usb[2]), (6, 48, 37), (-2, 44, 34),
                (-6, 36, 31), (-6, 10, 31), (-10, 1, 30), (-22, -3, 30), (-37, 0, 31),
                (-43, 10, 30), (-40, 23, 27), (-39, 32, 24), (-42, 38.43, 22.2),
                (hub[0] + 13.6, hub[1] + 10, hub[2]),
            ],
            4.5,
            "usb",
        ),
        Route(
            "W17_IMU",
            [(16, -43, 53), (6, -45, 48), (-1, -40, 39), (-2, -30, 28), (i2c[0], i2c[1] - 8, i2c[2])],
            3,
            "aux",
        ),
    ]

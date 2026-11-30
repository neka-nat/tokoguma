"""Assemblies: one leg module and the complete robot."""

from __future__ import annotations

from dataclasses import dataclass, field

from build123d import Compound, Location, Plane, Pos, Rot, mirror

from . import parts_body as pb
from . import parts_leg as pl
from . import vendor as v
from .geom import COL, TO_Y, frame, group, named
from .kin import leg_points, stand_pose
from .params import P

LEGS = ("FL", "FR", "RL", "RR")
# side: +1 = left-type module, -1 = right-type (mirror image);  yaw: module rotated about z
LEG_CFG = {"FL": (1, 0.0), "FR": (-1, 0.0), "RL": (-1, 180.0), "RR": (1, 180.0)}


@dataclass
class Pose:
    """Joint configuration in the robot convention, per leg (haa, theta, gamma) [deg].

    haa   : + = abduction (foot moves outward)
    theta : thigh angle from straight down, + = knee toward the rear of the robot
    gamma : interior knee angle (180 = straight)
    """

    q: dict = field(default_factory=dict)

    @staticmethod
    def stand(height: float = 280.0, haa: float = 0.0, x: float = 0.0) -> "Pose":
        th, g = stand_pose(height, x)
        return Pose({leg: (haa, th, g) for leg in LEGS})

    def leg(self, name: str) -> tuple[float, float, float]:
        return self.q.get(name, (0.0, 38.9, 102.1))


def map_tree(shape, fn):
    """Apply fn to every leaf of a (possibly nested) group, keeping labels/colours."""
    kids = list(getattr(shape, "children", ()) or ())
    if kids:
        out = Compound(label=shape.label, children=[map_tree(k, fn) for k in kids])
    else:
        out = fn(shape)
        out.label = shape.label
    col = getattr(shape, "color", None)
    if col is not None:
        out.color = col
    return out


def _m(shape, side: int):
    """Model-frame shape for the requested side (mirror in XZ for right modules)."""
    return shape if side > 0 else map_tree(shape, lambda s: mirror(s, about=Plane.XZ))


def motor_frames(side: int = 1) -> dict:
    """RS02 placements in the hip frame of a left (side=+1) / right (-1) module."""
    lg, m = P.leg, P.m
    return {
        # HAA: output toward the body (-x), connectors up/down
        "HAA": frame((lg.x_haa_flange(m), 0, 0), x_dir=(0, 0, 1), z_dir=(-1, 0, 0)),
        # HFE: output outboard
        "HFE": frame((0, side * lg.y_min_flange, 0), x_dir=(0, 0, 1), z_dir=(0, side, 0)),
        # KFE: output inboard
        "KFE": frame((0, side * lg.y_mout_flange, 0), x_dir=(0, 0, 1), z_dir=(0, -side, 0)),
    }


def connector_ports(side: int = 1) -> dict:
    """Mouth centre + outward direction of every motor connector in the hip
    frame.  'A' is the upper port (+z), 'B' the lower port (-z)."""
    lg, m = P.leg, P.m
    out = {}
    xa = lg.x_haa_flange(m) + m.conn_zc
    yh = side * (lg.y_min_flange - m.conn_zc)
    yk = side * (lg.y_mout_flange + m.conn_zc)
    for tag, sz in (("A", 1), ("B", -1)):
        out[f"HAA_{tag}"] = ((xa, 0.0, sz * m.conn_r), (0, 0, sz))
        out[f"HFE_{tag}"] = ((0.0, yh, sz * m.conn_r), (0, 0, sz))
        out[f"KFE_{tag}"] = ((0.0, yk, sz * m.conn_r), (0, 0, sz))
    return out


def leg_children(theta: float, gamma: float, knee_sign: int = 1, side: int = 1) -> dict:
    """All bodies of one leg module in its hip frame (before the HAA rotation).

    theta / knee_sign are module-local (see leg_local_angles)."""
    lg = P.leg
    mf = motor_frames(side)
    kp = leg_points(theta, gamma, knee_sign)
    psi = kp["psi"]
    Kx, Kz = kp["K"]
    Cx, Cz = kp["C"]
    Sx, Sz = kp["S"]
    knee = Pos(Kx, 0, Kz)
    d, D, B = lg.knee_bearing
    z_mount = -(lg.l_shank - (lg.foot_len - lg.foot_r))
    s = side

    def yb(y):                       # bolt along +y (left) / -y (right) starting at y
        return Pos(0, s * y, 0)

    bolt = lambda model: _m(TO_Y * model, s)  # noqa: E731
    # The shank fork is open toward the side the thigh folds to; a module used
    # with the opposite knee direction (rear legs) takes the fore/aft mirror
    # image, which is physically the shank of the other body side.
    shank_model = _m(pl.shank(), s)
    foot_model = v.rubber_foot()
    if knee_sign < 0:
        shank_model = map_tree(shank_model, lambda q: mirror(q, about=Plane.YZ))
    out = {
        "yoke_in": named(_m(pl.yoke_in(), s), "yoke_in", COL["frame"]),
        "yoke_out": named(_m(pl.yoke_out(), s), "yoke_out", COL["frame"]),
        "M_HAA": named(mf["HAA"] * v.rs02(), "RS02_HAA"),
        "M_HFE": named(mf["HFE"] * v.rs02(), "RS02_HFE"),
        "M_KFE": named(mf["KFE"] * v.rs02(), "RS02_KFE"),
        "thigh": named(Rot(0, theta, 0) * _m(pl.thigh(), s), "thigh", COL["frame"]),
        "crank": named(Rot(0, psi + 180.0, 0) * _m(pl.crank(), s), "crank", COL["frame2"]),
        "shank": named(knee * Rot(0, psi, 0) * shank_model, "shank", COL["frame"]),
        "rod": named(Pos(Cx, s * lg.y_rod, Cz) * Rot(0, 90.0 + theta, 0) * v.push_rod(lg.l_thigh), "push_rod"),
        "knee_brg_1": named(knee * yb(lg.thigh_y0 + B / 2) * (TO_Y * v.bearing(d, D, B)), "knee_bearing_608ZZ"),
        "knee_brg_2": named(knee * yb(lg.y_thigh1 - B / 2) * (TO_Y * v.bearing(d, D, B)), "knee_bearing_608ZZ"),
        "knee_bolt": named(knee * yb(lg.y_cheek_in0) * bolt(v.hex_bolt(8, 50, 13, 5.3)), "knee_bolt_M8x50"),
        "crank_pin": named(Pos(Cx, s * lg.y_pin_head, Cz) * bolt(v.hex_bolt(6, 20, 10, 4.0)), "crank_pin_M6x20"),
        "lever_pin": named(Pos(Sx, s * lg.y_pin_head, Sz) * bolt(v.hex_bolt(6, 20, 10, 4.0)), "lever_pin_M6x20"),
        "foot": named(knee * Rot(0, psi, 0) * Pos(0, s * lg.y_leg, z_mount) * v.rubber_foot(), "rubber_foot"),
    }
    return out


def leg_local_angles(name: str, theta: float, gamma: float) -> tuple[float, float, int]:
    """Robot convention -> module-local (theta, gamma, knee_sign)."""
    _, yaw = LEG_CFG[name]
    if yaw == 0.0:
        return theta, gamma, 1
    return -theta, gamma, -1


def leg_transform(name: str, haa: float) -> Location:
    """Hip frame of leg `name` (after the HAA rotation) -> body frame."""
    side, yaw = LEG_CFG[name]
    hx, hy = P.hip_x, P.body.hip_y
    sx = 1.0 if yaw == 0.0 else -1.0
    y_sign = side if yaw == 0.0 else -side       # world side of the leg
    return Pos(sx * hx, y_sign * hy, 0) * Rot(0, 0, yaw) * Rot(side * haa, 0, 0)


def placed_leg(name: str, haa: float, theta: float, gamma: float) -> dict:
    """Bodies of leg `name` in the body frame."""
    side, _ = LEG_CFG[name]
    lt, lg_, ks = leg_local_angles(name, theta, gamma)
    T = leg_transform(name, haa)
    return {k: T * c for k, c in leg_children(lt, lg_, ks, side).items()}


def robot(pose: Pose | None = None, with_body: bool = True, with_electronics: bool = True, with_lids: bool = True) -> Compound:
    pose = pose or Pose.stand()
    children = []
    for name in LEGS:
        haa, th, g = pose.leg(name)
        children.append(group(f"leg_{name}", list(placed_leg(name, haa, th, g).values())))
    if with_body:
        children.append(pb.body_assembly(with_electronics=with_electronics, with_lids=with_lids))
    return group("tokoguma", children)


def leg_module(theta: float, gamma: float, knee_sign: int = 1, side: int = 1) -> Compound:
    return group("leg_module", list(leg_children(theta, gamma, knee_sign, side).values()))

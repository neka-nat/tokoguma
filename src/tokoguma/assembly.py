"""Assemblies: one leg module and the complete robot."""

from __future__ import annotations

from dataclasses import dataclass, field

from build123d import Compound, Location, Plane, Pos, Rot, mirror

from .geom import frame
from .kin import stand_pose
from .params import STAND_HEIGHT, P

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
    def stand(height: float = STAND_HEIGHT, haa: float = 0.0, x: float = 0.0) -> Pose:
        th, g = stand_pose(height, x)
        return Pose({leg: (haa, th, g) for leg in LEGS})

    def leg(self, name: str, *, default_height: float = STAND_HEIGHT) -> tuple[float, float, float]:
        """Unspecified legs in a partial pose stand at this design's nominal height."""
        if name in self.q:
            return self.q[name]
        return 0.0, *stand_pose(default_height)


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
    y_sign = side if yaw == 0.0 else -side  # world side of the leg
    return Pos(sx * hx, y_sign * hy, 0) * Rot(0, 0, yaw) * Rot(side * haa, 0, 0)


def robot(
    pose: Pose | None = None, with_body: bool = True, with_electronics: bool = True, with_lids: bool = True
) -> Compound:
    """Complete battery-powered assembly."""
    from .files import unique_occurrences
    from .onboard.assembly import robot as installed

    return unique_occurrences(
        installed(pose, with_body=with_body, with_electronics=with_electronics, with_lids=with_lids)
    )


def leg_module(theta: float, gamma: float, knee_sign: int = 1, side: int = 1) -> Compound:
    from .files import unique_occurrences
    from .leg import local
    from .onboard.assembly import subassembly

    return unique_occurrences(subassembly("leg_module", local(theta, gamma, knee_sign, side)))

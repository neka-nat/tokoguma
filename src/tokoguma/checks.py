"""Design verification: interference over the joint range, printability, mass."""

from __future__ import annotations

import itertools
import math

from build123d import Compound, Part, Pos, Rot, Solid

from . import parts_leg as pl
from . import vendor as v
from .geom import TO_Y
from .kin import leg_points
from .params import P


def _solids(shape) -> list:
    try:
        return list(shape.solids())
    except Exception:  # noqa: BLE001
        return []


def _bb_overlap(a, b, margin: float = 0.0) -> bool:
    ba, bb = a.bounding_box(), b.bounding_box()
    return not (
        ba.max.X + margin < bb.min.X or bb.max.X + margin < ba.min.X
        or ba.max.Y + margin < bb.min.Y or bb.max.Y + margin < ba.min.Y
        or ba.max.Z + margin < bb.min.Z or bb.max.Z + margin < ba.min.Z
    )


def clash_volume(a, b) -> float:
    """Volume [mm^3] of the intersection of two shapes (0 if disjoint)."""
    if not _bb_overlap(a, b):
        return 0.0
    vol = 0.0
    for sa in _solids(a):
        for sb in _solids(b):
            if not _bb_overlap(sa, sb):
                continue
            try:
                inter = sa & sb
            except Exception:  # noqa: BLE001
                continue
            if inter is None:
                continue
            for s in _solids(inter):
                vol += s.volume
    return vol


def leg_bodies(theta: float, gamma: float, knee_sign: int = 1, side: int = 1) -> dict:
    """Named bodies of one leg module in the hip frame."""
    from .assembly import leg_children

    return leg_children(theta, gamma, knee_sign, side)


STATIC = ("yoke_in", "yoke_out", "M_HAA", "M_HFE", "M_KFE")
# pairs that touch by design (shared pin / thread / press fit): ignore tiny overlaps
ALLOWED = {
    frozenset(("rod", "crank_pin")), frozenset(("rod", "lever_pin")),
    frozenset(("shank", "foot")), frozenset(("knee_brg_1", "knee_bolt")), frozenset(("knee_brg_2", "knee_bolt")),
    frozenset(("knee_brg_1", "thigh")), frozenset(("knee_brg_2", "thigh")),
}


def leg_clashes(theta: float, gamma: float, knee_sign: int = 1, tol: float = 1.0, include_static: bool = False, side: int = 1) -> list:
    bodies = leg_bodies(theta, gamma, knee_sign, side)
    out = []
    for (na, a), (nb, b) in itertools.combinations(bodies.items(), 2):
        if (na in STATIC and nb in STATIC) and not include_static:
            continue
        if frozenset((na, nb)) in ALLOWED:
            continue
        vol = clash_volume(a, b)
        if vol > tol:
            out.append((na, nb, vol))
    return out


def sweep_leg(thetas, gammas, knee_sign: int = 1, verbose: bool = True) -> list:
    res = []
    first = True
    for th in thetas:
        for g in gammas:
            cl = leg_clashes(th, g, knee_sign, include_static=first)
            first = False
            if cl:
                res.append((th, g, cl))
                if verbose:
                    print(f"theta={th:6.1f} gamma={g:6.1f}: " + ", ".join(f"{a}-{b}:{vol:.0f}" for a, b, vol in cl))
    return res


if __name__ == "__main__":
    lg = P.leg
    thetas = [lg.hfe_min, -35.0, 0.0, 35.0, lg.hfe_max]
    gammas = [lg.knee_min, 65.0, 90.0, 115.0, lg.knee_max]
    r = sweep_leg(thetas, gammas)
    print("poses with clashes:", len(r), "of", len(thetas) * len(gammas))


# ---------------------------------------------------------------------------
# Whole-robot checks
# ---------------------------------------------------------------------------
def body_bodies() -> dict:
    from . import layout as lay
    from . import parts_body as pb
    from . import vendor as vd

    out = {f"body.{k}": fn() for k, fn in pb.PRINTED.items()}
    L = lay.LOC
    out.update({
        "el.power_board": L["power_board"] * vd.power_board(),
        "el.rpi5": L["rpi5"] * vd.rpi5(),
        "el.can_hub": L["can_hub"] * vd.can_hub(),
        "el.dcdc": L["dcdc"] * vd.dcdc(),
        "el.imu": L["imu"] * vd.imu(),
        "el.resistor": L["resistor"] * vd.resistor50w(),
        "el.adapter": L["adapter"] * vd.battery_adapter(),
        "el.battery": L["battery"] * vd.battery(),
        "el.fuse": L["fuse"] * vd.fuse_holder(),
        "el.estop": L["estop"] * vd.estop_button(),
    })
    return out


BODY_ALLOWED = {
    frozenset(("el.adapter", "el.battery")),      # rails engage
    frozenset(("el.estop", "body.lid_front")),    # panel mount (bezel in the hole)
}


def static_body_clashes(tol: float = 1.0) -> list:
    bodies = body_bodies()
    out = []
    for (na, a), (nb, b) in itertools.combinations(bodies.items(), 2):
        if frozenset((na, nb)) in BODY_ALLOWED:
            continue
        vol = clash_volume(a, b)
        if vol > tol:
            out.append((na, nb, vol))
    return out


def robot_clashes(pose, tol: float = 1.0, legs=("FL", "FR", "RL", "RR"), body: dict | None = None) -> list:
    """Leg-vs-body and leg-vs-leg interference for a full pose."""
    from .assembly import placed_leg

    body = body if body is not None else body_bodies()
    placed = {n: placed_leg(n, *pose.leg(n)) for n in legs}
    out = []
    for n, bodies in placed.items():
        for ka, a in bodies.items():
            for kb, b in body.items():
                vol = clash_volume(a, b)
                if vol > tol:
                    out.append((f"{n}.{ka}", kb, vol))
    for na, nb in itertools.combinations(legs, 2):
        for ka, a in placed[na].items():
            for kb, b in placed[nb].items():
                vol = clash_volume(a, b)
                if vol > tol:
                    out.append((f"{na}.{ka}", f"{nb}.{kb}", vol))
    return out

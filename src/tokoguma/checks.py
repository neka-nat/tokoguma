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


# ---------------------------------------------------------------------------
# Assembly-path checks: can every part reach its seat along the direction
# shown in the assembly guide without passing through another part?
# ---------------------------------------------------------------------------
def assembly_path_checks(tol: float = 1.0, verbose: bool = True) -> list:
    from . import guide_steps as GS

    LB = GS.leg_bodies()
    BP = GS.body_printed()
    EL = GS.elec()
    U2 = GS.U2
    in_assy = ["yoke_in", "M_HAA", "M_HFE", "thigh", "knee_brg_1", "knee_brg_2"]
    out_assy = ["yoke_out", "M_KFE", "crank", "rod", "crank_pin"]
    body = ["tub_rear", "tub_front", "bulkhead_front", "bulkhead_rear", "cable_tray"]
    cases = [
        # (label, moving shapes, direction of the pull-back, distances, static shapes)
        ("A1 HAA motor from the front", [LB["M_HAA"]], (1, 0, 0), (5, 10, 25, 50, 90, 125), [LB["yoke_in"]]),
        ("A2 HFE motor from inboard", [LB["M_HFE"]], (0, -1, 0), (5, 10, 25, 50, 90, 125), [LB["yoke_in"], LB["M_HAA"]]),
        ("A3 thigh onto the HFE flange", [LB["thigh"], LB["knee_brg_1"], LB["knee_brg_2"]], (0, 1, 0), (4, 10, 25, 50, 72), [LB["yoke_in"], LB["M_HAA"], LB["M_HFE"]]),
        ("A4 yoke_out onto the KFE motor", [LB["yoke_out"]], (0, -1, 0), (5, 10, 25, 50, 78), [LB["M_KFE"]]),
        ("A4 crank onto the KFE flange", [LB["crank"]], (0, -1, 0), (4, 10, 25, 62), [LB["M_KFE"], LB["yoke_out"]]),
        ("A5 rod onto the crank pin", [LB["rod"]], (0, -1, 0), (2, 10, 25, 40), [LB["M_KFE"], LB["yoke_out"], LB["crank"]]),
        ("A6 outer unit onto yoke_in", [LB[k] for k in out_assy], (0, 1, 0), (2, 5, 10, 20, 35, 50, 70, 90, 110), [LB[k] for k in in_assy]),
        ("A7 shank onto the knee", [LB["shank"]], U2, (3, 8, 15, 25, 40, 64), [LB[k] for k in in_assy + out_assy]),
        ("B1 battery adapter from above", [EL["adapter"]], (0, 0, 1), (2, 10, 30, 60, 105), [BP["tub_rear"]]),
        ("B1 cable tray from the front", [BP["cable_tray"]], (1, 0, 0), (3, 10, 30, 60, 105), [BP["tub_rear"], EL["adapter"], EL["fuse"]]),
        ("B2 tub_front to tub_rear", [BP["tub_front"]], (1, 0, 0), (2, 10, 40, 85), [BP["tub_rear"], BP["cable_tray"]]),
        ("B3 power board from above", [EL["power_board"]], (0, 0, 1), (2, 10, 30, 60, 100), [BP["tub_rear"], BP["tub_front"]]),
        ("B3 resistor from inside", [EL["resistor"]], (0, 1, 0), (3, 10, 30, 60), [BP["tub_rear"], BP["tub_front"], EL["power_board"]]),
        ("B4 bulkheads from the ends", [BP["bulkhead_front"]], (1, 0, 0), (2, 10, 70), [BP["tub_front"], EL["power_board"]]),
        ("B7 deck with boards from above", [BP["deck"], EL["rpi5"], EL["can_hub"], EL["dcdc"], EL["imu"]], (0, 0, 1), (2, 5, 10, 20, 30, 45, 60, 80, 95),
         [BP[k] for k in body] + [EL["power_board"], EL["resistor"]]),
        ("B9 lids from above", [BP["lid_front"], BP["lid_rear"]], (0, 0, 1), (2, 20, 78), [BP[k] for k in body] + [BP["deck"], EL["rpi5"], EL["can_hub"], EL["dcdc"], EL["imu"]]),
        ("B9 battery from the left", [EL["battery"]], (0, 1, 0), (5, 20, 50, 100, 175), [BP[k] for k in body] + [BP["lid_rear"], BP["lid_front"], EL["fuse"]]),
    ]
    bad = []
    for label, moving, d, dists, static in cases:
        worst = 0.0
        for dist in dists:
            for mv in moving:
                shifted = Pos(d[0] * dist, d[1] * dist, d[2] * dist) * mv
                for st in static:
                    vol = clash_volume(shifted, st)
                    if vol > tol:
                        worst = max(worst, vol)
                        bad.append((label, dist, vol))
        if verbose:
            print(f"  {label:34s}: {'OK' if worst <= tol else f'CLASH {worst:.0f} mm3'}  ({len(dists)} positions)")
    return bad

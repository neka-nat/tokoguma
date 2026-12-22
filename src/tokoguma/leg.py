"""RS02 leg. Each set of parts in a rigid frame is built only once."""

from functools import cache

from build123d import Plane, Pos, Rot, mirror

from . import assembly as a
from . import interfaces as i
from . import linkage as link
from . import vendor as v
from .files import PRINT_MATERIAL, Part
from .geom import (
    COL,
    TO_Y,
    cyl_y,
    cyl_z,
    fuse,
    hexagon,
    named,
    pol,
)
from .kin import leg_points
from .onboard.placements import Place
from .params import P
from .parts_leg import spreader, yoke_in, yoke_out

lg, m = P.leg, P.m


@cache
def bridge():
    solids = []
    for angle in lg.bridge_bolt_angles:
        x, z = pol(lg.bridge_bolt_r, angle)
        insert = angle in lg.bridge_insert_angles
        solids.extend([cyl_y(5.5, 83.5, 86.5, x, z), cyl_y(3, 83.5 - (45 if insert else 50), 83.5, x, z)])
        if not insert:
            solids.extend([cyl_y(7, 41, 41.5, x, z), Pos(x, 38.6, z) * TO_Y * hexagon(5.5, 2.4)])
    return named(fuse(solids), "bridge_M3", COL["steel"])


@cache
def motor_heads():
    # M3x10. Only the portion outside the motor from the mounting face.
    import math

    screws = []
    for k in range(m.mount_n):
        phi = math.radians(m.mount_hole_phase + 360 * k / m.mount_n)
        x, y = m.mount_pcd / 2 * math.cos(phi), m.mount_pcd / 2 * math.sin(phi)
        screws.extend([cyl_z(3, 0, 3.1, x, y), cyl_z(5.7, 3.1, 4.75, x, y)])
    return named(fuse(screws), "M3x10_heads", COL["steel"])


@cache
def groups(side: int, knee_sign: int):
    def hand(s):
        return a._m(s, side)

    def handed_shank():
        shape = link.shank()
        # Two orthogonal reflections equal one rotation. Avoid the nested
        # compound returned by mirror(mirror(...)) in the left hind leg.
        if knee_sign < 0:
            return Rot(0, 0, 180) * shape if side < 0 else mirror(shape, about=Plane.YZ)
        return hand(shape)

    fixed = {
        "yoke_in": named(hand(yoke_in()), "yoke_in", COL["frame"]),
        "yoke_out": named(hand(yoke_out()), "yoke_out", COL["frame"]),
        "KFE_fin": named(hand(spreader()), "KFE_M04", COL["motor_face"]),
        "bridge": hand(bridge()),
    }
    for joint, location in a.motor_frames(side).items():
        fixed["M_" + joint] = named(location * v.rs02(), "RS02_" + joint)
        fixed[joint + "_case_M3"] = location * motor_heads()
    thigh = {
        "thigh": named(hand(i.thigh()), "thigh_closed", COL["frame2"]),
        "HFE_shoe": named(hand(i.shoe()), "HFE_M01", COL["motor_face"]),
        "HFE_M3": hand(i.retainers()),
        "HFE_M4": hand(i.output_set()),
    }
    crank = {
        "crank": named(hand(i.crank()), "KFE_M02", COL["motor_face"]),
        "KFE_M4": hand(i.output_set(True)),
    }
    shank = {
        "shank": named(handed_shank(), "shank", COL["frame"]),
        "lever_bush": Pos(0, 0, lg.crank_r) * hand(link.bush()),
        "foot": Pos(0, side * lg.y_leg, 0) * link.foot(),
    }
    shank["lever_bush"] = named(shank["lever_bush"], "lever_M03", COL["steel"])
    knee = {tag: hand(s) for tag, s in link.knee_stack().items()}
    for index, centre in enumerate((52, 63)):
        knee[f"608_{index}"] = Pos(0, side * centre, 0) * TO_Y * v.bearing(*lg.knee_bearing)
    knee["axle"] = hand(Pos(0, lg.y_cheek_in0, 0) * TO_Y * v.hex_bolt(8, 50, 13, 5.3))
    pin = {"pin": hand(link.shoulder()), "spacer": hand(link.rod_spacer())}
    return fixed, thigh, crank, shank, knee, pin


def frames(theta, gamma, knee_sign=1, side=1):
    q = leg_points(theta, gamma, knee_sign)
    at_knee = Pos(q["K"][0], 0, q["K"][1])
    at_crank = Pos(q["C"][0], 0, q["C"][1])
    at_lever = Pos(q["S"][0], 0, q["S"][1])
    fixed, thigh, crank, shank, knee, pin = groups(side, knee_sign)
    return (
        (Pos(), fixed, ""),
        (Rot(0, theta, 0), thigh, ""),
        (Rot(0, q["psi"] + 180, 0), crank, ""),
        (at_knee * Rot(0, q["psi"], 0), shank, ""),
        (at_knee, knee, ""),
        (at_crank, pin, "crank_"),
        (at_lever, pin, "lever_"),
        (at_crank * Pos(0, side * lg.y_rod, 0) * Rot(0, 90 + theta, 0), {"rod": link.rod()}, ""),
    )


def local(theta, gamma, knee_sign=1, side=1):
    parts = {}
    for T, subgroup, prefix in frames(theta, gamma, knee_sign, side):
        for k, obj in subgroup.items():
            if prefix + k in parts:
                raise ValueError(f"duplicate leg member {prefix + k}")
            parts[prefix + k] = T * obj
    return parts


def placements(name):
    """Registered selections in the same local frames as placed(), plus the hip interface."""
    side, yaw = a.LEG_CFG[name]
    _, _, knee_sign = a.leg_local_angles(name, 0, 0)

    def part(key, code, steps, *members):
        return Place(name, key, code, steps, members, leg=name)

    yield part("yoke_in", "yoke_in_L" if side > 0 else "yoke_in_R", "inner rod")
    yield part("yoke_out", "yoke_out", "outer rod")
    yield part("KFE_fin", "M04", "outer")
    ends = len(lg.bridge_insert_angles)
    yield part("bridge", {"bridge_end": ends, "bridge_inner": len(lg.bridge_bolt_angles) - ends}, "rod inner")
    for joint in a.motor_frames(side):
        step = "outer" if joint == "KFE" else "inner"
        yield part(f"M_{joint}", "motor", step + " wire")
        yield part(f"{joint}_case_M3", {"case": m.mount_n}, step)
    yield part("thigh", "thigh", "inner knee")
    yield part("HFE_shoe", "M01", "inner")
    yield part("HFE_M3", {"HFE_lock": len(i.RETAIN)}, "inner")
    fasteners = {"M4_16": len(i.SCREWS), "dowel": len(i.PINS)}
    yield part("HFE_M4", fasteners, "inner")
    yield part("crank", "M02", "outer rod")
    yield part("KFE_M4", {"M4_14": len(i.SCREWS), "dowel": len(i.PINS)}, "outer")
    yield part("shank", "shank_L" if side * knee_sign > 0 else "shank_R", "foot knee")
    yield part("lever_bush", "M03", "foot")
    yield part("foot/rubber", "foot", "foot", "foot/R10_assumed", "foot/M6x15")
    yield part("foot/seat", "foot_seat", "foot", "foot/seat_3mm", "foot/M6_insert_nominal")
    for key in ("shim_inner", "shim_outer_05"):
        yield part(key, "shim05", "knee")
    yield part("shim_outer_10", "shim10", "knee")
    yield part("collar", "collar", "knee")
    yield part("axle", "axle", "knee", "axle", "nut_washer", "knee_nut")
    for index in range(2):
        yield part(f"608_{index}", "608", "knee")
    for end, joint, step in (("A", "crank", "rod"), ("B", "lever", "foot")):
        yield part(f"{joint}_pin", "shoulder", step)
        yield part(f"{joint}_spacer", "spacer", step)
        yield part(f"rod/PHS6_{end}", "rod_end", "rod foot")
    yield part("rod/stud", "tie_rod", "rod", "rod/stud", "rod/jam_A", "rod/jam_B")

    # Hip components belong to the bulkhead even when viewing a single leg.
    prefix = f"{'rear' if yaw else 'front'}_{side}_HAA_"
    yield Place("frame", prefix + "shoe", "M01", "attach", leg=name)
    yield Place("frame", prefix + "M4", fasteners, "attach", leg=name)
    yield Place("frame", prefix + "M3", {"HAA_lock": len(i.RETAIN)}, "attach", leg=name)


def placed(name, haa, theta, gamma):
    side, _ = a.LEG_CFG[name]
    T = a.leg_transform(name, haa)
    parts = local(*a.leg_local_angles(name, theta, gamma), side)
    return {key: T * model for key, model in parts.items()}


def parts():
    n, left = 4, 2
    down, up = Rot(-90, 0, 0), Rot(90, 0, 0)
    diagonal = Rot(0, 0, 45)
    # Project the asymmetric fork along the bed diagonal. Mirroring the
    # lever also reverses the correction to 45 degrees. No change to the leg.
    rear_face = Rot(0, -90, 0)
    left_bed, right_bed = (Rot(0, 0, angle) * rear_face for angle in (49.3, 40.7))
    plastic = PRINT_MATERIAL
    al = "A6061-T6 仮"
    return [
        Part("yoke_in_L", yoke_in(), left, plastic, "FL・RR。補強リブ付", down),
        Part("yoke_out", yoke_out(), n, plastic, "平らなM04当たり面を下。ブリッジ部まで一枚の座面", down),
        Part(
            "thigh",
            i.thigh(),
            n,
            plastic,
            "天井幅3。中空部に支持材を入れない。J04で先に確認",
            diagonal * down,
        ),
        Part("shank_L", link.shank(), left, plastic, "FL・RL。背面を下に49.3°配置済み", left_bed),
        Part("M01", i.shoe(), 2 * n, al, "HFE・HAA共通。M3タップ4か所。ピン穴はmachining.csv参照"),
        Part("M02", i.crank(), n, al, "KFE。端部M5タップ。ピン穴平底と座ぐりの間の肉厚を測定"),
        Part("M03", link.bush(), n, "鋼", "レバー受け。M5タップ"),
        Part("M04", up * spreader(), n, "Al t1", "KFE放熱板とブリッジ6座を兼用。展開座標", sheet=True),
        Part("yoke_in_R", mirror(yoke_in(), about=Plane.XZ), 2, plastic, "FR・RL", up),
        Part(
            "shank_R",
            mirror(link.shank(), about=Plane.XZ),
            2,
            plastic,
            "FR・RR。背面を下に40.7°配置済み",
            right_bed,
        ),
    ]

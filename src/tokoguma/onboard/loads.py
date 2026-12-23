"""Installed mass, gravitational loads and support margin. No actuator I/O."""

from functools import cache
from itertools import product

from build123d import CenterOf

from .. import assembly as a
from .. import kin, motion, statics
from ..files import write_csv
from ..linkage import FOOT_RADIUS
from . import assembly, cassette, profiles, pwr1, radiator

# Bought components are estimates. Do not infer their mass from occupied volumes.
UNIT_G = {
    "pack": cassette.MASS_KG * 1000,
    "PDB1": 134 + 23.3 + 4 * 10.9 + 4,  # board, RP50, four reservoirs and protection
    "PD1": 32 + 3,  # YB-MPP01 plus estimated USB-C bridge
    "Pi_W14": 8.0,  # Both plug backs, part of the internal harness allowance
    "Pi_socket": 2.7,  # Molex 90142-0040, housing only
    "estop": 40,
    "start": 10,
    "reset": 10,
    "stop_link": 5,
    "panel_link": 5,
    "hot_ntc": 1,
    **dict.fromkeys(radiator.THERMAL, 3),  # switch, bond and sleeving, estimated
    **{f"XT{n}_{half}": 2 for n in range(1, 5) for half in "FM"},
    "dock": 11,
    "pack_plug": 11,
    **dict.fromkeys(radiator.CENTRES, 83),
}
DENSITY = {
    "guard": 1.85,
    "spreader": 2.7,
    "liner": 0.35,
}


def component(name, shape):
    if name == "PWR1":
        # Ground plane + FR4 + copper allowance. HE-V 120 g each (manufacturer),
        # four cans at manufacturer reference weight. Remaining parts estimated.
        items = [statics.Lump(0.083, (0, 0, -39)), statics.Lump(0.055, (8, 20, -35)),
                 statics.Lump(0.009, (-58, -20, -42)), statics.Lump(0.002, (-70, 35, -35))]
        for ref in ("K1", "K2", "K3"):
            p = pwr1.LAYOUT[ref]
            items.append(statics.Lump(0.120, (p.x, p.y, pwr1.TOP + 19.7)))
        for ref in ("C11", "C12", "C13", "C14"):
            items.append(statics.Lump(0.0145, (*pwr1.LAYOUT[ref].point(3.75, 0), pwr1.TOP + 17.75)))
        return statics.combine(items), "PCB_83g_HEV_3x120g_caps_4x14.5g_other_66g"
    point = tuple(shape.center(CenterOf.MASS))
    if name in UNIT_G:
        return statics.Lump(UNIT_G[name] / 1000, point), "unit_g_est"
    material = DENSITY.get(name)
    if name.endswith("_rail"):
        g = profiles.LINE_G_MM * profiles.B.rail_length
        return statics.Lump(g / 1000, point), "HFS5_0.50kg_m"
    if name.startswith("screen_"):
        material = DENSITY["guard"]
    if name.startswith(("pads", "belt", "lock")):
        material = 1.2
    if name.startswith(("guard_post", "stack", "pwr_post")):
        material = 3.7  # Al or resin posts with steel screws
    if material:
        return statics.Lump(statics.solid_volume(shape) * material / 1e6, point), f"CAD_g_cm3_{material:g}"
    return statics.component(name, shape)


@cache
def budget():
    rows = []
    parts = []

    def add(scope, key, lump, assumption):
        parts.append(lump)
        rows.append({"scope": scope, "part": key, "assumption": assumption, "mass_g": 1000 * lump.kg})

    for scope, objects in assembly.units().items():
        for name, shape in objects.items():
            add(scope, name, *component(name, shape))
    add("base", "fittings_boots_inserts", statics.Lump(0.120, (0, 0, 35)), "allowance")
    harness = (255 - UNIT_G["Pi_socket"] - UNIT_G["Pi_W14"]) / 1000
    add("base", "internal_harness", statics.Lump(harness, (0, 0, 53)), "allowance")
    return statics.combine(parts), rows + statics.leg_budget()[1]


def system(pose, extra=0):
    base, _ = budget()
    extra_mass = statics.Lump(extra, (0, 0, -83))
    return statics.combine([base, extra_mass, *(statics.module(n, pose.leg(n)) for n in a.LEGS)])


def poses():
    yield "stand", a.Pose.stand(assembly.HEIGHT)
    for h, angle in product((270, assembly.HEIGHT), motion.HAA):
        yield f"h{h}_haa{angle}", a.Pose.stand(h, angle)
    for shift, name, (x, lift) in product((20, 30), a.LEGS, ((-20, 0), (0, 20), (20, 0))):
        yield f"{name}_s{shift}_x{x}_lift{lift}", motion.sample(name, x, lift, shift, assembly.HEIGHT)


def screen():
    for height, shift, lifted, (x, lift) in product(
        (300, assembly.HEIGHT), (0, 20, 30), a.LEGS, ((-20, 0), (0, 20), (20, 0))
    ):
        pose = motion.sample(lifted, x, lift, shift, height)
        for extra in (0, 0.5):
            mass, margin, forces = statics.tripod(lifted, pose, system=system(pose, extra))
            for name in a.LEGS:
                f = forces.get(name, 0.0)
                q = pose.leg(name)
                roll = hip = knee = rod = None
                if margin > 0:
                    roll, hip, knee = map(abs, statics.torque(name, q, f))
                    rod = kin.rod_force(knee, q[2])
                yield {
                    "height_mm": height,
                    "added_kg": extra,
                    "lifted": lifted,
                    "shift_mm": shift,
                    "swing_x_mm": x,
                    "lift_mm": lift,
                    "mass_kg": mass.kg,
                    "com_x": mass.xyz[0],
                    "com_y": mass.xyz[1],
                    "com_z": mass.xyz[2],
                    "margin_mm": margin,
                    "tip_accel_ms2": statics.G * max(0, margin) / (height + FOOT_RADIUS + mass.xyz[2]),
                    "leg": name,
                    "fz_N": f,
                    "haa_Nm": roll,
                    "hfe_Nm": hip,
                    "kfe_Nm": knee,
                    "rod_N": rod,
                }


def peaks_by_pose(rows):
    for height, extra, shift in product((300, assembly.HEIGHT), (0, 0.5), (0, 20, 30)):
        cases = [r for r in rows if (r["height_mm"], r["added_kg"], r["shift_mm"]) == (height, extra, shift)]
        minimum = min(r["margin_mm"] for r in cases)
        peaks = {
            k: max(r[k] for r in cases) if minimum > 0 else None
            for k in ("fz_N", "haa_Nm", "hfe_Nm", "kfe_Nm", "rod_N")
        }
        yield dict(height_mm=height, added_kg=extra, shift_mm=shift, min_margin_mm=minimum, **peaks)


def tables(rows):
    from .power import holding

    yield "mass", budget()[1]
    yield "holding", holding(rows)
    yield "tripod", rows
    yield "peaks", peaks_by_pose(rows)


def report(folder=None):
    pose = a.Pose.stand(assembly.HEIGHT)
    total = system(pose)
    floor = min(q.bounding_box().min.Z for q in assembly.components().values())
    rows = list(screen())
    print(f"Mass {total.kg:.3f} kg  COM mm {tuple(round(c, 2) for c in total.xyz)}")
    print(
        f"Axis height {assembly.HEIGHT} mm, belly clearance {assembly.HEIGHT + FOOT_RADIUS + floor:.1f} mm (no deflection)"
    )
    for case in peaks_by_pose(rows):
        if case["shift_mm"]:
            print(
                f"{case['height_mm']} mm, +{case['added_kg']} kg, shift {case['shift_mm']} mm, "
                f"margin {case['min_margin_mm']:.2f} mm",
                {key: round(case[key], 3) for key in ("fz_N", "haa_Nm", "hfe_Nm", "kfe_Nm", "rod_N") if case[key]},
            )
    if folder:
        for name, data in tables(rows):
            write_csv(folder / f"{name}.csv", data)
    return total

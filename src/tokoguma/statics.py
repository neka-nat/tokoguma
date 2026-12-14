"""Static three-foot screening. kg, mm, N. No gait or controller output."""

from dataclasses import dataclass
from functools import cache
from math import isfinite, radians

from build123d import CenterOf, Pos

from . import assembly as a
from . import leg, motion

G = 9.81


@dataclass(frozen=True)
class Lump:
    kg: float
    xyz: tuple


def combine(lumps):
    lumps = list(lumps)
    mass = sum(item.kg for item in lumps)
    centre = tuple(sum(item.kg * item.xyz[j] for item in lumps) / mass for j in range(3))
    return Lump(mass, centre)


def solid_volume(shape):
    """Sum the actual solids. Compound.volume can skip nested compounds."""
    volumes = [s.volume for s in shape.solids()]
    if not volumes or any(not isfinite(v) or v <= 0 for v in volumes):
        raise ValueError(f"invalid mass geometry {shape.label}")
    return sum(volumes)


def component(tag, shape):
    """Return estimate and source. Uniform CAD centroids even for bought parts."""
    catalog = {
        "M_HAA": 418,
        "M_HFE": 418,
        "M_KFE": 418,
        "rod": 80,
        "foot": 22,
        "608_0": 12,
        "608_1": 12,
        "crank_pin": 5.8,
        "lever_pin": 5.8,
        "Pi": 67,
        "Hub": 25,
        "IMU": 3,
    }
    centre = tuple(shape.center(CenterOf.MASS))
    if tag in catalog:
        return Lump(catalog[tag] / 1000, centre), "unit_g"
    if tag in {"front_body", "rear_body", "deck", "battery_tray", "yoke_in", "yoke_out", "thigh", "shank"}:
        density = 1.15 * 0.70
    elif tag.endswith("_shoe") or tag in {"crank", "KFE_fin"}:
        density = 2.70
    else:
        density = 7.85  # steel hardware envelope
    return Lump(solid_volume(shape) * density / 1e6, centre), f"CAD_g_cm3_{density:g}"


@cache
def leg_budget():
    """Precompute one centre per moving frame for virtual work."""
    rows = []

    def add(scope, tag, lump, basis):
        rows.append({"scope": scope, "part": tag, "assumption": basis, "mass_g": 1000 * lump.kg})
        return lump

    centres = {}
    for name, (side, yaw) in a.LEG_CFG.items():
        centres[name] = []
        for n, (_, shapes, prefix) in enumerate(leg.frames(0, 100, -1 if yaw else 1, side)):
            items = [add(name, prefix + k, *component(prefix + k, s)) for k, s in shapes.items()]
            if n == 0:
                # W1/2/3, plugs and thread portions hidden in motors.
                items.append(add(name, "cables_threads", Lump(0.065, (-32, side * 40, 0)), "allowance"))
            centres[name].append(combine(items))
    return centres, rows


@cache
def module(name, q):
    side, _ = a.LEG_CFG[name]
    roll, theta, gamma = q
    hip = a.leg_transform(name, roll)
    frames = leg.frames(*a.leg_local_angles(name, theta, gamma), side)
    centres = leg_budget()[0][name]
    return combine(
        Lump(c.kg, tuple((hip * T * Pos(*c.xyz)).position))
        for c, (T, _, _) in zip(centres, frames, strict=True)
    )


def torque(name, q, reaction):
    """Derivative of gravitational potential minus vertical support work.

    HFE and KFE drive *absolute* thigh and shank pitch. Varying theta at
    constant shank pitch changes gamma by -dtheta. Roll holds both fixed.
    """

    def potential(angles):
        moving = module(name, angles)
        return (G * moving.kg * moving.xyz[2] - reaction * motion.foot(name, angles)[2]) / 1000

    result = []
    step = 0.001
    for delta in ((1, 0, 0), (0, 1, -1), (0, 0, 1)):
        high = tuple(x + step * d for x, d in zip(q, delta))
        low = tuple(x - step * d for x, d in zip(q, delta))
        result.append((potential(high) - potential(low)) / (2 * radians(step)))
    return result


def tripod(lifted, pose, *, system):
    mass = system
    contacts = [k for k in a.LEGS if k != lifted]
    vertices = [motion.foot(k, pose.leg(k)) for k in contacts]
    if max(v[2] for v in vertices) - min(v[2] for v in vertices) > 1e-4:
        raise ValueError("support feet not level")
    weights, margin = motion.triangle(vertices, mass.xyz)
    forces = dict(zip(contacts, [G * mass.kg * w for w in weights], strict=True))
    return mass, margin, forces

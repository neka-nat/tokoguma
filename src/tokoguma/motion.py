"""Pose samples and static support geometry; never emitted as actuator commands."""

from math import asin, atan2, cos, degrees, dist, radians, sin, sqrt

from . import assembly, kin
from .params import STAND_HEIGHT, P

GAMMA = (65, 125)
THETA = (-50, 50)
HAA = (-10, 10)


def signs(name):
    return (1 if name[0] == "F" else -1), (1 if name[1] == "L" else -1)


def solve(x, lateral, height):
    """Strict inverse: lateral is the signed outward distance from HAA."""
    r = P.leg.y_leg
    planar = sqrt(height**2 + lateral**2 - r**2)
    haa = degrees(atan2(lateral, height) - atan2(r, planar))
    distance = sqrt(planar**2 + x**2)
    if not (0 < distance <= 2 * P.leg.l_thigh) or height <= 0:
        raise ValueError("unreachable foot")
    gamma = degrees(2 * asin(distance / (2 * P.leg.l_thigh)))
    if not GAMMA[0] <= gamma <= GAMMA[1]:
        raise ValueError(f"knee {gamma:.3f} outside sampled range")
    theta, gamma = kin.ik(x, -planar)
    if not (HAA[0] <= haa <= HAA[1] and THETA[0] <= theta <= THETA[1]):
        raise ValueError("hip outside sampled range")
    return haa, theta, gamma


def foot(name, q):
    sx, sy = signs(name)
    a, t, g = q
    angle = radians(a)
    x, z = kin.leg_points(t, g)["F"]
    r = P.leg.y_leg
    return (
        sx * P.hip_x + x,
        sy * (P.body.hip_y + r * cos(angle) - z * sin(angle)),
        r * sin(angle) + z * cos(angle),
    )


def sample(lifted, x=0, lift=20, shift=20, height=STAND_HEIGHT):
    """Move body away from the unloaded foot. Other three centres stay fixed."""
    offset = -signs(lifted)[1] * shift
    return assembly.Pose(
        {
            name: solve(
                x if name == lifted else 0,
                P.leg.y_leg - signs(name)[1] * offset,
                height - (lift if name == lifted else 0),
            )
            for name in assembly.LEGS
        }
    )


def triangle(vertices, point):
    """Signed barycentric fractions and minimum *signed* edge distance."""

    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    a, b, c = vertices
    area2 = cross(a, b, c)
    if abs(area2) < 1e-6:
        raise ValueError("degenerate support")
    edges = [(b, c), (c, a), (a, b)]
    fractions = [cross(u, v, point) / area2 for u, v in edges]
    margin = min(f * abs(area2) / dist(u[:2], v[:2]) for (u, v), f in zip(edges, fractions))
    return fractions, margin

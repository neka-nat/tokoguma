"""Planar leg kinematics in the hip frame (x forward, z up).

theta : thigh angle from straight down, + = knee moves backward (rotation
        about +y_H).
gamma : interior knee angle between thigh and shank (180 = straight leg).
knee_sign : +1 knee-backward, -1 knee-forward (used for the 180-deg-rotated
        rear modules whose local x axis points to the rear of the robot).

The knee motor drives a parallelogram: crank (hip axis) and lever (knee axis)
both have radius r and point *opposite* to the shank, the push rod is parallel
to the thigh.  Hence the knee-motor angle equals the absolute shank angle.
"""

from __future__ import annotations

import math

from .params import P


def shank_angle(theta: float, gamma: float, knee_sign: int = 1) -> float:
    """Absolute shank angle from straight down (+ = backward)."""
    return theta + knee_sign * (gamma - 180.0)


def leg_points(theta: float, gamma: float, knee_sign: int = 1) -> dict:
    lg = P.leg
    psi = shank_angle(theta, gamma, knee_sign)
    t, p = math.radians(theta), math.radians(psi)
    u1 = (-math.sin(t), -math.cos(t))
    u2 = (-math.sin(p), -math.cos(p))
    K = (lg.l_thigh * u1[0], lg.l_thigh * u1[1])
    F = (K[0] + lg.l_shank * u2[0], K[1] + lg.l_shank * u2[1])
    C = (-lg.crank_r * u2[0], -lg.crank_r * u2[1])
    S = (K[0] + C[0], K[1] + C[1])
    return {"psi": psi, "u1": u1, "u2": u2, "K": K, "F": F, "C": C, "S": S}


def ik(x: float, z: float, knee_sign: int = 1) -> tuple[float, float]:
    """Foot target (x, z) in the hip frame -> (theta, gamma) in degrees."""
    lg = P.leg
    d = math.hypot(x, z)
    d_min = 2 * lg.l_thigh * math.sin(math.radians(lg.knee_min / 2))
    d_max = 2 * lg.l_thigh * math.sin(math.radians(lg.knee_max / 2))
    d = min(max(d, d_min), d_max)
    gamma = math.degrees(math.acos((lg.l_thigh**2 + lg.l_shank**2 - d * d) / (2 * lg.l_thigh * lg.l_shank)))
    phi = math.degrees(math.atan2(-x, -z))          # hip->foot line from straight down, + backward
    alpha = math.degrees(math.acos((lg.l_thigh**2 + d * d - lg.l_shank**2) / (2 * lg.l_thigh * d)))
    return phi + knee_sign * alpha, gamma


def stand_pose(height: float = 280.0, x: float = 0.0, knee_sign: int = 1) -> tuple[float, float]:
    return ik(x, -height, knee_sign)


def rod_force(knee_torque: float, gamma: float) -> float:
    """Push-rod force [N] for a knee torque [N.m] at interior angle gamma."""
    return knee_torque / (P.leg.crank_r * 1e-3 * math.sin(math.radians(gamma)))


if __name__ == "__main__":
    for h in (150, 220, 280, 320):
        th, g = stand_pose(h)
        pts = leg_points(th, g)
        print(f"h={h}: theta={th:6.1f} gamma={g:6.1f} psi={pts['psi']:7.1f} K=({pts['K'][0]:7.1f},{pts['K'][1]:7.1f}) F=({pts['F'][0]:6.1f},{pts['F'][1]:7.1f}) C=({pts['C'][0]:6.1f},{pts['C'][1]:6.1f})")

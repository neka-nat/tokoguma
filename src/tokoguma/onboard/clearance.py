"""Inner clearance bounds for the 10S cassette and frame side panels.

For each outward local ordinate d and world height z, the outward hip rotation
gives y = hip_y + d/cos(a) - z*tan(a). The dot product on the rotated
outward normal is d. A box reaching outward Y and down to -H projects at most
(Y-hip_y)+H*sin(a_max) on that normal. This bounds actual Euclidean gaps,
not just gaps at equal Z. Knee fasteners get two more separating axes.
"""

from math import atan2, cos, hypot, radians, sin

from .. import assembly as a
from .. import leg, linkage, motion
from ..geom import box, fuse
from ..params import P

# Installed half extents along X, Y and inclusive [low Z, high Z].
ZONES = {
    "tray": (109.5, 60, -116, -50),
    "belt_bottom": (71, 66.50, -116, -114),
    "belt_middle": (71, 67.05, -114, -112),
    "belts": (71, 67.5, -112, -50),
    "collars": (81, 68, -65, -50),
    "head": (6, 72.5, -56, -50),
    "tab": (25, 77.4, -52, -50),
    "buckle": (54, 70.5, -91, -72),
    "pigtail": (108, 60, -78, -46),
}


def enclosure(include_wires=False):
    return fuse(
        [
            box(-x, x, -y, y, low, high)
            for tag, (x, y, low, high) in ZONES.items()
            if include_wires or tag != "pigtail"
        ]
    )


def projection_limits():
    """Uses the full angle intervals, independent of pitch of the calf."""
    r = radians(max(map(abs, motion.HAA)))
    t = radians(max(map(abs, motion.THETA)))
    if max(r, t) >= radians(90):
        raise ValueError("revisit extremum assumptions")
    hip_y = P.body.hip_y
    for name, (side, yaw) in a.LEG_CFG.items():
        sign = -1 if yaw else 1
        # Pivot transforms other than roll are about local Y. Rotation never
        # changes the transverse extent. Knee hardware is translation-only.
        for n, (loc, group, prefix) in enumerate(leg.frames(0, 100, sign, side)):
            for key, model in group.items():
                bounds = model.bounding_box()
                d = min(side * bounds.min.Y, side * bounds.max.Y) + side * loc.position.Y
                for zone, (x, y, low, _) in ZONES.items():
                    if y < hip_y or low >= 0:
                        raise ValueError(zone)
                    limits = {"outward": d - (y - hip_y) - abs(low) * sin(r)}
                    if n == 0:
                        limits["hip_x"] = P.hip_x + bounds.min.X - x
                    if n == 4:
                        limits["knee_x"] = P.hip_x - P.leg.l_thigh * sin(t) + bounds.min.X - x
                        zmax = -P.leg.l_thigh * cos(t) + bounds.max.Z
                        lateral = max(abs(bounds.min.Y), abs(bounds.max.Y))
                        limits["knee_z"] = low - (zmax * cos(r) + lateral * sin(r))
                    axis = max(limits, key=limits.get)
                    yield {
                        "leg": name,
                        "part": prefix + key,
                        "zone": zone,
                        "axis": axis,
                        "lower_mm": limits[axis],
                    }

def lower_panel_limits(panel):
    """Bound the shank vs the part of any panel at or below the hip axis.

    Work in outward coordinates, before HAA. All four printed shanks have
    the same outward Y and pitch radii, including the two mirrored forks.
    For positive roll the lower half of the panel is entirely inboard.
    For non-positive roll bound the tip by projection and the fork by Z.
    """
    r = radians(max(map(abs, motion.HAA)))
    t = radians(max(map(abs, motion.THETA)))
    skin = panel.bounding_box()
    width = skin.max.Y - P.body.hip_y
    depth = -skin.min.Z
    if max(r, t) >= radians(90) or min(width, depth) <= 0:
        raise ValueError("check lower skin and angle intervals")
    shank = linkage.shank()
    bounds = shank.bounding_box()
    # Cut across the tapered transition. The fork is more inboard but
    # always below the panel during inward roll. Use the actual CAD on
    # either side of the cut so that an altered taper changes the bounds.
    split = -P.leg.fork_depth - 19
    xmin, ymin, zmin = bounds.min
    xmax, ymax, zmax = bounds.max
    if not (zmin < split < zmax and ymin > 0):
        raise ValueError("invalid shank split")
    tip = shank & box(xmin-1, xmax+1, ymin-1, ymax+1, zmin-1, split)
    radius = hypot(max(abs(xmin), abs(xmax)), max(abs(split), abs(zmax)))
    below = P.leg.l_thigh * cos(t) - radius
    if below <= 0:
        raise ValueError("fork must stay below the hip")
    angle = min(r, atan2(depth, width))
    return {
        "outward": ymin - width,
        "inward_fork": below * cos(r) - depth,
        "inward_tip": tip.bounding_box().min.Y - width * cos(angle) - depth * sin(angle),
    }

"""Frame datums, board mounts and removable service deck."""

from functools import cache

from build123d import Axis, Pos, Rot, fillet

from . import vendor as v
from .geom import COL, box, cut, cyl_y, cyl_z, fuse, group, named
from .params import P

SIGNS = (-1, 1)
DECK_GLANDS = {"W12": (-15, -44), "W19": (-70, 46)}
# Four feed couplers beside the integral cable tie eyes in the end walls.
FEEDS = {1: (105, 8.25), 2: (105, -8.25), 3: (-105, -8.25), 4: (-105, 8.25)}
FEED_Z = (9, 25, 41)
FEED_HALF_X, FEED_HALF_Y = 3.8, 6
DECK_X, DECK_Z = 34, 21.35
DECK_PORTS = tuple((s * DECK_X, t) for s in SIGNS for t in SIGNS)
SHORT_PORT = (DECK_X, -1)
# PDB1 ears share the upper insulating washers and M3 male posts.
COVER = [(60 * s, 76 * t) for s in SIGNS for t in SIGNS]
# The PD board sits below the Pi.  Both USB receptacles face +X.
PD_Z = 14.0
PI_Z = PD_Z + v.PD_PITCH
PI_BASE = Pos(75, -51, PD_Z) * Rot(0, 0, 90)
BOARDS = {
    "Pi": (PI_BASE * Pos(0, 0, v.PD_PITCH), v.rpi5, P.el.pi_holes, 2.5),
    "Hub": (Pos(-84, -25, 19), v.can_hub, P.el.hub_holes, 3),
    "IMU": (Pos(11.35, -12.8, 19) * Rot(0, 0, 90), v.imu, P.el.imu_holes, 2.5),
}


def board_point(board, xyz):
    return tuple((BOARDS[board][0] * Pos(*xyz)).position)


def board_mounts():
    for tag, (_, _, holes, d) in BOARDS.items():
        for n, point in enumerate(holes, 1):
            x, y, _ = board_point(tag, (*point, 0))
            yield f"{tag}_stand{n}", x, y, d


def rounded(x0, x1, y0, y1, z0, z1, r):
    raw = box(x0, x1, y0, y1, z0, z1)
    return fillet(raw.edges().filter_by(Axis.Z), r)


@cache
def deck():
    """Printed controller tray with integrated standoffs, lifted vertically."""
    plate = rounded(-85, 81, -56, 56, 10, 13, 5)
    holes = []
    raw = [plate]
    for x, s in DECK_PORTS:
        short = (x, s) == SHORT_PORT
        raw.append(rounded(x - 6, x + 6, (52 if short else 47) * s, 56.8 * s, 12.75, 24.65, 1.45))
        holes.append(cyl_y(4, (52.7 if short else 48.6) * s, 57 * s, x, DECK_Z))
    for x, y in DECK_GLANDS.values():
        holes.append(cyl_z(13, 8, 22, x, y))
    for name, x, y, d in board_mounts():
        if name.startswith("Pi_"):
            raw.append(cyl_z(6.5, 12.9, PD_Z, x, y))
            holes.append(cyl_z(2.9, 9, 15, x, y))
            continue
        dia = 8 if d == 3 else 7.2
        raw.append(cyl_z(dia, 12.9, 19, x, y))
        holes.append(cyl_z(4 if d == 3 else 3.6, 11.2, 20, x, y))
    for x, y in [(-52, -49), (2, -49), (0, 48), (-74, 0), (65, 37)]:
        for dx in (-4, 4):
            holes.append(cyl_z(4.5, 9, 14, x + dx, y))
    # Reliefs for weight, wiring and cooling.
    for x, y, w, h in [(-49, 0, 32, 30), (5, 27, 15, 11)]:
        holes.append(rounded(x - w / 2, x + w / 2, y - h / 2, y + h / 2, 9, 14, 4))
    # Keep only the four mounting ears under PD1. Free the component tails,
    # the slide switch and the bottom edge of the rigid USB-C bridge.
    holes.extend([
        rounded(17, 77, -43, 6, 9, 15, 2),
        rounded(28, 66, -50, 11, 9, 15, 2),
        box(76, 82, -46, -33, 9, 15),
    ])
    return cut(fuse(raw), holes)


def mount(x, y, d, low, high, thickness, bottom_screw, top_screw, top_thickness=1.6):
    """Round insulated spacer with both screws. Threads shown at nominal diameter."""
    bottom = low - thickness
    top = high + top_thickness
    if bottom_screw <= thickness or top_screw <= top_thickness or top - top_screw <= bottom + bottom_screw:
        raise ValueError("standoff screw stack")
    column = cyl_z(2 * d, low, high, x, y) - cyl_z(d, low - 1, high + 1, x, y)
    screws = fuse(
        [
            cyl_z(1.8 * d, bottom - 0.8 * d, bottom, x, y),
            cyl_z(d, bottom, bottom + bottom_screw, x, y),
            cyl_z(d, top - top_screw, top, x, y),
            cyl_z(1.8 * d, top, top + 0.8 * d, x, y),
        ]
    )
    return group("standoff", [named(column, "sleeve", COL["rotor"]), named(screws, "screws", COL["steel"])])

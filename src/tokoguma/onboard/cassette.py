"""Removable underbody pack. All measurements and locations in mm, Z up."""

from functools import cache

from build123d import Polygon, Pos

from ..body import SIGNS, rounded
from ..files import PRINT_MATERIAL, Part
from ..geom import COL, box, cut, fuse, group, named, prism_xz, prism_yz
from . import battery

# Maximum shell includes BMS and output fuse. W10 leads and the service plug are external.
SIZE = battery.LIMIT_MM
MASS_KG = battery.BUDGET_KG
BELTS = (-42, 42)
RUNNER_Z = -116
PASSAGE = (102, 32)
# Keep the connector forward of the tray. Pull the body half along +Y.
PLUG = (90, 0, -78)
OUTLET = (75, -48, -78)
CONTROL = (0, -60, -78)  # flush 28 x 16 mm supplier control area, below the floor


def section_yz(x1, x2, pts):
    return prism_yz(Polygon(*pts, align=None), x1, x2)


def section_xz(y1, y2, pts):
    return prism_xz(Polygon(*pts, align=None), y1, y2)


@cache
def battery_tray():
    # Supported on 6 mm plate with two open bottom channels. No screws or inserts.
    raw = [
        rounded(-83, 83, -59, 59, RUNNER_Z, -110, 6),
        rounded(-71, 71, -67.5, 67.5, RUNNER_Z, -110, 6),
    ]
    holes = []
    for s in SIGNS:
        raw += [
            rounded(77 * s, 83 * s, -50, 50, -111, -94, 2),
            rounded(-27, 27, 62 * s, 67.5 * s, -111, -94, 2),
        ]
        for t in SIGNS:
            raw.append(rounded(56 * t, 69 * t, 62 * s, 67.5 * s, -111, -65.75, 2))
            raw.append(
                section_xz(
                    63 * s,
                    66.5 * s,
                    [(29 * t, -110), (56 * t, -110), (56 * t, -96), (29 * t, -100)],
                )
            )
        # Draw the bottom edge in to provide a shin clearance through the return stroke.
        holes.append(
            section_yz(
                -80,
                80,
                [
                    (65.65 * s, -117),
                    (72 * s, -117),
                    (72 * s, -110.25),
                    (67.5 * s, -110.25),
                ],
            )
        )
    for x in BELTS:
        holes.append(box(x - 11, x + 11, -69, 69, -117, -114))
        for s in SIGNS:
            holes.append(rounded(x - 11, x + 11, 60.5 * s, 64.1 * s, -117, -108, 1.7))
    for x in (0, -16, 16):
        holes.append(rounded(x - 4, x + 4, -35, 35, -118, -108, 3.8))
    return cut(fuse(raw), holes)


def strap(x):
    return box(x - 9, x + 9, -62.5, 62.5, -115.5, -52.5) - box(x - 11, x + 11, -61, 61, -114, -54)


def plug(sign):
    """Two interlocked PP15/45 finger-proof poles. Positive faces +Z.

    Bound each half separately with the full unmated length. Test removal
    with this conservative envelope. Does not reproduce the contact recess.
    """
    x, y, z = PLUG
    return group(
        "PP15_45_FP",
        [
            named(box(x - 5.5, x + 5.5, y, y + sign * 25, z, z + 9), "1327FP_positive", COL["cable_pwr"]),
            named(box(x - 5.5, x + 5.5, y, y + sign * 25, z - 9, z), "1327G6FP_return", COL["conn_black"]),
        ],
    )


def moving():
    a, b, h = SIZE
    # Partition the maximum pack envelope without adding a protrusion or a second battery part.
    shape = box(-a / 2, a / 2, -b / 2, b / 2, -108, -108 + h)
    panel = Pos(*CONTROL) * box(-14, 14, 0, 1, -8, 8)
    x, y, z = (v / 2 for v in battery.INSTALLED_MM)
    # The listing describes an envelope, not the internal layout or retention.
    core = Pos(0, 0, -108 + h / 2) * box(-x, x, -y, y, -z, z)
    pack = group(
        "10S_max_body",
        [
            named(shape - panel - core, "pack_limit", COL["batt"]),
            named(core, "P45B_10S1P_20A_envelope", COL["batt"]),
            named(panel, "output_control_area", COL["conn_black"]),
        ],
    )
    parts = {
        "battery_tray": named(battery_tray().moved(Pos()), "battery_tray", COL["tray"]),
        "liner": named(box(-76, 76, -60, 60, -110, -108), "insulator", COL["rubber"]),
        "pack": pack,
        "pack_plug": plug(-1),
    }
    for j, u in enumerate(BELTS, 1):
        parts[f"belt{j}"] = named(strap(u), "webbing", COL["webbing"])
        parts[f"lock{j}"] = named(box(u - 12, u + 12, -70.5, -62.5, -91, -72), "buckle", COL["conn_black"])
        parts[f"pads{j}"] = named(
            fuse([box(u - 9, u + 9, s * 60, s * 61, -108, -58) for s in SIGNS]), "edge_pad", COL["rubber"]
        )
    return parts


def fixed():
    return {"dock": plug(1)}


def parts():
    return [
        Part(
            "battery_tray",
            battery_tray(),
            1,
            PRINT_MATERIAL,
            "底面を下。幅22のベルト溝の支持材を除去。ダミーで下抜きと脱落防止を確認",
            Pos(),
        ),
        Part(
            "liner", moving()["liner"], 1, "絶縁緩衝材 t2", "コード出口と保護パッドを現物合わせ", sheet=True
        ),
    ]

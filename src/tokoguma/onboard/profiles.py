"""Nominal installation solids for MISUMI 5 series. Dimensions in mm.

Centre axis is X. On the symmetric extrusion use Y,Z as section coordinates.
Model slot lips, oblique webs, root clearance and both tapped sections.
The radii on the slot nuts and the threads are installation envelopes.
"""

from functools import cache

from build123d import Axis, Polygon, Pos, Rot, fillet

from ..geom import COL, box, cut, cyl_x, cyl_z, group, named, prism_yz
from ..params import P

B = P.body
NUT_LENGTH = 8
SLOT_DEPTH = 6
NUT_RECESS = 1.2
NUT_HEIGHT = 4.1
LINE_G_MM = 0.5  # MISUMI HFS5-2020, nominal kg/m


@cache
def extrusion():
    if B.profile != 20 or B.rail_length < 50 or not 0 < B.end_engagement < B.tap_depth:
        raise ValueError("HFS5 length, section or end thread")
    h = B.x_in
    raw = box(-h, h, -10, 10, -10, 10)
    raw = fillet(raw.edges().filter_by(Axis.X), 1)
    slot = prism_yz(
        Polygon(
            (-3, 11),
            (3, 11),
            (3, 8),
            (6, 8),
            (6, 7),
            (3, 4),
            (-3, 4),
            (-6, 7),
            (-6, 8),
            (-3, 8),
            align=None,
        ),
        -h - 1,
        h + 1,
    )
    return cut(
        raw,
        [
            *(Rot(q, 0, 0) * slot for q in range(0, 360, 90)),
            cyl_x(4.2, -h - 1, h + 1),
            *(cyl_x(5, s * (h - B.tap_depth), s * (h + 1)) for s in (-1, 1)),
        ],
    )


@cache
def end_fix():
    """Front seat at X=118. Rz(180) for the rear. M5x16 through 4 mm and washer."""
    face = B.length / 2 - B.head_seat
    bore, od, thick = B.end_washer
    washer = cyl_x(od, face, face + thick) - cyl_x(bore, face - 1, face + thick + 1)
    tip = face + thick - B.end_screw
    bolt = cyl_x(5, tip, face + thick) + cyl_x(9.5, face + thick, face + thick + 2.75)
    return group(
        "M5_TPW",
        [
            named(washer, "M5_washer", COL["steel"]),
            named(bolt, "M5x16", COL["motor_face"]),
        ],
    )


def rail_set():
    for layer, z in (("upper", B.upper_z), ("lower", B.lower_z)):
        for side, y in (("left", B.rail_y), ("right", -B.rail_y)):
            key = f"{side}_{layer}"
            yield key + "_rail", named(Pos(0, y, z) * extrusion(), B.rail_code, COL["rotor"])
            for tag, a in (("front", 0), ("rear", 180)):
                yield f"{tag}_{key}_end", Pos(0, y, z) * Rot(0, 0, a) * end_fix()


@cache
def slot_blank(length):
    """Solid HNTJ5 section for the nut and for its full insertion path."""
    h = length / 2
    z = -NUT_RECESS
    lo = z - NUT_HEIGHT
    outline = Polygon(
        (-2.9, z),
        (2.9, z),
        (2.9, -2),
        (5, -2),
        (5, -2.7),
        (2.4, lo),
        (-2.4, lo),
        (-5, -2.7),
        (-5, -2),
        (-2.9, -2),
        align=None,
    )
    return prism_yz(outline, -h, h)


@cache
def slot_nut(d):
    """HNTJ5, slot opening at Z=0. Nominal shoulder bearing at -2."""
    if d not in (4, 5):
        raise ValueError(d)
    return slot_blank(NUT_LENGTH) - cyl_z(d, -SLOT_DEPTH - 1, 1)


@cache
def clamp():
    """M5x12, t1 washer and captive nut through two 3 mm lap tabs. Local +Z out."""
    height = 2 * B.lap_t
    seat = height + 1
    tip = seat - 12
    if not NUT_RECESS < -tip < SLOT_DEPTH:
        raise ValueError("Check M5 slot engagement and bottom clearance")
    washer = cyl_z(10, height, seat) - cyl_z(5.3, height - 1, seat + 1)
    bolt = cyl_z(5, tip, seat) + cyl_z(9.5, seat, seat + 2.75)
    return group(
        "lap_M5",
        [
            named(slot_nut(5).moved(Pos()), "HNTJ5-5", COL["brass"]),
            named(washer, "washer_t1", COL["steel"]),
            named(bolt, "M5x12", COL["steel"]),
        ],
    )


def clamps():
    for y, z in B.rail_axes:
        upper = z == B.upper_z
        face = z + (1 if upper else -1) * B.profile / 2
        at = Pos(0, y, face) * Rot(0, 0 if upper else 180, 0)
        yield f"clamp_{y:g}_{face:g}", at * clamp()

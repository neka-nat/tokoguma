"""Small geometry helpers on top of build123d (algebra mode)."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

from build123d import (
    Align,
    Box,
    Circle,
    Color,
    Compound,
    Cylinder,
    Location,
    Part,
    Plane,
    Polygon,
    Pos,
    Rectangle,
    Rot,
    Vector,
    extrude,
    make_hull,
)

CZ = (Align.CENTER, Align.CENTER, Align.MIN)
CC = (Align.CENTER, Align.CENTER, Align.CENTER)
MIN3 = (Align.MIN, Align.MIN, Align.MIN)

# z -> x  /  z -> y re-orientations for shapes built along +z
TO_X = Rot(0, 90, 0)
TO_Y = Rot(-90, 0, 0)

COL = {
    "frame": Color(0.259, 0.316, 0.355),     # printed body and vented screens
    "tray": Color(0.155, 0.208, 0.236),
    "webbing": Color(0.142, 0.174, 0.206),
    "deck": Color(0.145, 0.466, 0.421),
    "frame2": Color(0.93, 0.45, 0.10),       # accent (covers / lids)
    "motor": Color(0.13, 0.13, 0.15),
    "motor_face": Color(0.78, 0.79, 0.80),
    "rotor": Color(0.62, 0.64, 0.66),
    "steel": Color(0.72, 0.73, 0.75),
    "brass": Color(0.80, 0.62, 0.25),
    "pcb": Color(0.05, 0.25, 0.55),
    "pcb_black": Color(0.07, 0.07, 0.08),
    "pcb_green": Color(0.05, 0.40, 0.18),
    "conn": Color(0.95, 0.75, 0.10),
    "conn_black": Color(0.12, 0.12, 0.12),
    "batt": Color(0.05, 0.42, 0.45),
    "rubber": Color(0.08, 0.08, 0.08),
    "cable_pwr": Color(0.85, 0.15, 0.12),
    "cable_can": Color(0.95, 0.80, 0.10),
    "cable_usb": Color(0.2, 0.2, 0.85),
    "cable_aux": Color(0.15, 0.65, 0.25),
}


def cyl(d: float, h: float, z0: float = 0.0) -> Part:
    """Cylinder of diameter d along +z starting at z0."""
    return Pos(0, 0, z0) * Cylinder(d / 2, h, align=CZ)


def cyl_x(d: float, x0: float, x1: float, y: float = 0.0, z: float = 0.0) -> Part:
    return Pos(min(x0, x1), y, z) * (TO_X * Cylinder(d / 2, abs(x1 - x0), align=CZ))


def cyl_y(d: float, y0: float, y1: float, x: float = 0.0, z: float = 0.0) -> Part:
    return Pos(x, min(y0, y1), z) * (TO_Y * Cylinder(d / 2, abs(y1 - y0), align=CZ))


def cyl_z(d: float, z0: float, z1: float, x: float = 0.0, y: float = 0.0) -> Part:
    return Pos(x, y, min(z0, z1)) * Cylinder(d / 2, abs(z1 - z0), align=CZ)


def box(x0, x1, y0, y1, z0, z1) -> Part:
    """Axis-aligned box from explicit extents."""
    return Pos(min(x0, x1), min(y0, y1), min(z0, z1)) * Box(
        abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), align=MIN3
    )


def polar_xy(r: float, n: int, phase_deg: float = 0.0, span: float = 360.0) -> list[tuple[float, float]]:
    return [
        (r * math.cos(math.radians(phase_deg + i * span / n)), r * math.sin(math.radians(phase_deg + i * span / n)))
        for i in range(n)
    ]


def fuse(shapes: Iterable) -> Part:
    shapes = [s for s in shapes if s is not None]
    out = shapes[0]
    if len(shapes) > 1:
        out = out + shapes[1:]
    return out


def cut(base, tools: Iterable):
    tools = [t for t in tools if t is not None]
    return base - tools if tools else base


def frame(origin: Sequence[float], x_dir: Sequence[float], z_dir: Sequence[float]) -> Location:
    """Location that maps local (x, z) axes onto the given directions."""
    return Location(Plane(origin=Vector(*origin), x_dir=Vector(*x_dir), z_dir=Vector(*z_dir)))


def named(shape, label: str, color: Color | None = None):
    shape.label = label
    if color is not None:
        shape.color = color
    return shape


def group(label: str, children: Sequence) -> Compound:
    return Compound(label=label, children=[c for c in children if c is not None])


def hexagon(af: float, h: float, z0: float = 0.0) -> Part:
    """Hexagonal prism (across flats af) along +z."""
    from build123d import RegularPolygon, extrude

    return Pos(0, 0, z0) * extrude(RegularPolygon(af / 2, 6, major_radius=False), h)


def bbox_size(shape) -> tuple[float, float, float]:
    bb = shape.bounding_box()
    return (bb.size.X, bb.size.Y, bb.size.Z)


# ---------------------------------------------------------------------------
# 2-D profile -> prism helpers
# ---------------------------------------------------------------------------
# sketch (X, Y) -> (x, z); prism grows along world +y
_PLANE_XZ = Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
# sketch (X, Y) -> (y, z); prism grows along world +x
_PLANE_YZ = Plane(origin=(0, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))


def prism_xz(sketch, y0: float, y1: float):
    """Extrude a sketch drawn as (x, z) between world y0 and y1."""
    lo, hi = min(y0, y1), max(y0, y1)
    return _PLANE_XZ.location * (Pos(0, 0, -hi) * extrude(sketch, hi - lo, dir=(0, 0, 1)))


def prism_yz(sketch, x0: float, x1: float):
    """Extrude a sketch drawn as (y, z) between world x0 and x1."""
    lo, hi = min(x0, x1), max(x0, x1)
    return _PLANE_YZ.location * (Pos(0, 0, lo) * extrude(sketch, hi - lo, dir=(0, 0, 1)))


def prism_xy(sketch, z0: float, z1: float):
    lo, hi = min(z0, z1), max(z0, z1)
    return Pos(0, 0, lo) * extrude(sketch, hi - lo, dir=(0, 0, 1))


def disc(r: float, x: float = 0.0, y: float = 0.0):
    return Pos(x, y) * Circle(r)


def rect(x0: float, x1: float, y0: float, y1: float):
    return Pos(0.5 * (x0 + x1), 0.5 * (y0 + y1)) * Rectangle(abs(x1 - x0), abs(y1 - y0))


def hull(*sketches):
    edges = []
    for s in sketches:
        edges.extend(s.edges())
    return make_hull(edges)


def sector(r_in: float, r_out: float, a0: float, a1: float, n: int = 48):
    """Annular sector (angles in deg, CCW from +X) as a polygon sketch."""
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((r_out * math.cos(a), r_out * math.sin(a)))
    for i in range(n, -1, -1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((r_in * math.cos(a), r_in * math.sin(a)))
    return Polygon(*pts, align=None)


def pol(r: float, a_deg: float) -> tuple[float, float]:
    return (r * math.cos(math.radians(a_deg)), r * math.sin(math.radians(a_deg)))

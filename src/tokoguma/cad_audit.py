"""Read back the exported files independently of the modelling functions."""

import json
import struct
from collections import Counter

import ezdxf
from build123d import Axis, GeomType


def _point(xyz):
    return tuple(round(x, 5) for x in tuple(xyz)[:2])


def _segment(a, b, mid=None):
    return (*sorted((_point(a), _point(b))), None if mid is None else _point(mid))


def _cad(edge):
    if edge.geom_type == GeomType.LINE:
        return _segment(edge @ 0, edge @ 1)
    if edge.geom_type != GeomType.CIRCLE:
        raise ValueError("unexpected non-circular curve")
    if edge.is_closed:
        return (_point(edge.arc_center), round(edge.radius, 5))
    return _segment(edge @ 0, edge @ 1, edge @ 0.5)


def _drawing(entity):
    e = entity.dxf
    if entity.dxftype() == "LINE":
        return _segment(e.start, e.end)
    if entity.dxftype() == "CIRCLE":
        return (_point(entity.ocs().to_wcs(e.center)), round(e.radius, 5))
    if entity.dxftype() != "ARC":
        raise ValueError(entity.dxftype())
    angle = e.start_angle + (e.end_angle - e.start_angle) % 360 / 2
    return _segment(entity.start_point, entity.end_point, next(entity.vertices([angle])))


def drawing(path, obj):
    doc = ezdxf.readfile(path)
    top = obj.faces().filter_by(Axis.Z).sort_by(Axis.Z)[-1]
    expected = Counter(_cad(edge) for edge in top.edges())
    actual = Counter(_drawing(e) for e in doc.modelspace())
    if doc.units != ezdxf.units.MM or actual != expected:
        raise ValueError(f"DXF mismatch {path} {actual - expected} {expected - actual}")


def _glb(path):
    data = path.read_bytes()
    magic, version, size, n, kind = struct.unpack_from("<4sIII4s", data)
    if (magic, version, size, kind) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError(path)
    doc = json.loads(data[20 : 20 + n])
    if not doc["meshes"] or any("uri" in buf for buf in doc["buffers"]):
        raise ValueError(f"not a self-contained GLB: {path}")
    return doc

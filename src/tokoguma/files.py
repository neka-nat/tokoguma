"""Manufacturing files and review assemblies."""

from __future__ import annotations

import csv
import math
import struct
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

# A1 mini. Parts centred on the plate with room for a nominal 3 mm brim
# and a further 1 mm each side. Actual generated paths are checked separately.
BED = 180
BRIM = 3
EDGE = 1
PRINT_MATERIAL = "PETG 仮組み用 / PA12-CF 外注候補"


def check_bed(name, size):
    x, y, z = size
    if (
        not all(math.isfinite(d) and d > 0 for d in size)
        or max(x, y) + 2 * (BRIM + EDGE) > BED + 1e-5
        or z > BED + 1e-5
    ):
        raise ValueError(f"A1 mini bed envelope {name}: {size}")


def mesh_volume(path, *, normalize=False, expected_size=None):
    """Require two opposite uses per edge in a closed binary STL, in mm."""
    data = bytearray(path.read_bytes())
    record = struct.Struct("<12fH")
    if len(data) < 84 or len(data) != 84 + record.size * struct.unpack_from("<I", data, 80)[0]:
        raise ValueError(f"invalid binary STL {path}")
    edges = Counter()
    volume = 0.0
    lower, upper = [math.inf] * 3, [-math.inf] * 3
    for offset in range(84, len(data), record.size):
        row = record.unpack_from(data, offset)
        points = row[3:12]
        if normalize:
            # Transform round-off near the origin can split shared vertices
            # even after conversion to float32 (e.g. z=0 vs z=2e-14).
            points = tuple(0.0 if abs(x) < 1e-8 else x for x in points)
            record.pack_into(data, offset, *row[:3], *points, row[-1])
        a, b, c = points[:3], points[3:6], points[6:]
        edges.update(((a, b), (b, c), (c, a)))
        for i in range(3):
            lower[i] = min(lower[i], a[i], b[i], c[i])
            upper[i] = max(upper[i], a[i], b[i], c[i])
        volume += (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            + a[1] * (b[2] * c[0] - b[0] * c[2])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        ) / 6
    if any(a == b or n != 1 or edges[b, a] != 1 for (a, b), n in edges.items()):
        raise ValueError(f"non-manifold STL {path}")
    if not math.isfinite(volume) or volume <= 0 or abs(lower[2]) > 1e-6:
        raise ValueError(f"STL orientation or volume {path}")
    if expected_size is not None:
        size = [hi - lo for lo, hi in zip(lower, upper, strict=True)]
        check_bed(path, size)
        if any(abs(d - want) > 0.05 for d, want in zip(size, expected_size, strict=True)) or any(
            abs(upper[i] + lower[i]) > 0.05 for i in (0, 1)
        ):
            raise ValueError(f"STL print placement {path}: {lower} to {upper}")
    if normalize:
        path.write_bytes(data)
    return volume


def write_csv(path: Path, rows, columns=None):
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns or rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 7) if isinstance(v, float) else v for k, v in row.items()})


@dataclass(frozen=True)
class Part:
    name: str
    model: object
    qty: int
    material: str
    note: str
    bed: object = None  # print rotation, otherwise cut / machine
    sheet: bool = False  # planar through cuts only

    def print_shape(self):
        from build123d import Pos

        placed = self.bed * self.model
        b = placed.bounding_box()
        return Pos(-b.center().X, -b.center().Y, -b.min.Z) * placed

    def row(self, size=None):
        """Use the same stock orientation for the drawing and the parts list."""
        if size is None:
            shape = self.print_shape() if self.bed is not None else self.model
            size = shape.bounding_box().size
        return {
            "name": self.name,
            "qty": self.qty,
            "process": "print" if self.bed is not None else "cut",
            "material": self.material,
            "x_mm": size.X,
            "y_mm": size.Y,
            "z_mm": size.Z,
            "solid_cm3": self.model.volume / 1000,
            "note": self.note,
        }


def save_parts(directory: Path, parts: list[Part]):
    from build123d import Axis, ExportDXF, Pos, export_step, export_stl

    rows = []
    for part in parts:
        m = part.model
        if not m.is_valid or len(m.solids()) != 1 or m.volume <= 0:
            raise ValueError(f"invalid part {part.name}")
        printed = part.bed is not None
        folder = directory / "step/parts"
        folder.mkdir(parents=True, exist_ok=True)
        stem = folder / part.name
        if not export_step(m, stem.with_suffix(".step")):
            raise ValueError(stem)
        shape = part.print_shape() if printed else m
        size = shape.bounding_box().size
        if printed:
            stem = directory / "stl" / part.name
            stem.parent.mkdir(exist_ok=True)
            check_bed(part.name, size)
            if not export_stl(shape, stem.with_suffix(".stl"), tolerance=0.02, angular_tolerance=0.15):
                raise ValueError(stem)
            if not math.isclose(
                mesh_volume(stem.with_suffix(".stl"), normalize=True, expected_size=size),
                m.volume,
                rel_tol=0.001,
            ):
                raise ValueError(f"STL volume mismatch: {stem}")
        if part.sheet:
            stem = directory / "dxf" / part.name
            stem.parent.mkdir(exist_ok=True)
            top = m.faces().filter_by(Axis.Z).sort_by(Axis.Z)[-1]
            if abs(top.area * size.Z - m.volume) > 1e-4:
                raise ValueError(f"not a through-cut plate: {stem}")
            dxf = ExportDXF()
            dxf.add_shape(Pos(0, 0, -top.center().Z) * top)
            dxf.write(stem.with_suffix(".dxf"))
        rows.append(part.row(size))
    write_csv(directory / "bom/parts.csv", rows)


def unique_occurrences(model):
    """Avoid adding children N times to one shared XCAF assembly definition.

    build123d shallow placements share a TShape. Its XDE export traverses each
    occurrence, adding the same children to the same parent label. Detach only
    at export time so motion checks still use cached geometry.
    """
    from copy import deepcopy

    return deepcopy(model)


def save_assembly(directory: Path, name: str, assembly, *, step=True, step_path=None):
    from build123d import export_gltf, export_step

    directory.mkdir(parents=True, exist_ok=True)
    assembly = unique_occurrences(assembly)
    if step and not export_step(assembly, step_path or directory / f"{name}.step"):
        raise ValueError(name)
    if not export_gltf(
        assembly, str(directory / f"{name}.glb"), binary=True, linear_deflection=0.08, angular_deflection=0.3
    ):
        raise ValueError(name)

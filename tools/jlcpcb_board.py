"""KiCad 9 subprocess for export_jlcpcb.py. Operates on a private project copy."""

import json
import math
import sys
from pathlib import Path

import pcbnew as k


def xy(p):
    """Top view, absolute millimetres, as in KiCad's Gerber and POS exports."""
    return [round(p.x / 1e6, 6), round(-p.y / 1e6, 6)]


def bounds(fp, layer):
    """Bounding box of the actual drawing strokes, not the text or line weights.

    Retain circular bodies and courtyards at the sloped edges of PDB1.
    A polarity mark inside the outline does not change the body shape.
    """
    points = []
    circles = []
    for g in fp.GraphicalItems():
        if g.GetClass() != "PCB_SHAPE" or g.GetLayer() != layer:
            continue
        if g.GetShape() == k.SHAPE_T_CIRCLE:
            x, y = xy(g.GetCenter())
            radius = g.GetRadius() / 1e6
            circles.append([x, y, radius])
        elif g.GetShape() in (k.SHAPE_T_SEGMENT, k.SHAPE_T_RECT):
            points.extend((xy(g.GetStart()), xy(g.GetEnd())))
        elif g.GetShape() == k.SHAPE_T_POLY:
            # Keep the box alive while reading SWIG's borrowed vectors.
            box = g.GetBoundingBox()
            x, y = xy(box.GetOrigin())
            w, h = xy(box.GetSize())
            r = g.GetWidth() / 2e6
            points.extend(((x + r, y - r), (x + w - r, y + h + r)))
        else:
            raise ValueError(f"Unsupported package outline {fp.GetReference()}")
    if len(circles) == 1:
        x, y, radius = circles[0]
        if all(math.hypot(px - x, py - y) <= radius for px, py in points):
            return circles[0]
    for x, y, radius in circles:
        points.extend(((x - radius, y - radius), (x + radius, y + radius)))
    if not points:
        return None
    xs, ys = zip(*points)
    return [min(xs), min(ys), max(xs), max(ys)]


def component(fp):
    ref = fp.GetReference()
    front = fp.GetLayer() == k.F_Cu
    origin = xy(fp.GetPosition())
    body = bounds(fp, k.F_Fab if front else k.B_Fab)
    courtyard = bounds(fp, k.F_CrtYd if front else k.B_CrtYd)
    attr = fp.GetAttributes()
    surface = bool(attr & k.FP_SMD)
    if not courtyard or not body:
        raise ValueError(f"Missing package outline for {ref}")
    fields = {v.GetName(): v.GetText() for v in fp.GetFields()}
    return {
        "package": str(fp.GetFPID().GetLibItemName()), "value": fp.GetValue(),
        "number": fields.get("LCSC Part #", ""), "origin": origin,
        "layer": "Top" if front else "Bottom", "rotation": fp.GetOrientationDegrees() % 360,
        "mount": "SMD" if surface else "THT", "courtyard": courtyard, "body": body,
        "pin1": [xy(p.GetPosition()) for p in fp.Pads() if p.GetNumber() == "1"],
    }


def route_passages(board, destination):
    """Represent the 13 mm non-plated holes by routed inner contours, exactly once."""
    for ref, x, y in (("H9", 129, -144), ("H10", 160, -139)):
        fp = board.FindFootprintByReference(ref)
        (pad,) = fp.Pads()
        if (pad.GetAttribute() != k.PAD_ATTRIB_NPTH or pad.GetShape() != k.PAD_SHAPE_CIRCLE
                or xy(pad.GetPosition()) != [x, y] or xy(pad.GetDrillSize()) != [13, -13]
                or pad.GetPosition() != fp.GetPosition()):
            raise ValueError(f"Unexpected passage {ref}")
        circle = k.PCB_SHAPE(board)
        circle.SetShape(k.SHAPE_T_CIRCLE)
        circle.SetLayer(k.Edge_Cuts)
        circle.SetCenter(fp.GetPosition())
        circle.SetEnd(fp.GetPosition() + k.VECTOR2I(k.FromMM(6.5), 0))
        circle.SetWidth(k.FromMM(0.05))
        board.Add(circle)
        board.Remove(fp)
    if not k.SaveBoard(str(destination), board):
        raise OSError(destination)


def extract(pcb, target):
    if pcb.parent.resolve() == target.resolve():
        raise ValueError("Use a separate directory for the routing drawing")
    target.mkdir(exist_ok=True)
    board = k.LoadBoard(str(pcb))
    revision = {"PWR1": "0.5", "PDB1": "0.6"}[pcb.stem]
    if k.GetMajorMinorVersion() != "9.0" or board.GetTitleBlock().GetRevision() != revision:
        raise ValueError(f"Expected KiCad 9.0 and {pcb.stem} revision {revision}")
    edges = []
    for item in board.GetDrawings():
        if item.GetLayer() != k.Edge_Cuts:
            continue
        if item.GetClass() != "PCB_SHAPE" or item.GetShape() != k.SHAPE_T_SEGMENT:
            raise ValueError("Recheck the new board outline")
        edges.append([xy(item.GetStart()), xy(item.GetEnd())])
    parts = {}
    for fp in board.GetFootprints():
        if not fp.GetAttributes() & (k.FP_SMD | k.FP_THROUGH_HOLE):
            continue
        ref = fp.GetReference()
        if ref in parts or fp.IsDNP():
            raise ValueError(f"Duplicate or unpopulated footprint {ref}")
        if fp.GetFPIDAsString() == "Tokoguma:LeadPair_8":
            continue  # Direct wire lands. The parent checks the exact POS exclusions.
        parts[ref] = component(fp)
    vias = [[*xy(t.GetPosition()), t.GetDrillValue() / 1e6]
            for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    (target / "geometry.json").write_text(json.dumps({"edges": edges, "parts": parts, "vias": vias}))
    if pcb.stem == "PDB1":
        route_passages(board, target / pcb.name)


if __name__ == "__main__":
    extract(Path(sys.argv[1]), Path(sys.argv[2]))

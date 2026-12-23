"""Conventional STEP, STL and GLB output paths for the battery-powered robot."""

import json

from build123d import Pos, Rot, export_step

from .. import assembly as a
from .. import fixture, interfaces, leg
from ..files import save_assembly, save_parts, write_csv
from ..geom import COL, box, group, named
from ..kin import stand_pose
from . import assembly as ma
from . import profiles


def on_deck(name):
    return name.startswith(("Pi", "PD1", "Hub", "IMU", "deck"))


def frame_parts(frame):
    """Fixed housing, rails and fasteners, without board assemblies or hip shoes."""
    return {k: p for k, p in frame.items() if "_HAA_" not in k and not on_deck(k)}


def skeleton_parts(core):
    """Before the two printed halves are slid onto the four preloaded rails."""
    items = {}
    for key, part in core.items():
        if key.endswith("_rail"):
            items[key] = named(part.moved(Pos()), key, COL["frame2"])
        if key.startswith("clamp_"):
            nut = part.children[0]
            if nut.label != "HNTJ5-5":
                raise ValueError(key)
            items[key + "_nut"] = nut.moved(part.location)
    return items


def exploded_parts(core):
    """Separate the two identical halves, deck and tray along their assembly axes."""
    parts = {}
    for key, part in core.items():
        end = 1 if key.startswith("front") else -1
        if key.endswith("_rail"):
            parts[key] = named(part.moved(Pos()), key, COL["frame2"])
        elif key.startswith("clamp_"):
            parts[key] = group(key, [
                part.location * Pos(0, 0, dz) * piece
                for dz, piece in zip((15, 27, 38), part.children, strict=True)
            ])
        elif key.startswith("pdb_insert"):
            x = part.bounding_box().center().X
            parts[key] = Pos(126 if x > 0 else -126, 0, 0) * part
        elif key.endswith("_body"):
            parts[key] = Pos(end * 126, 0, 0) * part
        elif key.endswith("_end"):
            parts[key] = Pos(end * 151, 0, 0) * part
        elif key == "battery_tray":
            parts[key] = Pos(0, 0, -47) * part
        elif on_deck(key):
            parts[key] = Pos(0, 0, 120) * part
        else:
            raise ValueError(f"Missing exploded placement for {key}")
    return parts


def trial_exploded(frame):
    """Two cropped lengths for display only. Test fit with the full-length stock."""
    front, rear = fixture.frame_coupons()
    items = [
        named(Pos(38, 0, 0) * front.model, "J05", COL["deck"]),
        named(Pos(-38, 0, 0) * Rot(0, 0, 180) * rear.model, "J06", COL["frame"]),
    ]
    for layer, face in (("upper", 53), ("lower", -46)):
        bar = frame[f"left_{layer}_rail"] & box(-35, 35, 54, 81, -50, 56)
        items.append(named(bar, "HFS5", COL["frame2"]))
        stack = frame[f"clamp_{profiles.B.rail_y:g}_{face}"]
        items.extend(
            stack.location * Pos(0, 0, dz) * piece
            for dz, piece in zip((10, 18, 26), stack.children, strict=True)
        )
    return group("frame_trial", items)


def views():
    units = ma.units()
    frame = units["frame"]
    bare = {k: q for k, q in frame.items() if not on_deck(k)}
    core = frame_parts(frame)
    mechanical = core | {"deck": frame["deck"], "battery_tray": units["cassette"]["battery_tray"]}
    mechanical.update({k: p for k, p in frame.items() if k.startswith("deck_fix_")})

    def view(title, parts, z=0):
        return ma.subassembly(title, parts, Pos(0, 0, z))

    yield "robot", ma.robot()
    yield "body", group("body", [view(k, u) for k, u in units.items()])
    yield "chassis", view("chassis", mechanical)
    yield "skeleton", view("skeleton", skeleton_parts(core))
    yield "chassis_exploded", view("chassis_exploded", exploded_parts(mechanical))
    yield "leg_module", ma.subassembly("leg_FL", leg.local(*stand_pose(ma.HEIGHT)))
    yield "body_open", view("deck", frame | units["power"] | units["cassette"] | units["battery_mounts"])
    yield "robot_open", ma.robot(with_lids=False)
    yield "robot_crouch", ma.robot(a.Pose.stand(270))
    yield "battery", view("cassette", units["cassette"])
    yield "lower", view("lower", bare | units["power"])
    # Apply each board's installed offset to its children. A non-identity
    # root creates an extra single-child assembly on STEP round trip.
    for key, unit in (("PWR1", "power"), ("PDB1", "electronics")):
        board = units[unit][key]
        yield key.lower(), group(key, [piece.moved(board.location) for piece in board.children])
    yield "spreader", view("radiator", units["radiator"])
    yield (
        "layers",
        group(
            "service_units",
            [
                view("cassette", units["cassette"], -55),
                view("frame", bare | units["power"] | units["battery_mounts"]),
                view("deck", {k: v for k, v in frame.items() if k not in bare}, 65),
                view("pdb1", units["columns"] | units["electronics"], 100),
                view("radiator", units["radiator"], 135),
                view("operator", units["cover"], 165),
            ],
        ),
    )


STEPS = {
    "robot": "tokoguma_assembly",
    "body": "body",
    "chassis": "chassis",
    "skeleton": "skeleton",
    "leg_module": "leg_module_left",
    "battery": "cassette",
    "pwr1": "pwr1_module",
    "pdb1": "pdb1_module",
    "spreader": "radiator_module",
}


def save_profile(out):
    """Centred supplier reference for fit and FEM. Never include in custom parts."""
    catalog = out / "step/purchased"
    catalog.mkdir(parents=True, exist_ok=True)
    dest = catalog / f"{profiles.B.rail_code}.step"
    if not export_step(profiles.extrusion(), dest):
        raise ValueError(dest)


def save_rod_jig(directory):
    """The gauge is machined, so there is no print mesh for the bench viewer."""
    plate = named(Pos(0, 0, 0) * fixture.rod_jig(), "J02", COL["steel"])
    save_assembly(directory, "J02", group("rod_jig", [plate]), step=False)


def build_cad(out):
    save_profile(out)
    save_parts(out, ma.parts())
    save_parts(out / "tooling", fixture.parts())
    save_rod_jig(out / "tooling/glb")
    save_assembly(
        out / "tooling/glb",
        "frame_trial",
        trial_exploded(ma.units()["frame"]),
        step=False,
    )
    write_csv(out / "bom" / "machining.csv", interfaces.machining())
    print("Individual parts exported", flush=True)
    expected = {}
    for name, model in views():
        solids = model.solids()
        expected[name] = {
            "solids": len(solids),
            "volume_mm3": sum(q.volume for q in solids),
            "leaves": sum(1 for q in model.descendants if not q.children),
        }
        destination = out / "step" / (STEPS[name] + ".step") if name in STEPS else None
        save_assembly(out / "glb", name, model, step=destination is not None, step_path=destination)
        print("Exported", name, expected[name], flush=True)
    (out / "bom/assemblies.json").write_text(json.dumps(expected, indent=2) + "\n")

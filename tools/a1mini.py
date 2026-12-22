"""Make editable A1 mini projects. Re-open and slice in a temporary directory.

The main project keeps one part per plate with repeat counts from the BOM.
The left-front project uses one copy of each of its six parts and coupons.
The frame trial groups the same J05 and J06 on one bed, preserving both print
orientations. No machine connection or sliced job is part of the deliverable.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.dom import minidom
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from PIL import Image, ImageDraw

from tokoguma.files import BED, BRIM, EDGE, check_bed, mesh_volume, write_csv

ORDER = (
    "J04",
    "J03",
    "yoke_in_L",
    "yoke_out",
    "thigh",
    "shank_L",
    "yoke_in_R",
    "shank_R",
    "body_half",
    "deck",
    "battery_tray",
    "J05",
    "J06",
)
SUPPORT = {"yoke_in_L", "yoke_in_R", "thigh", "body_half", "battery_tray"}
FIVE_WALLS = {"body_half", "J05", "J06"}
MACHINE = "Bambu Lab A1 mini 0.4 nozzle"
PROCESS = "0.20mm Standard @BBL A1M"
FILAMENT = "Generic PETG @BBL A1M"
SETTINGS = {
    "brim_type": "outer_only",
    "brim_width": str(BRIM),
    "wall_loops": "4",
    "sparse_infill_density": "35%",
    "sparse_infill_pattern": "gyroid",
    # Retain regular solid infill in narrow zones, including the tie slots.
    "detect_narrow_internal_solid_infill": "0",
    "bottom_shell_layers": "5",
    "top_shell_layers": "5",
    "enable_support": "1",
    "support_on_build_plate_only": "1",
    "support_type": "normal(auto)",
    "curr_bed_type": "Textured PEI Plate",
}
PROJECT = "tokoguma-a1-mini.3mf"
TRIAL = "tokoguma-J05-J06.3mf"
LEG = "tokoguma-FL-A1-mini.3mf"
LEG_ORDER = ORDER[:6]
# Local plate coordinates. The two pieces have identical bed orientations. Separate along Y.
TRIAL_CENTRES = {"J05": (90, 58), "J06": (90, 122)}


def inventory(root):
    items = {}
    for folder in (root / "tooling", root):
        with (folder / "bom/parts.csv").open(encoding="utf-8-sig", newline="") as stream:
            for part in csv.DictReader(stream):
                if part["process"] != "print":
                    continue
                name = part["name"]
                if name in items or name not in ORDER:
                    raise ValueError(f"Unexpected part {name}")
                path = folder / "stl" / f"{name}.stl"
                dims = [float(part[f"{axis}_mm"]) for axis in "xyz"]
                check_bed(name, dims)
                volume = mesh_volume(path, expected_size=dims)
                if not math.isclose(volume, float(part["solid_cm3"]) * 1000, rel_tol=0.001):
                    raise ValueError(f"Unexpected mesh volume {name}")
                items[name] = (path, int(part["qty"]), dims)
    if set(items) != set(ORDER):
        raise ValueError("Incomplete STL inventory. Run tokoguma build and audit first.")
    return items


def profile(directory, name):
    """The CLI needs the full stock presets, including shared defaults."""
    item = json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
    parent = item.pop("inherits", None)
    settings = profile(directory, parent) if parent else {}
    for include in item.pop("include", []):
        settings.update(profile(directory, include))
    return settings | item


def studio(command, directory, *args):
    directory.mkdir(exist_ok=True)
    completed = subprocess.run(
        [str(command), "--outputdir", str(directory), *map(str, args)],
        cwd=directory,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        check=False,
    )
    result = directory / "result.json"
    data = json.loads(result.read_text(encoding="utf-8")) if result.exists() else {}
    if completed.returncode or data.get("return_code") != 0 or "ZFiller:" in completed.stdout:
        raise RuntimeError(f"{data.get('error_string', 'Studio failed')}\n{completed.stdout[-2000:]}")
    return data


def thumbnail(placements, size):
    """Plan view from the print mesh, including holes. Works on headless hosts."""
    picture = Image.new("RGB", (size, size), "#23313b")
    draw = ImageDraw.Draw(picture)
    dtype = [("n", "<f4", 3), ("p", "<f4", (3, 3)), ("a", "<u2")]
    for stl, x, y in placements:
        facets = np.fromfile(stl, dtype=dtype, offset=84)
        upward = facets["p"][facets["n"][:, 2] > 0]
        heights = upward[:, :, 2].mean(axis=1)
        coords = (upward[:, :, :2] / BED * [1, -1] + [x / BED, 1 - y / BED]) * size
        highest = heights.max()
        for i in heights.argsort():
            c = int(95 * heights[i] / highest)
            draw.polygon(coords[i].ravel().tolist(), fill=(65 + c, 131 + c, 143 + c))
    out = io.BytesIO()
    picture.save(out, "PNG")
    return out.getvalue()


def metadata(node, key):
    return next(n for n in node.getElementsByTagName("metadata") if n.getAttribute("key") == key)


def organize(source, destination, items, layout):
    """Keep Studio's meshes, UUIDs and presets, replacing the automatic nesting."""
    model = "3D/3dmodel.model"
    config = "Metadata/model_settings.config"
    sequence = "Metadata/filament_sequence.json"
    with ZipFile(source) as archive:
        data = {n: archive.read(n) for n in archive.namelist() if not n.startswith("Metadata/plate_")}
    if any(n.lower().endswith(".gcode") for n in data):
        raise ValueError("Expected an unsliced project")
    scene = minidom.parseString(data[model])
    doc = minidom.parseString(data[config])
    root = doc.documentElement
    objects = {
        Path(metadata(o, "name").getAttribute("value")).stem: o for o in doc.getElementsByTagName("object")
    }
    build = {o.getAttribute("objectid"): o for o in scene.getElementsByTagName("item")}
    refs = {
        metadata(i, "object_id").getAttribute("value"): i for i in doc.getElementsByTagName("model_instance")
    }
    parts = [key for plate in layout for key in plate]
    # Studio may leave objects unassigned when the initial group exceeds one bed.
    # Promote only existing build items. Each item is verified again after slicing.
    if set(objects) != set(parts) or len(build) != len(parts) or not refs.keys() <= build.keys():
        raise ValueError("Studio changed the object list")
    used = {int(metadata(e, "identify_id").getAttribute("value")) for e in refs.values()}
    for oid in sorted(build.keys() - refs.keys()):
        instance = doc.createElement("model_instance")
        ident = max(used, default=0) + 1
        used.add(ident)
        for key, value in (("object_id", oid), ("instance_id", "0"), ("identify_id", str(ident))):
            entry = doc.createElement("metadata")
            entry.setAttribute("key", key)
            entry.setAttribute("value", value)
            instance.appendChild(entry)
        refs[oid] = instance
    if {obj.getAttribute("id") for obj in objects.values()} != set(build):
        raise ValueError("Studio changed the object list")
    plates = list(doc.getElementsByTagName("plate"))
    template = plates[0].cloneNode(True)
    for plate in plates:
        root.removeChild(plate)
    for child in list(template.getElementsByTagName("model_instance")):
        template.removeChild(child)
    for name in parts:
        obj = objects[name]
        overrides = {} if name in SUPPORT else {"enable_support": "0"}
        if name in FIVE_WALLS:
            overrides["wall_loops"] = "5"
        if name == "battery_tray":
            # Close the support interface under the 22 mm strap channels.
            overrides["support_interface_spacing"] = "0.2"
        for key, value in overrides.items():
            option = doc.createElement("metadata")
            option.setAttribute("key", key)
            option.setAttribute("value", value)
            obj.insertBefore(option, obj.getElementsByTagName("part")[0])
    columns = math.ceil(math.sqrt(len(layout)))
    for i, centres in enumerate(layout):
        instance = template.cloneNode(True)
        label = " + ".join(f"{key} x{items[key][1]}" for key in centres)
        metadata(instance, "plater_id").setAttribute("value", str(i + 1))
        metadata(instance, "plater_name").setAttribute("value", label)
        root.insertBefore(instance, root.getElementsByTagName("assemble")[0])
        placements = []
        for name, (u, v) in centres.items():
            oid = objects[name].getAttribute("id")
            instance.appendChild(refs[oid])
            # Studio's plates form a square grid with a 20% gutter.
            x = u + BED * 1.2 * (i % columns)
            y = v - BED * 1.2 * (i // columns)
            build[oid].setAttribute("transform", f"1 0 0 0 1 0 0 0 1 {x:g} {y:g} 0")
            placements.append((items[name][0], u, v))
        for suffix, size in (("", 512), ("_small", 128)):
            data[f"Metadata/plate_{i + 1}{suffix}.png"] = thumbnail(placements, size)
    data[model] = scene.toxml(encoding="utf-8")
    data[config] = doc.toxml(encoding="utf-8")
    default = json.loads(data[sequence])["plate_1"]
    data[sequence] = json.dumps({f"plate_{i + 1}": default for i in range(len(layout))})
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        for path, content in data.items():
            archive.writestr(path, content)


def extrema(a, b, x, y, cmd, params, angle=0):
    """Endpoints and arc extrema along two axes, optionally rotated in the plate."""
    yield a, b
    yield x, y
    if cmd not in ("G2", "G3"):
        return
    cx, cy = a + params.get("I", 0), b + params.get("J", 0)
    radius = math.hypot(a - cx, b - cy)
    if not radius:
        raise ValueError("Expected a non-zero IJ arc")
    sign = 1 if cmd == "G3" else -1
    start = math.atan2(b - cy, a - cx)
    end = math.atan2(y - cy, x - cx)
    sweep = (sign * (end - start)) % math.tau or math.tau
    for i in range(4):
        direction = angle + i * math.pi / 2
        if (sign * (direction - start)) % math.tau <= sweep:
            yield cx + radius * math.cos(direction), cy + radius * math.sin(direction)


def crosses_thigh_pocket(segment, width):
    """Bounding rectangle of the laid bead in the 45° thigh frame."""
    points = list(extrema(*segment, angle=math.pi / 4))
    # The entire void is within ±5.5 mm across and ±75 mm along the arm.
    across = [(x + y - BED) / math.sqrt(2) for x, y in points]
    along = [(x - y) / math.sqrt(2) for x, y in points]
    for coords, half in ((across, 5.5), (along, 75)):
        if max(coords) < -half - width / 2 or min(coords) > half + width / 2:
            return False
    return True


def extrusions(path):
    """Read laid beads between the first layer change and the custom end code."""
    width = None
    x = y = math.inf
    layer, height = 0, 0
    feature = ""
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.startswith("; CHANGE_LAYER"):
                layer += 1
            elif not layer:
                continue
            elif line.startswith("; Z_HEIGHT: "):
                height = float(line.split(": ")[1])
            elif line.startswith("; FEATURE: "):
                feature = line.split(": ")[1].strip()
                if feature == "Custom":
                    break
            elif line.startswith("; LINE_WIDTH: "):
                width = float(line.split(": ")[1])
            elif line.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
                words = line.split(";")[0].split()
                params = {v[0]: float(v[1:]) for v in words[1:] if v[0] in "XYIJE"}
                a, b = x, y
                x, y = params.get("X", x), params.get("Y", y)
                if params.get("E", 0) <= 0 or not ({"X", "Y"} & params.keys()):
                    continue
                if not width or not all(map(math.isfinite, (a, b, x, y, width))):
                    raise ValueError(f"Unknown line width or placement in {path}")
                yield layer, height, feature, width, (a, b, x, y, words[0], params)


def edge_clearance(path, *, thigh=False):
    """Check brim and first-layer lines, plus any support inside the closed thigh."""
    height = 0
    margin = math.inf
    brim = False
    for layer, height, feature, width, segment in extrusions(path):
        if layer > 1 and (not thigh or height > 14):
            break
        if layer == 1:
            brim |= feature == "Brim"
            for u, v in extrema(*segment):
                margin = min(margin, min(u, v, BED - u, BED - v) - width / 2)
        if thigh and feature.startswith("Support") and height > 4 and crosses_thigh_pocket(segment, width):
            raise ValueError(f"Support in closed thigh pocket at Z={height} in {path}")
    if thigh and height <= 14:
        raise ValueError(f"Missing thigh roof in {path}")
    if not brim or not math.isfinite(margin) or margin < EDGE:
        raise ValueError(f"Missing brim or insufficient first layer margin in {path}: {margin}")
    return margin


def trial_clearance(path):
    """Measure the Y gap across all layers and reject support on either half."""
    left, right = TRIAL_CENTRES["J05"][1], TRIAL_CENTRES["J06"][1]
    split = (left + right) / 2
    brims, supports = set(), set()
    for layer, _, feature, width, segment in extrusions(path):
        ys = [y for _, y in extrema(*segment)]
        lo, hi = min(ys) - width / 2, max(ys) + width / 2
        if hi < split:
            name = "J05"
            left = max(left, hi)
        elif lo > split:
            name = "J06"
            right = min(right, lo)
        else:
            raise ValueError(f"Extrusion across the trial gap on layer {layer}")
        if layer == 1 and feature == "Brim":
            brims.add(name)
        if feature.startswith("Support"):
            supports.add(name)
    if brims != set(TRIAL_CENTRES) or supports or right - left < 1:
        raise ValueError(f"Unexpected trial brims {brims} or supports {supports}")
    return right - left


def slice_project(project, folder, command):
    config = folder / "settings.json"
    result = studio(command, folder, "--export-settings", config, "--slice", "0", project)
    settings = json.loads(config.read_text(encoding="utf-8"))
    expected = SETTINGS | {
        "printer_settings_id": MACHINE,
        "nozzle_diameter": ["0.4"],
        "filament_type": ["PETG"],
        "filament_settings_id": [FILAMENT],
        "print_settings_id": PROCESS,
        "layer_height": "0.2",
        "print_sequence": "by layer",
    }
    for key, value in expected.items():
        if settings.get(key) != value:
            raise ValueError(f"Unexpected {key} after reloading 3MF: {settings.get(key)}")
    return result["sliced_plates"]


def verify(project, items, temp, command, order=ORDER):
    folder = temp / "check"
    plates = slice_project(project, folder, command)
    for index, (name, plate) in enumerate(zip(order, plates, strict=True), 1):
        (obj,) = plate["objects"]
        n = plate["id"]
        path, qty, dims = items[name]
        bounds = obj["bbox"]
        if n != index or obj["name"] != path.name or plate["warning_message"]:
            raise ValueError(f"Unexpected plate {n}: {obj['name']} {plate['warning_message']}")
        for d, key in zip(dims, ("width", "depth", "height"), strict=True):
            if not math.isclose(d, bounds[key], abs_tol=0.05):
                raise ValueError(f"{name} {key} changed while importing")
        support = plate["feature_type_times"].get("Support", 0) > 0
        if support != (name in SUPPORT):
            raise ValueError(f"Unexpected support on plate {n}")
        job = folder / f"plate_{n}.gcode"
        margin = edge_clearance(job, thigh=name == "thigh")
        (filament,) = plate["filaments"]
        yield {
            "plate": n,
            "name": name,
            "qty": qty,
            "support_on_bed": int(support),
            "walls": 5 if name in FIVE_WALLS else 4,
            "first_layer_edge_mm": round(margin, 2),
            "g_each": round(filament["total_used_g"], 2),
            "minutes_each": round(plate["total_predication"] / 60),
        }


def verify_trial(project, items, temp, command):
    folder = temp / "check-trial"
    (plate,) = slice_project(project, folder, command)
    objects = {o["name"]: o["bbox"] for o in plate["objects"]}
    if plate["warning_message"] or len(plate["objects"]) != len(TRIAL_CENTRES):
        raise ValueError(f"Unexpected trial plate: {plate['warning_message']}")
    for name, (x, y) in TRIAL_CENTRES.items():
        path, qty, (w, d, h) = items[name]
        box = objects[path.name]
        expected = (x - w / 2, y - d / 2, 0, w, d, h)
        actual = [box[k] for k in ("x", "y", "z", "width", "depth", "height")]
        if qty != 1 or not np.allclose(actual, expected, atol=0.05):
            raise ValueError(f"Unexpected trial placement: {name} {box}")
    job = folder / "plate_1.gcode"
    (filament,) = plate["filaments"]
    return {
        "grams": round(filament["total_used_g"], 2),
        "minutes": round(plate["total_predication"] / 60),
        "edge_mm": round(edge_clearance(job), 2),
        "gap_mm": round(trial_clearance(job), 2),
    }


def export_project(project, layout, items, temp, command):
    folder = temp / project.stem
    studio(
        command,
        folder,
        "--load-settings",
        f"{temp}/machine.json;{temp}/process.json",
        "--load-filaments",
        temp / "filament.json",
        "--orient",
        "0",
        "--arrange",
        "0",
        "--export-3mf",
        "stock.3mf",
        *(items[k][0] for plate in layout for k in plate),
    )
    organize(folder / "stock.3mf", project, items, layout)


def make_project(root, temp, command, profiles):
    items = inventory(root)
    for kind, preset in (("machine", MACHINE), ("process", PROCESS), ("filament", FILAMENT)):
        cfg = profile(profiles / kind, preset)
        if kind == "process":
            cfg.update(SETTINGS)
        (temp / f"{kind}.json").write_text(json.dumps(cfg), encoding="utf-8")
    export_project(temp / TRIAL, [TRIAL_CENTRES], items, temp, command)
    trial = verify_trial(temp / TRIAL, items, temp, command)
    singles = [{key: (BED / 2, BED / 2)} for key in ORDER]
    export_project(temp / PROJECT, singles, items, temp, command)
    report = list(verify(temp / PROJECT, items, temp, command))
    # The bench prints one of each coupon and left-front part, irrespective of
    # the repeat count on the full robot. Re-slice this exact six-plate file.
    loose = {key: (items[key][0], 1, items[key][2]) for key in LEG_ORDER}
    export_project(temp / LEG, singles[: len(LEG_ORDER)], loose, temp, command)
    leg_work = temp / "leg"
    leg_work.mkdir()
    leg_report = list(verify(temp / LEG, loose, leg_work, command, LEG_ORDER))
    # These six estimates travel separately from the 13-plate project.
    # Bind them to the exact project just sliced and the original print meshes.
    project_hash = hashlib.sha256((temp / LEG).read_bytes()).hexdigest()
    for row in leg_report:
        source = loose[row["name"]][0]
        row["project_sha256"] = project_hash
        row["stl_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    write_csv(root / "bom/a1-mini.csv", report)
    write_csv(root / "tooling/bom/frame-trial.csv", [trial])
    write_csv(root / "tooling/bom/FL-print.csv", leg_report)
    shutil.copyfile(temp / PROJECT, root / PROJECT)
    shutil.copyfile(temp / TRIAL, root / "tooling" / TRIAL)
    shutil.copyfile(temp / LEG, root / "tooling" / LEG)
    print(f"{len(report)} plates sliced locally. Fit check only. {root / PROJECT}")
    print(f"{len(leg_report)} single-leg plates sliced. {root / 'tooling' / LEG}")
    print(f"Combined frame trial: {trial} {root / 'tooling' / TRIAL}")
    return trial


def publish(root, docs, trial):
    """Keep the file:// preview in sync without local fetches or a web server."""
    page = docs / "shell.html"
    start = '<script type="text/csv" id="slices">'
    before, old = page.read_text(encoding="utf-8").split(start)
    _, after = old.split("</script>", 1)
    report = root / "bom/a1-mini.csv"
    table = report.read_text(encoding="utf-8-sig")
    # The preview uses the same four columns as the project, in plate order.
    with ZipFile(root / PROJECT) as archive:
        grid = Image.new("RGB", (4 * 512, math.ceil(len(ORDER) / 4) * 512))
        for i in range(len(ORDER)):
            picture = archive.read(f"Metadata/plate_{i + 1}.png")
            grid.paste(Image.open(io.BytesIO(picture)), (i % 4 * 512, i // 4 * 512))
    grid.save(docs / "img/a1-mini.png", optimize=True)
    with ZipFile(root / "tooling" / TRIAL) as archive:
        (docs / "img/frame_trial_plate.png").write_bytes(archive.read("Metadata/plate_1.png"))
    marker = '<script type="application/json" id="trial-slice">'
    prefix, old = after.split(marker)
    _, rest = old.split("</script>", 1)
    page.write_text(
        f"{before}{start}\n{table}</script>{prefix}{marker}{json.dumps(trial)}</script>{rest}",
        encoding="utf-8",
    )
    shutil.copyfile(root / PROJECT, docs / PROJECT)
    shutil.copyfile(root / "tooling" / TRIAL, docs / TRIAL)
    shutil.copyfile(report, docs / report.name)
    shutil.copyfile(root / "tooling/bom/frame-trial.csv", docs / "frame-trial.csv")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path("out/main"))
    parser.add_argument(
        "--studio", required=True, type=Path, help="Bambu Studio executable or Linux AppImage"
    )
    parser.add_argument("--profiles", type=Path, help="resources/profiles/BBL inside the application")
    parser.add_argument(
        "--publish", action="store_true", help="Update the project, CSV and preview in docs/main"
    )
    args = parser.parse_args()
    with TemporaryDirectory(prefix="tokoguma-slice-") as folder:
        temp = Path(folder)
        command = args.studio.resolve()
        profiles = args.profiles
        if command.suffix == ".AppImage":
            subprocess.run([command, "--appimage-extract"], cwd=temp, stdout=subprocess.DEVNULL, check=True)
            command = temp / "squashfs-root/AppRun"
            profiles = command.parent / "resources/profiles/BBL"
        if not profiles:
            parser.error("Supply --profiles for a non-AppImage executable")
        trial = make_project(args.root.resolve(), temp, command, profiles)
    if args.publish:
        publish(args.root, Path(__file__).resolve().parents[1] / "docs/main", trial)


if __name__ == "__main__":
    main()

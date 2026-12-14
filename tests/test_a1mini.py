"""Offline regression checks for the editable A1 mini project and its preview."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
from build123d import CenterOf
from PIL import Image

from tokoguma import fixture
from tokoguma.onboard import assembly, audit
from tools import a1mini as mini

DOCS = Path(__file__).resolve().parents[1] / "docs/main"


def options(node):
    return {entry.get("key"): entry.get("value") for entry in node.findall("metadata")}


class ProjectTests(unittest.TestCase):
    def test_plate_inventory_and_preview(self):
        parts = {p.name: p for p in assembly.parts() + fixture.parts() if p.bed is not None}
        table = DOCS / "a1-mini.csv"
        rows = audit.rows(table)
        self.assertEqual([r["name"] for r in rows], list(mini.ORDER))
        self.assertEqual(set(parts), set(mini.ORDER))
        self.assertEqual(sum(int(r["qty"]) for r in rows), 24)
        self.assertEqual([r["name"] for r in rows[8:]], ["body_half","deck","battery_tray","J05","J06"])
        self.assertEqual(rows[8]["qty"], "2")
        for coupon in rows[11:]:
            self.assertEqual(rows[8]["walls"], coupon["walls"])
            self.assertEqual(coupon["support_on_bed"], "0")
            self.assertEqual(coupon["qty"], "1")
            self.assertLess(float(coupon["g_each"]), float(rows[8]["g_each"]))
        self.assertIn(table.read_text("utf-8-sig"), (DOCS / "shell.html").read_text("utf-8"))
        with ZipFile(DOCS / mini.PROJECT) as z, Image.open(DOCS / "img/a1-mini.png") as grid:
            self.assertIsNone(z.testzip())
            self.assertFalse(any(p.lower().endswith(".gcode") for p in z.namelist()))
            settings = json.loads(z.read("Metadata/project_settings.config"))
            self.assertEqual(settings["printer_settings_id"], mini.MACHINE)
            self.assertEqual(settings["filament_settings_id"], [mini.FILAMENT])
            self.assertEqual(settings["print_settings_id"], mini.PROCESS)
            for key, value in mini.SETTINGS.items():
                self.assertEqual(settings[key], value, key)
            cfg = ET.fromstring(z.read("Metadata/model_settings.config"))
            scene = ET.fromstring(z.read("3D/3dmodel.model"))
            self.assertEqual(scene.get("unit"), "millimeter")
            objects = {n.get("id"): options(n) for n in cfg.findall("object")}
            models = {n.get("id"): n.find(".//{*}component") for n in scene.findall(".//{*}object")}
            build = {n.get("objectid"): n for n in scene.findall(".//{*}item")}
            self.assertEqual(len(objects), len(parts))
            self.assertEqual(objects.keys(), build.keys())
            self.assertEqual(objects.keys(), models.keys())
            for i, (plate, row) in enumerate(zip(cfg.findall("plate"), rows, strict=True)):
                name = row["name"]
                with self.subTest(name=name):
                    part = parts[name]
                    self.assertEqual(int(row["qty"]), part.qty)
                    self.assertEqual(options(plate)["plater_name"], f"{name} x{part.qty}")
                    self.assertEqual(int(row["plate"]), i + 1)
                    self.assertEqual(options(plate)["plater_id"], row["plate"])
                    self.assertFalse(options(plate).get("gcode_file"))
                    (instance,) = plate.findall("model_instance")
                    oid = options(instance)["object_id"]
                    cfg_part = settings | objects[oid]
                    self.assertEqual(cfg_part["name"], name + ".stl")
                    self.assertEqual(cfg_part["enable_support"], row["support_on_bed"])
                    self.assertEqual(bool(int(row["support_on_bed"])), name in mini.SUPPORT)
                    self.assertEqual(cfg_part["wall_loops"], row["walls"])
                    if name == "battery_tray":
                        self.assertEqual(cfg_part["support_interface_spacing"], "0.2")
                    self.assertGreaterEqual(float(row["first_layer_edge_mm"]), mini.EDGE)
                    self.assertGreater(float(row["g_each"]), 0)
                    self.assertGreater(int(row["minutes_each"]), 0)
                    x, y = i % 4, i // 4
                    with Image.open(io.BytesIO(z.read(f"Metadata/plate_{i + 1}.png"))) as img:
                        cell = grid.crop((512 * x, 512 * y, 512 * (x + 1), 512 * (y + 1)))
                        self.assertEqual(cell.tobytes(), img.tobytes())
                    self.assertEqual(build[oid].get("printable"), "1")
                    placement = np.fromstring(build[oid].get("transform"), sep=" ").reshape(4, 3)
                    np.testing.assert_allclose(placement[:3], np.eye(3))
                    np.testing.assert_allclose(placement[3], (90 + 216 * x, 90 - 216 * y, 0))
                    self.check_mesh(z, models[oid], part.print_shape())

    def check_mesh(self, archive, component, target):
        """Check bed pose and handedness even if the two bounding boxes match."""
        path = next(v for k, v in component.attrib.items() if k.endswith("}path"))
        root = ET.fromstring(archive.read(path.lstrip("/")))
        vertices = np.array([[float(v.get(c)) for c in "xyz"] for v in root.iterfind(".//{*}vertex")])
        triangles = [[int(f.get(c)) for c in ("v1", "v2", "v3")] for f in root.iterfind(".//{*}triangle")]
        matrix = np.fromstring(component.get("transform"), sep=" ").reshape(4, 3)
        vertices = vertices @ matrix[:3] + matrix[3]
        bounds = target.bounding_box()
        np.testing.assert_allclose(vertices.min(0), tuple(bounds.min), atol=0.05)
        np.testing.assert_allclose(vertices.max(0), tuple(bounds.max), atol=0.05)
        a, b, c = vertices[triangles].transpose(1, 0, 2)
        volumes = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6
        self.assertAlmostEqual(volumes.sum() / target.volume, 1, delta=0.001)
        center = np.average((a + b + c) / 4, axis=0, weights=volumes)
        np.testing.assert_allclose(center, tuple(target.center(CenterOf.MASS)), atol=0.05)

    def test_single_bed_frame_trial_matches_plates_12_13(self):
        parts = {p.name: p for p in fixture.parts() if p.name in mini.TRIAL_CENTRES}
        with ZipFile(DOCS / mini.PROJECT) as main, ZipFile(DOCS / mini.TRIAL) as z:
            self.assertIsNone(z.testzip())
            self.assertFalse(any(p.lower().endswith(".gcode") for p in z.namelist()))
            settings = json.loads(z.read("Metadata/project_settings.config"))
            self.assertEqual(settings, json.loads(main.read("Metadata/project_settings.config")))
            self.assertEqual(settings["print_sequence"], "by layer")
            self.assertEqual(set(json.loads(z.read("Metadata/filament_sequence.json"))), {"plate_1"})
            cfg = ET.fromstring(z.read("Metadata/model_settings.config"))
            (plate,) = cfg.findall("plate")
            self.assertEqual(options(plate)["plater_id"], "1")
            self.assertFalse(options(plate).get("gcode_file"))
            scene = ET.fromstring(z.read("3D/3dmodel.model"))
            objects = {o.get("id"): options(o) for o in cfg.findall("object")}
            master = ET.fromstring(main.read("Metadata/model_settings.config"))
            presets = {options(o)["name"]: options(o) for o in master.findall("object")}
            self.assertCountEqual(
                [options(i)["object_id"] for i in plate.findall("model_instance")], list(objects)
            )
            self.assertCountEqual([o["name"] for o in objects.values()], ["J05.stl", "J06.stl"])
            build = {n.get("objectid"): n for n in scene.findall(".//{*}item")}
            models = {n.get("id"): n.find(".//{*}component") for n in scene.findall(".//{*}object")}
            self.assertEqual(build.keys(), objects.keys())
            self.assertEqual(models.keys(), objects.keys())
            for oid, params in objects.items():
                self.assertEqual(params, presets[params["name"]])
                name = Path(params["name"]).stem
                self.assertEqual(build[oid].get("printable"), "1")
                matrix = np.fromstring(build[oid].get("transform"), sep=" ").reshape(4, 3)
                np.testing.assert_allclose(matrix[:3], np.eye(3))
                np.testing.assert_allclose(matrix[3], (*mini.TRIAL_CENTRES[name], 0))
                self.check_mesh(z, models[oid], parts[name].print_shape())
            preview = z.read("Metadata/plate_1.png")
            self.assertEqual(preview, (DOCS / "img/frame_trial_plate.png").read_bytes())
            with Image.open(io.BytesIO(preview)) as image:
                self.assertEqual(image.size, (512, 512))
                for y in (0, 256):
                    self.assertGreater(len(image.crop((0, y, 512, y + 256)).getcolors()), 1)
        page = (DOCS / "shell.html").read_text("utf-8")
        self.assertIn(f'href="{mini.TRIAL}"', page)
        trial = json.loads(page.split('id="trial-slice">')[1].split("</script>")[0])
        self.assertGreater(trial["gap_mm"], 0)
        self.assertGreaterEqual(trial["edge_mm"], mini.EDGE)
        self.assertGreater(trial["grams"], 0)
        self.assertGreater(trial["minutes"], 0)

    def test_trial_rejects_support_on_either_piece_and_extrusion_across_gap(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder) / "test.gcode"
            both = (
                "; CHANGE_LAYER\n; FEATURE: Brim\n; LINE_WIDTH: 0.5\n"
                "G1 X90 Y58\nG1 X90 Y80 E1\nG1 X90 Y100\nG1 X90 Y122 E1\n"
                "; CHANGE_LAYER\n; FEATURE: Support interface\n"
            )
            job.write_text(both)
            self.assertAlmostEqual(mini.trial_clearance(job), 19.5)
            for invalid in (
                both + "G1 X90 Y106\nG1 X90 Y110 E1\n",
                both + "G1 X90 Y55\nG1 X90 Y60 E1\n",
                both + "; FEATURE: Outer wall\nG1 X90 Y80 E1\n",
                both.replace("X90 Y122 E1", "X90 Y122"),
            ):
                job.write_text(invalid)
                with self.assertRaises(ValueError):
                    mini.trial_clearance(job)

    def test_first_layer_counts_half_line_width_and_arc_extrema(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder) / "test.gcode"
            setup = "G1 X-5 Y-5 E1\n; CHANGE_LAYER\n; FEATURE: Brim\n; LINE_WIDTH: 0.5\n"
            # A semicircle about (5,5) whose endpoints are both 5 mm from X=0.
            arc = "G1 X5 Y8\nG3 X5 Y2 I0 J-3 E1\n; CHANGE_LAYER\nG1 X0 Y0 E1\n"
            job.write_text(setup + arc)
            self.assertAlmostEqual(mini.edge_clearance(job), 1.75)
            for invalid in (setup.replace("Brim", "Support") + arc, setup + arc.replace("X5", "X4")):
                job.write_text(invalid)
                with self.assertRaisesRegex(ValueError, "margin"):
                    mini.edge_clearance(job)

    def test_internal_support_rejected_over_the_whole_bead(self):
        # The endpoints are outside the pocket, but the line crosses it.
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder) / "thigh.gcode"
            job.write_text(
                "; CHANGE_LAYER\n; Z_HEIGHT: 0.2\n; LINE_WIDTH: 0.4\n; FEATURE: Brim\n"
                "G1 X5 Y5\nG1 X6 Y5 E1\n; CHANGE_LAYER\n; Z_HEIGHT: 6\n; FEATURE: Support interface\n"
                "G1 X80 Y80\nG1 X100 Y100 E1\n; CHANGE_LAYER\n; Z_HEIGHT: 14.2\n"
            )
            with self.assertRaisesRegex(ValueError, "Support in closed thigh"):
                mini.edge_clearance(job, thigh=True)

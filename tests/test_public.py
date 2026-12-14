"""Public deliverables should be usable directly from a source checkout."""

import base64
import csv
import gzip
import json
import re
import unittest
from pathlib import Path
from zipfile import ZipFile

from tokoguma.onboard import bill

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/main"


class PublicFiles(unittest.TestCase):
    def test_source_inventory(self):
        entries = [
            line
            for line in (ROOT / "tools/public-files.txt").read_text().splitlines()
            if line and not line.startswith("#")
        ]
        self.assertEqual(len(entries), len(set(entries)))
        files = set(entries)
        for name in files:
            path = ROOT / name
            self.assertNotIn(".internal", path.parts)
            self.assertNotIn(".git", path.parts)
            self.assertEqual(path.resolve(), path)
            self.assertTrue(path.resolve().is_relative_to(ROOT))
            self.assertFalse(name.endswith((".pyc", ".kicad_prl", ".zip", ".log", ".gcode")))
            if not name.startswith("out/"):
                self.assertTrue(path.is_file(), name)
        for scope in ("CERN-OHL-P-2.0", "MIT", "CC-BY-4.0"):
            name = f"LICENSES/{scope}.txt"
            self.assertIn(name, files)
            self.assertIn(name, (ROOT / "LICENSE").read_text())
            self.assertIn(name, (ROOT / "README.md").read_text())
        for source in (ROOT / "src").rglob("*.py"):
            self.assertIn(source.relative_to(ROOT).as_posix(), files)
        for board in ("PDB1", "PWR1"):
            for suffix in ("kicad_pcb", "kicad_sch", "kicad_pro", "pdf"):
                self.assertIn(f"electronics/{board}/{board}.{suffix}", files)

    def test_current_manufacturing_data(self):
        with (DOCS / "parts.csv").open(encoding="utf-8-sig", newline="") as f:
            parts = list(csv.DictReader(f))
        counts = {r["name"]: int(r["qty"]) for r in parts if r["process"] == "print"}
        self.assertEqual((len(parts), len(counts), sum(counts.values())), (18, 9, 20))
        self.assertEqual((counts["body_half"], counts["deck"], counts["battery_tray"]), (2, 1, 1))
        self.assertEqual(sum(int(r["qty"]) for r in parts if r["process"] == "cut"), 27)
        with (DOCS / "purchases.csv").open(encoding="utf-8-sig", newline="") as f:
            order = list(csv.DictReader(f))
        self.assertEqual(order, [{k: str(v) for k, v in row.items()} for row in bill.purchase_rows()])
        with (DOCS / "inspection.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))[1:]
        self.assertEqual([r[0] for r in rows], [f"{g}{i:02d}" for g in "BMEAPR" for i in range(1, 17)])
        self.assertTrue(all("未判定" in row for row in rows))

    def test_browser_geometry_is_self_contained(self):
        page = (DOCS / "shell.html").read_text()
        self.assertIn('src="body.js"', page)
        self.assertIn('src="viewer.js"', page)
        script = (DOCS / "body.js").read_text()
        data = json.loads(script.split("window.tokogumaBody=")[1].strip().removesuffix(";"))
        self.assertRegex(data["source"], r"^[0-9a-f]{64}$")
        groups = data["groups"]
        for key in ("front_body", "rear_body", "deck", "battery_tray", "beam", "nuts"):
            self.assertIn(key, groups)
        packed = gzip.decompress(base64.b64decode(data["data"], validate=True))
        offset = 0
        for g in groups.values():
            self.assertEqual(g["base"], offset)
            self.assertGreater(g["n"], 0)
            self.assertEqual(g["count"] % 3, 0)
            offset += g["n"] * 12 + g["count"] * 4
        self.assertEqual(offset, len(packed))
        views = re.findall(r'^  \["[^"]+","(\w+)",', page, re.M)
        self.assertIn("body_shell", views)
        for view in views:
            self.assertTrue((DOCS / "img" / (view + ".png")).is_file(), view)

    def test_projects_do_not_include_machine_commands(self):
        for project in DOCS.glob("*.3mf"):
            with ZipFile(project) as archive:
                self.assertFalse(any(n.lower().endswith(".gcode") for n in archive.namelist()))
                for member in archive.namelist():
                    if member.endswith((".config", ".xml", ".model")):
                        self.assertNotRegex(archive.read(member), rb"(?:/home/|/Users/|[A-Za-z]:\\Users\\)")


if __name__ == "__main__":
    unittest.main()

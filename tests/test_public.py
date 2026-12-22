"""Public deliverables should be usable directly from a source checkout."""

import base64
import csv
import gzip
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from tokoguma.onboard import bill
from tools import package

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/main"


class PublicFiles(unittest.TestCase):
    def test_disallowed_manifest_entries_and_links(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "tools").mkdir()
            manifest = root / "tools/public-files.txt"
            (root / "README.md").write_text("public")
            with patch.object(package, "ROOT", root):
                for name in (
                    ".internal", ".history", "board-backups", ".git", "__pycache__",
                ):
                    private = root / "electronics" / name / "notes.txt"
                    private.parent.mkdir(parents=True)
                    private.write_text("local")
                    manifest.write_text(private.relative_to(root).as_posix())
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        list(package.inventory(source_only=True))
                for name in ("out/notes.csv", "board.kicad_prl", "board.kicad_sch-bak", "~draft", "x.gcode"):
                    self.assertFalse(package.public_path(name), name)
                manifest.write_text("README.md\nout/main/step/model.step\n")
                self.assertEqual(list(package.inventory(source_only=True)), [Path("README.md")])
                link = root / "link.md"
                try:
                    link.symlink_to(private)
                except (OSError, NotImplementedError):
                    return  # Windows may require explicit privileges to create links.
                manifest.write_text(link.name)
                with self.assertRaises(ValueError):
                    list(package.inventory(source_only=True))

    def test_source_inventory(self):
        entries = [
            line
            for line in (ROOT / "tools/public-files.txt").read_text().splitlines()
            if line and not line.startswith("#")
        ]
        files = set(entries)
        sources = {p.as_posix() for p in package.inventory(source_only=True)}
        self.assertEqual(sources, {name for name in files if not name.startswith("out/main/")})
        for path in (ROOT / "tools/catalog").glob("*.csv"):
            self.assertIn(path.relative_to(ROOT).as_posix(), sources)
        for path in (ROOT / "tools/navi").iterdir():
            if path.suffix in {".js", ".html", ".css"}:
                self.assertIn(path.relative_to(ROOT).as_posix(), sources)
        self.assertIn("out/main/bom/placements.json", files)
        self.assertNotIn(package.CATALOG.as_posix(), sources)
        for scope in ("CERN-OHL-P-2.0", "MIT", "CC-BY-4.0"):
            name = f"LICENSES/{scope}.txt"
            self.assertIn(name, files)
            self.assertIn(name, (ROOT / "LICENSE").read_text())
            self.assertIn(name, (ROOT / "README.md").read_text())
        for folder in ("src", "tools", "tests", "electronics"):
            for source in (ROOT / folder).rglob("*.py"):
                if not any(p.startswith(".") or p.endswith("-backups") for p in source.relative_to(ROOT).parts):
                    self.assertIn(source.relative_to(ROOT).as_posix(), files)
        # A clone must not expose extra tracked files outside the source release.
        if (ROOT / ".git").exists():
            tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
            self.assertFalse({name for name in tracked if name and (ROOT / name).is_file()} - sources)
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
                    if member.endswith((".config", ".xml", ".model", ".rels")):
                        self.assertNotRegex(archive.read(member), package.LOCAL_PATH)


if __name__ == "__main__":
    unittest.main()

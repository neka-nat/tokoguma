"""Public viewer contracts. The source tests need neither existing CAD nor a browser."""

import base64
import csv
import gzip
import hashlib
import json
import re
import struct
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from tools import catalog, navi, package
from tools.navi import bench, model
from tools.navi.fl_stock import stock

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()

    def test_inline_cannot_terminate_script(self):
        data = {"title": "組立</ScRiPt><script>bad()</script>\u2028\u2029"}
        text = navi.inline(data)
        self.assertNotIn("<", text)
        self.assertEqual(json.loads(text), data)
        with self.assertRaises(ValueError):
            navi.inline([float("nan")])

    def test_offline_files_are_bound_to_content_and_stored_once(self):
        data = b'\xef\xbb\xbfpart,qty\n"one,two",2\n'
        sha = hashlib.sha256(data).hexdigest()
        paths = [Path("docs/main/parts.csv"), Path("out/main/bom/parts.csv")]
        for path in paths:
            (self.root / path.parent).mkdir(parents=True)
            (self.root / path).write_bytes(data)
        files = navi.downloads(dict.fromkeys([*paths, Path("tools/catalog/parts.csv")], sha))
        self.assertEqual(set(files), {p.as_posix() for p in paths})
        ((name, script),) = navi.offline(self.root, files)
        self.assertEqual(name, Path("offline", sha + ".js"))
        match = re.fullmatch(rb'tokogumaFile\("([0-9a-f]+)","([A-Za-z0-9+/=]+)"\);\n', script)
        self.assertEqual(match[1].decode(), sha)
        self.assertEqual(gzip.decompress(base64.b64decode(match[2], validate=True)), data)
        with self.assertRaises(ValueError):
            list(navi.offline(self.root, {str(paths[0]): "0" * 64}))

    def test_offline_paths_are_checked_after_decompression(self):
        # A stored DEFLATE block puts this binary sequence on a Base64 boundary.
        raw = bytes.fromhex("fe d9 a9 fc 00 00")

        def asset(data):
            digest = hashlib.sha256(data).hexdigest()
            blob = base64.b64encode(gzip.compress(data, compresslevel=0, mtime=0))
            return Path("offline", digest + ".js"), b'tokogumaFile("' + digest.encode() + b'","' + blob + b'");\n'

        path, script = asset(raw)
        self.assertRegex(script, package.LOCAL_PATH)
        package.add_file(self.root, path, script, {})
        self.assertEqual((self.root / path).read_bytes(), script)
        secret, payload = asset(b"file:///" + b"tmp" + b"/private")
        self.assertNotRegex(payload, package.LOCAL_PATH)
        with self.assertRaises(ValueError):
            package.add_file(self.root, secret, payload, {})
        for changed in (script + b"extra()", payload, payload.replace(secret.stem.encode(), path.stem.encode())):
            with self.assertRaises(ValueError):
                package.offline_payload(path, changed)

    def test_web_inventory_and_write_protection(self):
        for name in ("index.html", "out/main/glb/robot.glb", "electronics/PWR1/bom.csv", bench.SHEET):
            self.assertTrue(package.site_file(Path(name)))
        for name in (
            "tools/navi/model.py",
            "tests/test_navi.py",
            ".private/notes.md",
            "docs/main/.local/a.js",
            "electronics/PWR1/PWR1.kicad_pro",
            "out/main/.tmp/model.glb",
            "out/JLCPCB/quote.csv",
            "offline/a.js",
            "docs/main/shell.html",
            "out/main/tmp.py",
            "FL/../x.csv",
        ):
            self.assertFalse(package.site_file(Path(name)), name)
        hashes = {}
        package.add_file(self.root, package.INDEX, b"site", hashes)
        with self.assertRaises(ValueError):
            package.add_file(self.root, package.INDEX, b"overwritten", hashes)
        package.seal(self.root, hashes)
        package.check_previous_site(self.root)
        extra = self.root / "work"
        extra.mkdir()
        with self.assertRaises(ValueError):
            package.check_previous_site(self.root)
        extra.rmdir()
        extra.write_text("unrelated")
        with self.assertRaises(ValueError):
            package.check_previous_site(self.root)
        extra.unlink()
        extra.symlink_to(self.root / package.INDEX)
        with self.assertRaises(ValueError):
            package.check_previous_site(self.root)
        extra.unlink()
        (self.root / package.INDEX).write_text("edited")
        with self.assertRaises(ValueError):
            package.check_previous_site(self.root)

    def test_web_sources_keep_asset_links_and_resolve_sources_to_the_guide(self):
        origin = Path("docs/main/assembly.md")
        files = {origin, origin.parent / "fit.pdf"}
        anchors = {"guide-about", "figure", "shank"}
        text = (
            "[機体](../../README.md) [造形](printing.md#shank) [図](shell.html#figure) "
            "[PDF](fit.pdf#page=2) [外部](https://example.org/README.md)"
        )
        self.assertEqual(
            package.web_source(text, origin, files, anchors),
            "[機体](../../guide.html#guide-about) [造形](../../guide.html#shank) "
            "[図](../../guide.html#figure) [PDF](fit.pdf#page=2) [外部](https://example.org/README.md)",
        )
        for target in ("printing.md#missing", "missing.csv", "../missing.html"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                package.web_source(f"[資料]({target})", origin, files, anchors)

    def test_failure_restores_previous_artifacts(self):
        out = self.root / "out"
        stage = out / "stage"
        stage.mkdir(parents=True)
        (out / "a.zip").write_bytes(b"original")
        (out / "b.zip").write_bytes(b"original b")
        (stage / "a.zip").write_bytes(b"new")
        with patch.object(package, "ROOT", self.root), self.assertRaises(FileNotFoundError):
            package.install(stage, ["a.zip", "b.zip"])
        self.assertEqual((out / "a.zip").read_bytes(), b"original")
        self.assertEqual((out / "b.zip").read_bytes(), b"original b")
        self.assertEqual((stage / "a.zip").read_bytes(), b"new")

    def test_archive_round_trip_and_prefix(self):
        files = {}
        package.add_file(self.root, package.INDEX, b"site", files)
        package.seal(self.root, files)
        for prefix in ("", "tokoguma"):
            path = self.root / "site.zip"
            package.write_archive(path, self.root, files, prefix=prefix)
            previous = path.read_bytes()
            package.write_archive(path, self.root, dict(reversed(files.items())), prefix=prefix)
            self.assertEqual(path.read_bytes(), previous)
            with ZipFile(path) as archive:
                self.assertEqual(set(archive.namelist()), {(Path(prefix) / p).as_posix() for p in files})
        with self.assertRaises(ValueError):
            package.write_archive(path, self.root, {package.INDEX: "0" * 64})

    def test_procurement_notes_and_separate_terminals(self):
        links = catalog.references(ROOT)
        orders = catalog.keyed(catalog.rows(ROOT / catalog.DOC / "purchases.csv"))
        for key, mpn, qty in (("button", "MBN15SS4G01", 2), ("reset", "AT407A", 1),
                              ("start", "AT407F", 1), ("ring", "AT507M", 2)):
            self.assertIn(mpn, orders[key]["spec"])
            self.assertEqual(orders[key]["qty"], str(qty))
            self.assertEqual({r["kind"] for r in links[key]}, {"販売候補", "メーカー資料"})
            self.assertTrue(all(mpn in r["label"] for r in links[key]))
        self.assertIn("実機未確認", orders["button"]["review"])
        self.assertEqual(len([r for r in links["XH"] if r["kind"] == "販売候補"]), 3)
        self.assertEqual(orders["XH_crimp"]["qty"], "15")
        for key in ("W12_aux", "SM_crimp", "stop_link", "panel_link", "feed_link", "stop"):
            self.assertEqual(len({r["url"] for r in links[key] if r["kind"] == "販売候補"}), 2)

    def test_leg_stock_excludes_bulkhead_and_other_legs(self):
        data = {
            "occurrences": [
                {"id": "FL/rod", "leg": "FL", "scope": "FL", "partIds": ["rod"], "quantities": {"rod": 1}},
                {"id": "frame/pin", "leg": "FL", "scope": "frame", "quantities": {"pin": 3}},
                {"id": "RR/rod", "leg": "RR", "scope": "RR", "quantities": {"rod": 1}},
            ],
            "legStock": [{"id": "nuts", "source": {"rod": 2}, "perLeg": {"FL": 2}}],
        }
        shapes = [{"id": "FL/rod", "lines": ["rod"]}]
        (nuts,), needs, _, frame = stock(data, shapes)
        self.assertEqual((nuts["qty"], nuts["picks"], needs, frame), (2, ["FL/rod"], {"rod": 1}, {"pin": 3}))
        data["legStock"][0]["perLeg"]["FL"] = 4
        with self.assertRaises(ValueError):
            stock(data, shapes)


class MeshTests(unittest.TestCase):
    def setUp(self):
        self.buf = struct.pack("<18f4H", 0, 0, 0, 0.01, 0, 0, 0, 0.02, 0, *([0, 0, 1] * 3), 0, 1, 2, 0)
        node = {"name": "FL", "translation": [0.05, 0, 0], "mesh": 0}
        self.doc = {
            "buffers": [{"byteLength": len(self.buf)}],
            "bufferViews": [{"buffer": 0, "byteLength": len(self.buf)}],
            "accessors": [
                {"bufferView": 0, "byteOffset": n, "type": t, "componentType": c, "count": 3}
                for n, t, c in [(0, "VEC3", 5126), (36, "VEC3", 5126), (72, "SCALAR", 5123)]
            ],
            "scenes": [{"nodes": [0]}],
            "nodes": [{"name": "robot", "children": [1], "rotation": [-(0.5**0.5), 0, 0, 0.5**0.5]}, node],
            "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [1, 0, 0, 1]}}],
            "meshes": [
                {"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": 0}]}
            ],
        }

    def convert(self):
        text = json.dumps(self.doc).encode()
        text += b" " * (-len(text) % 4)
        glb = struct.pack("<4sIII4s", b"glTF", 2, 28 + len(text) + len(self.buf), len(text), b"JSON")
        glb += text + struct.pack("<I4s", len(self.buf), b"BIN\x00") + self.buf
        return model.geometry(glb, lambda path, node: ("FL/rod", "buy", ["rod"], "rod", "ロッド", "FL"))

    def test_cad_units_origin_and_indices(self):
        (obj,), mesh, stats, paths = self.convert()
        self.assertEqual((obj["lo"], obj["hi"]), ([50, 0, 0], [60, 20, 0]))
        self.assertEqual((stats["triangles"], stats["objects"], stats["leaves"]), (1, 1, 1))
        self.assertEqual(paths, [(("FL",), "FL/rod")])
        self.assertEqual(struct.unpack_from("<3h", mesh), (-500, -1000, 0))
        self.assertEqual(struct.unpack_from("<3H", mesh, 36), (0, 1, 2))

    def test_invalid_input_stops_the_release(self):
        nodes = self.doc["nodes"]
        access = self.doc["accessors"]
        for entry, field, value in (
            (nodes[0], "children", [1, 1]),
            (nodes[0], "children", [-1]),
            (nodes[1], "scale", [1.1, 1, 1]),
            (nodes[1], "rotation", [0, 0, 0, 0]),
            (access[0], "count", 99),
            (access[2], "componentType", 5126),
            (access[1], "byteOffset", -1),
        ):
            with (
                self.subTest(field=field, value=value),
                patch.dict(entry, {field: value}),
                self.assertRaises(ValueError),
            ):
                self.convert()
        self.buf = self.buf[:72] + struct.pack("<4H", 0, 1, 3, 0)
        with self.assertRaises(ValueError):
            self.convert()


@unittest.skipUnless((OUT / "tokoguma-web.zip").is_file(), "run tools/package.py for distribution checks")
class DistributionTests(unittest.TestCase):
    def test_site_and_offline_share_data(self):
        web = OUT / package.WEB
        package.check_previous_site(web)
        with ZipFile(OUT / "tokoguma.zip") as kit, ZipFile(OUT / "tokoguma-web.zip") as site:
            expected = {p.relative_to(web).as_posix() for p in web.rglob("*") if p.is_file()}
            self.assertEqual(set(site.namelist()), expected)
            self.assertEqual(len(site.namelist()), len(expected))
            self.assertTrue(all(package.site_file(Path(p)) or p == str(package.SUMS) for p in expected))
            for path in sorted(expected - {"guide.html", "SHA256SUMS"}):
                if path.endswith(".md"):
                    self.assertEqual(kit.read("tokoguma/" + path), (ROOT / path).read_bytes())
                    self.assertIn(b"../../guide.html#", site.read(path))
                    continue
                with site.open(path) as first, kit.open("tokoguma/" + path) as second:
                    self.assertEqual(
                        hashlib.file_digest(first, "sha256").digest(),
                        hashlib.file_digest(second, "sha256").digest(),
                        path,
                    )
            self.assertEqual(site.read("catalog.json"), (OUT / "catalog.json").read_bytes())
            html = site.read("index.html").decode()
            for archive, member in ((site, "guide.html"), (kit, "tokoguma/guide.html")):
                guide = archive.read(member).decode()
                self.assertNotIn(f'href="{package.PAGES_URL}', guide)
                self.assertIn('href="index.html#view=cover&amp;part=cover/start"', guide)
                self.assertIn('href="index.html#view=cover&amp;part=cover/reset"', guide)
                self.assertIn('id="panel-switches"', guide)
                self.assertIn('href="index.html#panel=wiring"', guide)
                self.assertIn('id="w13-hold"', guide)
                self.assertIn('href="fl.html"', guide)
            meta = json.loads(html.split('id="data">')[1].split("</script>")[0])
            data = json.loads(site.read("catalog.json"))
            self.assertEqual({r["id"] for r in data["occurrences"]}, {o["id"] for o in meta["objects"]})
            self.assertEqual({r["id"] for r in data["parts"]}, set(meta["catalog"]))
            self.assertEqual(data["wiring"], meta["wiring"])
            self.assertEqual(len(meta["wiring"]["items"]), 48)
            self.assertEqual(
                {p for p in expected if p.startswith("out/main/")}, {r["path"] for r in meta["library"]}
            )
            self.assertEqual(data["hardware"], "UNTESTED")
            self.assertIs(data["cplChecked"], False)
            for step in data["steps"]:
                self.assertIn(step["source"], expected)
                self.assertIn(f'id="task-{step["id"]}"', site.read("guide.html").decode())
            self.assertGreater(kit.getinfo("tokoguma/" + bench.SHEET).file_size, 0)

    def test_fl_project_and_stl_fingerprints(self):
        web = OUT / package.WEB
        _, jobs, digest = bench.plates(web)
        self.assertEqual(list(jobs), list(bench.PRINT))
        self.assertEqual(digest, package.sha(web / bench.PROJECT))
        for field in ("project_sha256", "stl_sha256"):
            estimates = catalog.rows(web / bench.ESTIMATES)
            estimates[0][field] = "0" * 64
            full = catalog.rows(web / catalog.DOC / "a1-mini.csv")
            with (
                patch.object(bench, "rows", side_effect=[estimates, full]),
                self.assertRaisesRegex(ValueError, "stale"),
            ):
                bench.plates(web)
        text = (web / "fl.html").read_text(encoding="utf-8")
        leg = json.loads(text.split('id="dataset">')[1].split("</script>")[0])
        self.assertEqual(leg["plateHash"], digest)
        self.assertEqual([i["job"] for i in leg["print"]], [job for job, image in jobs.values()])
        rows = csv.DictReader(StringIO((web / "FL/FL-stock.csv").read_text(encoding="utf-8-sig")))
        self.assertEqual(len(list(rows)), len(leg["stock"]))


if __name__ == "__main__":
    unittest.main()

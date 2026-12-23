"""Selection ids, counts, source links and board revisions without a prebuilt release."""

import json
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

from tokoguma.onboard import assembly, boards, placements, pwr1
from tokoguma.onboard.placements import Place
from tokoguma.params import P
from tools import catalog, package, pdb1_assembly

ROOT = Path(__file__).resolve().parents[1]


class SelectionTests(unittest.TestCase):
    def test_order_does_not_define_identity(self):
        specs = [Place("FL", "thigh", "thigh", "inner"), Place("FL", "bridge", {"bolt": 2}, "rod")]
        a = placements.bind(specs, [("FL/thigh", 2), ("FL/bridge", 3)])
        b = placements.bind(reversed(specs), [("FL/bridge", 2), ("FL/thigh", 3)])
        self.assertNotEqual(a, b)
        for group in (a, b):
            for row in group:
                del row["geometry"][0]["node"]
        self.assertEqual(a, b)

    def test_every_member_has_exactly_one_owner(self):
        place = Place("FL", "rod/stud", "tie_rod", "rod", ("rod/stud", "rod/jam_A"))
        nodes = [("FL/rod/stud", 4), ("FL/rod/jam_A", 5)]
        self.assertEqual(len(placements.bind([place], nodes)[0]["geometry"]), 2)
        for specs, geometry in (
            ([place, place], nodes),
            ([place, Place("FL", "rod", "tie_rod", "rod")], nodes),
            ([place, Place("FL", "second", "tie_rod", "rod", ("rod/stud",))], nodes),
            ([place], nodes[:1]),
            ([place], [*nodes, ("FL/unknown", 6)]),
        ):
            with self.subTest(specs=specs, geometry=geometry), self.assertRaises(ValueError):
                placements.bind(specs, geometry)

    def test_tree_rejects_shared_or_orphaned_nodes(self):
        doc = {
            "scenes": [{"nodes": [0]}],
            "meshes": [{}],
            "nodes": [
                {"name": "tokoguma_10S", "children": [1]},
                {"name": "FL", "children": [2]},
                {"name": "thigh", "mesh": 0},
            ],
        }
        self.assertEqual(list(placements.leaves(doc)), [("FL/thigh", 2)])
        for children in ([2, 2], [1], [0], [8], [-1], []):
            with self.subTest(children=children), self.assertRaises(ValueError):
                bad = deepcopy(doc)
                bad["nodes"][1]["children"] = children
                list(placements.leaves(bad))
        doc["nodes"].append({"name": "unreachable", "mesh": 0})
        with self.assertRaisesRegex(ValueError, "unreachable"):
            list(placements.leaves(doc))

    def test_hip_origin_must_be_on_the_correct_side(self):
        doc, nodes = {"nodes": []}, []
        for n, name in enumerate(("FL", "FR", "RL", "RR")):
            x, y = P.hip_x / 1000, P.body.hip_y / 1000
            doc["nodes"].append({"translation": [x if n < 2 else -x, y if n % 2 == 0 else -y, 0]})
            nodes.append((f"{name}/yoke_in", n))
        placements.check_hips(doc, nodes)
        doc["nodes"][2], doc["nodes"][3] = doc["nodes"][3], doc["nodes"][2]
        with self.assertRaisesRegex(ValueError, "RL"):
            placements.check_hips(doc, nodes)

    def test_quantities_are_not_mesh_counts(self):
        owner = Place("power", "XT1_F", "feed_link", "pwr").record()
        plug = Place("electronics", "XT1_M", "feed_link", "pdb", paired_with=owner["id"]).record()
        space = Place("cassette", "limit", "pack", "tray", kind="datum").record()
        expected = Counter(feed_link=1)
        placements.quantities([owner, plug, space], expected)
        for bad in (
            [owner, {**plug, "pairedWith": "power/XT2_F"}],
            [owner, {**plug, "quantities": {"feed_link": 1}}],
            [owner, {**space, "quantities": {"pack": 1}}],
            [{**owner, "quantities": {"feed_link": 2}}],
            [{**owner, "quantities": {"feed_link": True}}],
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                placements.quantities(bad, expected)


class DesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Exercise the actual CAD assembly and the shipped source files. No KiCad, GLB or supplier kit.
        paths = placements.cad_paths(assembly.robot())
        cls.bound = placements.bind(assembly.placements(), [(p, i) for i, p in enumerate(paths)])
        cls.by_id = catalog.keyed(cls.bound)
        cls.stock = catalog.leg_stock(ROOT)
        checks = set(catalog.keyed(catalog.rows(ROOT / catalog.DOC / "inspection.csv"), "番号"))
        cls.guides = catalog.steps(ROOT, checks, package.PAGES)
        cls.scopes = catalog.keyed(catalog.rows(ROOT / catalog.CONFIG / "scopes.csv"))
        cls.parts = {}
        for name, key in (("parts", "name"), ("purchases", "id"), ("wire_stock", "route")):
            for r in catalog.rows(ROOT / catalog.DOC / f"{name}.csv"):
                code = r[key]
                if name == "wire_stock":
                    code = "wire/" + code
                cls.parts[code] = {"qty": int(r.get("qty", 1)), "kind": r.get("process", "buy")}
        labels = catalog.keyed(catalog.rows(ROOT / catalog.CONFIG / "parts.csv"))
        if set(labels) != {k for k in cls.parts if "/" not in k}:
            raise ValueError("stale names")
        linked = set(catalog.references(ROOT)) | {code for r in cls.stock for code in r["source"]}
        for r in catalog.rows(ROOT / catalog.DOC / "purchases.csv"):
            if r["id"] in linked and labels[r["id"]]["linkedSpec"] != r["spec"]:
                raise ValueError("stale sourcing link")
        for code in placements.BOM_ONLY:
            cls.parts[code]["guide"] = labels[code]["bomOnlyStep"]
        for board in boards.REVISIONS:
            for r in catalog.rows(ROOT / "electronics" / board / "bom.csv"):
                if r.get("scope", "fit") == "fit" and r.get("type", "SMD") in ("SMD", "THT"):
                    refs = r.get("ref", r.get("refs")).split()
                    if int(r["qty"]) != len(refs):
                        raise ValueError("board quantity")
                    for ref in refs:
                        side = pwr1.LAYOUT[ref].side if board == "PWR1" else "F"
                        cls.parts[f"{board}/{ref}"] = {
                            "qty": 1,
                            "kind": "component",
                            "side": "Top" if side == "F" else "Bottom",
                        }

    def connect(self, items):
        stock, guides = deepcopy(self.stock), deepcopy(self.guides)
        catalog.connect({"occurrences": list(items.values())}, self.parts, self.scopes, guides, stock)
        return catalog.keyed(stock), guides

    def test_real_geometry_bom_and_guides(self):
        stock, guides = self.connect(deepcopy(self.by_id))
        self.assertEqual(len(self.bound), 662)
        self.assertEqual(sum(len(r["geometry"]) for r in self.bound), 926)
        self.assertEqual(self.by_id["frame/Pi_socket"]["quantities"], {"W19": 1})
        self.assertEqual(self.by_id["electronics/PDB1/R5"]["quantities"], {"PDB1/R5": 1})
        self.assertEqual(len(self.parts), 462)
        self.assertEqual(len(guides), 13)
        self.assertIn("RL/bridge", guides["inner"]["focusIds"])
        self.assertIn("RL/bridge", guides["rod"]["focusIds"])
        self.assertEqual(guides["rod"]["defaultFocusId"], "FL/rod/stud")
        self.assertEqual(guides["foot"]["focusByLeg"]["FR"], "FR/shank")
        self.assertEqual(guides["attach"]["focusByLeg"]["RL"], "frame/rear_-1_HAA_shoe")
        self.assertEqual(guides["pwr"]["scope"], "power")
        self.assertEqual(guides["pwr"]["inspectionIds"], ["E01"])
        self.assertEqual(self.by_id["FL/HFE_M4"]["quantities"], {"M4_16": 6, "dowel": 3})
        self.assertEqual(self.by_id["FL/rod/stud"]["quantities"], {"tie_rod": 1})
        for key in ("start", "reset"):
            switch = self.by_id[f"cover/{key}"]
            self.assertEqual(switch["quantities"], {key: 1, "button": 1, "ring": 1})
            self.assertEqual(switch["stepIds"], ["cover", "wire"])
            self.assertIn(f"cover/{key}", guides["wire"]["focusIds"])
        self.assertEqual(self.by_id["power/PWR1/D2"]["parent"], "power/PWR1")
        self.assertEqual(self.by_id["electronics/XT1_M"]["pairedWith"], "power/XT1_F")
        self.assertEqual(self.by_id["power/PWR1/C11_vent"]["quantities"], {})
        self.assertEqual(len(self.by_id["power/PWR1/K1"]["geometry"]), 11)
        self.assertEqual(len(self.by_id["radiator/TS1"]["geometry"]), 4)
        self.assertTrue(all(r["parent"] in self.by_id or r["parent"] in self.scopes for r in self.bound))
        self.assertEqual(stock["case"]["perLeg"]["FR"], 27)
        self.assertEqual(stock["stud"]["code"], "42198003")
        self.assertEqual(stock["stud"]["perLeg"]["FL"], 1)
        self.assertEqual(stock["m6n"]["perLeg"]["FL"], 2)
        self.assertEqual(sum(r["perLeg"]["FL"] for r in stock.values()), 105)
        self.assertEqual(sum(r["extra"] for r in stock.values()), 4)

    def test_changes_that_preserve_grand_totals(self):
        for key, change in (
            ("RL/yoke_in", {"partIds": ["yoke_in_L"]}),
            ("RR/shank", {"partIds": ["shank_L"]}),
            ("frame/rear_1_HAA_shoe", {"leg": "RL"}),
            ("FL/thigh", {"stepIds": ["missing"]}),
            ("power/PWR1/D2", {"side": "B"}),
        ):
            items = deepcopy(self.by_id)
            items[key].update(change)
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.connect(items)

    def test_swaps_across_legs_and_between_boards(self):
        items = deepcopy(self.by_id)
        for field in ("partIds", "quantities"):
            a, b = items["cover/reset"], items["cover/start"]
            a[field], b[field] = b[field], a[field]
        with self.assertRaisesRegex(ValueError, "wrong cap"):
            self.connect(items)
        items = deepcopy(self.by_id)
        items["FR/HFE_M4"]["quantities"]["dowel"] += 1
        items["FL/HFE_M4"]["quantities"]["dowel"] -= 1
        with self.assertRaisesRegex(ValueError, "asymmetric"):
            self.connect(items)
        items = deepcopy(self.by_id)
        items["frame/rear_1_HAA_M4"]["quantities"]["M4_16"] += 1
        items["frame/rear_-1_HAA_M4"]["quantities"]["M4_16"] -= 1
        with self.assertRaisesRegex(ValueError, "asymmetric"):
            self.connect(items)
        items = deepcopy(self.by_id)
        items["electronics/XT1_M"]["pairedWith"] = "power/XT2_F"
        items["electronics/XT2_M"]["pairedWith"] = "power/XT1_F"
        with self.assertRaisesRegex(ValueError, "feed pair"):
            self.connect(items)

    def test_focus_must_belong_to_the_step(self):
        guides = deepcopy(self.guides)
        guides["knee"]["defaultFocusId"] = "FL/rod/stud"
        with self.assertRaisesRegex(ValueError, "knee: default focus"):
            catalog.connect(
                {"occurrences": deepcopy(self.bound)}, self.parts, self.scopes, guides, deepcopy(self.stock)
            )


class ReleaseTests(unittest.TestCase):
    def test_part_code_must_match_the_assembly_link(self):
        row = {"jlcpcb": "C28233", "jlc_class": "Basic", "reference": "https://jlcpcb.com/partdetail/C28233"}
        self.assertEqual(catalog.board_links(row)[0]["kind"], "実装候補")
        for change in ({"jlcpcb": "C123"}, {"jlcpcb": ""}, {"jlc_class": "Check"}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "JLCPCB"):
                catalog.board_links({**row, **change})

    def test_wrong_component_values_and_packages(self):
        name = "PWR1"
        row = {
            "ref": "D2",
            "mpn": "TPSMB64A-L",
            "value": "TPSMB64A-L",
            "package": "D_SMB",
            "manufacturer": "Littelfuse",
            "side": "F",
            "through": False,
        }
        part = {"id": name, "spec": "PWR1 Rev 0.5 test", "files": []}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "electronics" / name
            source.mkdir(parents=True)
            for suffix in ("kicad_pcb", "kicad_sch"):
                (source / f"{name}.{suffix}").write_text('(rev "0.5")')
            (source / "bom.csv").write_text(
                "refs,qty,type,value,manufacturer,mpn,footprint,notes,reference,jlcpcb,jlc_class\n"
                "D2,1,SMD,TPSMB64A-L,Littelfuse,TPSMB64A-L,Diode_SMD:D_SMB,,,,Check\n"
            )
            drawing = root / catalog.CAD / name / f"{name}-assembly.html"
            drawing.parent.mkdir(parents=True)
            pdb1_assembly.write_view(drawing, name, "", {"parts": [row]}, source)
            self.assertEqual(next(catalog.components(root, part))["package"], "D_SMB")
            for key in ("value", "package", "mpn"):
                bad = {**row, key: "changed"}
                pdb1_assembly.write_view(drawing, name, "", {"parts": [bad]}, source)
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, "drawing vs BOM"):
                    list(catalog.components(root, part))

    def test_mixed_revisions_and_duplicate_references(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, rev in boards.REVISIONS.items():
                source = ROOT / "electronics" / name
                self.assertEqual(boards.revision(source, name), rev)
                path = root / "assembly.html"
                data = {"parts": [{"ref": "D2"}]}
                pdb1_assembly.write_view(path, name, "100 × 100", data, source)
                html = path.read_text(encoding="utf-8")
                self.assertEqual(boards.drawing_parts(html, name, rev), data["parts"])
                with self.assertRaises(ValueError):
                    boards.drawing_parts(html, name, "0.0")
                with self.assertRaises(ValueError):
                    pdb1_assembly.write_view(path, name, "100 × 100", {"parts": data["parts"] * 2}, source)
            (root / "PWR1.kicad_pcb").write_text('(rev "0.5")')
            (root / "PWR1.kicad_sch").write_text('(rev "0.4")')
            with self.assertRaises(ValueError):
                boards.revision(root, "PWR1")

    def test_changed_inputs_or_index_after_audit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cad = root / catalog.CAD
            for file in placements.INPUTS:
                (cad / file).parent.mkdir(parents=True, exist_ok=True)
                (cad / file).write_text("a")
            data = {
                "schema": placements.SCHEMA,
                "hardware": "UNTESTED",
                "revisions": boards.REVISIONS,
                "bomOnly": sorted(placements.BOM_ONLY),
                "sha256": {p: placements.digest(cad / p) for p in placements.INPUTS},
            }
            path = cad / placements.INDEX
            path.write_text(json.dumps(data))
            signature = placements.digest(path)
            self.assertEqual(catalog.read_index(root, signature), data)
            (cad / "glb/robot.glb").write_text("b")
            with self.assertRaisesRegex(ValueError, "since audit"):
                catalog.read_index(root, signature)
            path.write_text("{}")
            with self.assertRaisesRegex(ValueError, "index changed"):
                catalog.read_index(root, signature)

    def test_reject_ambiguous_guide_and_unsafe_links(self):
        for value in ("http://example.org", "file:///x", "https://name@example.org", "https://x y.org"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                catalog.https(value)
        for text in ("## Unknown\ntext", "## Step\ntext\n### Step\ntext"):
            with self.assertRaises(ValueError):
                catalog.section(text, "Step")

"""Exercise actual public wire tables and BOMs without generated CAD or an archive."""

import csv
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from tools import catalog, package, wiring

ROOT = Path(__file__).resolve().parents[1]


class WiringTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.docs = self.root / catalog.DOC
        self.docs.mkdir(parents=True)
        for name in ("wire_stock.csv", "terminations.csv"):
            shutil.copyfile(ROOT / catalog.DOC / name, self.docs / name)
        route_file = self.root / catalog.CAD / "bom/routes.csv"
        route_file.parent.mkdir(parents=True)
        self.stock = catalog.rows(self.docs / "wire_stock.csv")
        with route_file.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["route"])
            writer.writerows([row["route"]] for row in self.stock)

        self.parts = catalog.keyed(catalog.routes(self.root))
        links = catalog.references(ROOT)
        for row in catalog.rows(ROOT / catalog.DOC / "purchases.csv"):
            key = row["id"]
            self.parts[key] = {
                "kind": "buy",
                "spec": row["spec"],
                "qty": int(row["qty"]),
                "links": links[key],
            }
        for board in ("PWR1", "PDB1"):
            self.parts[board] = {"kind": "board"}
            for row in catalog.rows(ROOT / "electronics" / board / "bom.csv"):
                for ref in row.get("refs", row.get("ref")).split():
                    if ref.startswith("J"):
                        self.parts[f"{board}/{ref}"] = {
                            "kind": "component",
                            "mpn": row["mpn"],
                        }
        # The distribution tests check these IDs against the real 3D inventory.
        self.places = {
            wiring.placement(r[k])
            for r in self.stock
            for k in ("from", "to")
            if not r[k].startswith("split_")
        }
        self.places.add("frame/Pi_socket")

    def build(self):
        return wiring.build(ROOT, self.parts, self.places)

    def test_assembly_keeps_the_route_and_handling_notes(self):
        checks = catalog.keyed(catalog.rows(ROOT / catalog.DOC / "inspection.csv"), "番号")
        guides = catalog.steps(ROOT, set(checks), package.PAGES)
        notes = "\n".join(guides["wire"]["points"])
        for key in ("W1P", "W1C", "W10_pack", "W13", "UL1007", "PD1", "20 AWG", "TS_A"):
            self.assertIn(key, notes)
        for step, keys in (
            ("deck", ("W13", "PD1", "USB-C", "90142-0040")),
            ("pdb", ("W13", "2060-452/998-404", "12 V", "H10", "PD_RTN")),
        ):
            for key in keys:
                self.assertIn(key, "\n".join(guides[step]["points"]))

    def test_continuous_lengths_and_locations(self):
        items = catalog.keyed(self.build()["items"])
        self.assertEqual(len(self.stock), 52)
        self.assertEqual(len(items), 48)
        self.assertEqual(sum(len(w["ends"]) for w in items.values()), 118)
        for leg, port, length in (
            ("FL", 5, 325),
            ("FR", 1, 325),
            ("RL", 4, 295),
            ("RR", 2, 185),
        ):
            for name, mm, awg in (("W1P", 185, "16"), ("W1C", length, "24")):
                key = f"{name}_{leg}"
                w = items[key]
                self.assertEqual(w["mm"], mm)
                self.assertEqual(w["routes"], [key, "W1_" + leg])
                self.assertEqual(w["places"][w["end"]], leg + "/M_HAA")
                self.assertEqual([e[-1] for e in w["ends"]], [awg] * 2)
                self.assertNotIn("split", str(w["ends"]))
            self.assertEqual(items["W1C_" + leg]["start"], f"CAN{port}")
            self.assertEqual(items["W2_" + leg]["mm"], 85)
            self.assertEqual(items["W3_" + leg]["mm"], 155)
        self.assertEqual(items["feed_M4"]["places"]["XT4 F"], "power/XT4_F")
        self.assertEqual(items["feed_M4_top"]["places"]["XT4 M"], "electronics/XT4_M")
        self.assertEqual(items["W3_RR"]["places"]["RR_KFE_A"], "RR/M_KFE")
        self.assertEqual(items["W18_reset"]["ends"][0][1], "SM3.1~splice.C")
        self.assertEqual(items["W18_start"]["ends"][0][1], "splice.C")
        self.assertEqual(
            [e[2] for e in items["W19"]["ends"]], ["J10.1", "J10.2", "J10.5", "J10.6"]
        )

    def test_procurement_and_materials(self):
        data = self.build()
        items = catalog.keyed(data["items"])
        self.assertEqual(
            {k for k, w in items.items() if w["excluded"]},
            {"W14_USB", "W10_pack"},
        )
        pi = items["W13"]
        self.assertEqual(
            {k for k, w in items.items() if w["places"].get("共用40極") == "frame/Pi_socket"},
            {"W17_IMU", "W19"},
        )
        self.assertEqual(pi["how"], "切出し・端末処理")
        self.assertEqual(pi["page"], package.PAGES["wiring"])
        self.assertEqual((pi["mm"], pi["toleranceMm"], pi["stock"]), (150, 5, ["pd20", "pd20"]))
        self.assertIn("UL1007 20 AWG", pi["candidate"])
        for word in ("12 V", "H10", "8 mm", "USB-C"):
            self.assertIn(word, pi["note"])
        self.assertTrue({"pd20", "PD1", "pdHeader", "pdProtocol"} <= set(pi["sources"]))
        self.assertNotIn("gpio_crimp", pi["sources"])
        self.assertEqual(pi["markers"], ["PD_12V", "PD_RTN"])
        self.assertEqual([end[2] for end in pi["ends"]], ["PD1.+", "PD1.-"])
        self.assertEqual(items["W12"]["mm"], 300)
        for key, hole in (("W12", "H9"), ("W13", "H10")):
            self.assertIn(hole, items[key]["note"])
            self.assertTrue({"pdbEdge", "pdbEdgeShop"} <= set(items[key]["sources"]))
        self.assertIn("300 mm", items["W12"]["candidate"])
        self.assertEqual(items["W14_USB"]["mm"], 150)
        self.assertIn("IC-TOP1", items["W14_USB"]["candidate"])
        self.assertEqual(len(data["sources"]["W14"]), 1)
        for w in items.values():
            self.assertTrue(w["left"] and w["right"] and w["sources"])
            for ref in w["sources"]:
                for link in data["sources"][ref]:
                    self.assertTrue(link["url"].startswith("https://") and link["note"])
        self.assertEqual(
            [(t["awg"], t["pair"], t["mm"], t["qty"]) for t in data["totals"]],
            [
                ("12", False, 340, 2),
                ("14", False, 2040, 8),
                ("16", False, 7220, 42),
                ("20", False, 300, 2),
                ("22", False, 600, 2),
                ("24", False, 5420, 23),
                ("24", False, 2190, 12),
                ("24", True, 2090, 12),
            ],
        )
        self.assertEqual(items["W18"]["stock"], ["signal24"] * 3 + ["heat24"] * 4)

    def test_segment_inputs_checked(self):
        for field, value, error in (
            ("awg_per_wire", "16 24 16 24", "gauges"),
            ("stock_mm", "100", "length"),
        ):
            stock = deepcopy(self.stock)
            next(r for r in stock if r["route"] == "W1_FL")[field] = value
            with (self.docs / "wire_stock.csv").open("w", newline="") as stream:
                writer = csv.DictWriter(stream, list(stock[0]))
                writer.writeheader()
                writer.writerows(stock)
            with self.assertRaisesRegex(ValueError, error):
                list(catalog.routes(self.root))

    def test_pd_estimates_follow_terminal_order(self):
        pi = self.parts["wire/W13"]
        pins = [
            dict(label=label, J2=n, PD1_KF301=pin, path_mm=90+n, extra_mm=45,
                 with_extra_mm=135+n, lead_min_mm=145, reference_margin_mm=10-n)
            for n, (pin, label) in enumerate((("+", "PD_12V"), ("-", "PD_RTN")), 1)
        ]
        self.assertEqual(wiring.w13_estimates(pi, pins), [136, 137])
        with self.assertRaisesRegex(ValueError, "pin identity"):
            wiring.w13_estimates(pi, pins[::-1])
        for key in ("path_mm", "extra_mm", "with_extra_mm", "lead_min_mm", "reference_margin_mm"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "path estimate"):
                wiring.w13_estimates(pi, [dict(pins[0], **{key: 42}), *pins[1:]])

    def test_stale_connections_are_rejected(self):
        original = self.parts
        for code, field, value, error in (
            ("PWR1/J9", "mpn", "B6B-XH-A(LF)(SN)", "harness end"),
            ("PDB1/J2", "mpn", "B4P-VH", "harness end"),
            ("gpio_crimp", "spec", "different", "wiring model"),
            ("gpio_crimp", "qty", 12, "purchase count"),
            ("SM_crimp", "qty", 8, "purchase count"),
            ("wire/W13", "mm", 135, "cable lengths"),
            ("wire/W14_USB", "mm", "205", "cable lengths"),
            ("wire/W1_FL", "start", "split_FR", "split"),
            ("W12_aux", "links", [], "sourcing"),
        ):
            self.parts = deepcopy(original)
            self.parts[code][field] = value
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, error):
                self.build()
        self.parts = deepcopy(original)
        self.parts["wire/W1P_FL"]["ends"][0][2] = "FL.split.-"
        with self.assertRaisesRegex(ValueError, "split pin"):
            self.build()
        self.parts = deepcopy(original)
        self.parts["wire/W13"]["ends"].reverse()
        with self.assertRaisesRegex(ValueError, "W13 leads"):
            self.build()
        self.parts = original
        for missing in ("power/XT4_F", "frame/Pi_socket"):
            self.places.remove(missing)
            with self.assertRaisesRegex(ValueError, "placement"):
                self.build()
            self.places.add(missing)

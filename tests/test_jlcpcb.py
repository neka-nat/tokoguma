"""Assembly scope and JLCPCB file contracts, without requiring a local KiCad."""

import csv
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from tools import export_jlcpcb as jlc, pdb1_order as order


class JlcpcbTest(unittest.TestCase):
    def test_pdb1_stencil_copy_ignores_only_timestamps(self):
        master = "%TF.CreationDate,2026-12-22*%\nG04 Created by KiCad date 2026-12-22*\n%ADD10R,2X6*%\n"
        other = master.replace("2026-12-22", "2026-12-23")
        jlc.check_stencil_copy(master, other)
        for bad in (other.replace("2X6", "2X5"), other + "X1Y1D03*\n"):
            with self.assertRaisesRegex(ValueError, "paste differs"):
                jlc.check_stencil_copy(master, bad)

    def entries(self, name):
        return jlc.rows(jlc.ROOT / "electronics" / name / "bom.csv")

    def test_input_tvs_lead_tab_and_split_stencil(self):
        fp = dict(center=[87.25, -147.05], package="DO-218AC_XFD11K", layer="Top", rotation=180)
        lead = (79.625, -147.05, 2.15, 2.60)
        tab = (88.95, -147.05, 9.80, 10.70)
        copper = [("1", "/PACK", *lead), ("2", "/GND", *tab)]
        mask = [lead, tab]
        grid = [(x, y, 2.70, 2.95) for x in (85.75, 88.95, 92.15) for y in (-150.55, -147.05, -143.55)]
        paste = [*grid, lead]
        jlc.check_tvs_land_pattern(fp, copper, mask, paste)
        for changes in (
            dict(fp=dict(fp, rotation=0)),
            dict(copper=[copper[0], ("2", "/PACK", *tab)]),
            dict(copper=[copper[0], (*copper[1][:-1], 10.6)]),
            dict(mask=[tab]), dict(paste=grid), dict(paste=mask),
            dict(paste=paste[1:]), dict(paste=[grid[1], *paste[1:]]),
            dict(paste=[(85.80, *grid[0][1:]), *paste[1:]]),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                jlc.check_tvs_land_pattern(**(dict(fp=fp, copper=copper, mask=mask, paste=paste) | changes))

    def test_k2_shunt_polarity_spacing_and_stencil(self):
        fp = dict(center=[150, -80.35], package="WSLP3921", layer="Bottom", rotation=0)
        left, right = [(x, -80.35, 5.6, 6.2) for x in (145.85, 154.15)]
        copper = [("1", "/LINK2", *left), ("2", "/LINK2B", *right)]
        pads = [left, right]
        correct = dict(fp=fp, copper=copper, mask=pads, paste=pads)
        jlc.check_shunt_land_pattern(**correct)
        for changes in (
            dict(fp=dict(fp, layer="Top")),
            dict(fp=dict(fp, rotation=180)),
            dict(copper=[copper[0], ("2", "/LINK2", *right)]),
            dict(copper=[("1", "/LINK2", *right), ("2", "/LINK2B", *left)]),
            dict(copper=[copper[0], (*copper[1][:-1], 6.1)]),
            dict(mask=[left]), dict(paste=[right, right]),
            dict(paste=[left, (154.05, *right[1:])]),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                jlc.check_shunt_land_pattern(**(correct | changes))

    def test_buy_every_placement_including_parts_without_a_number(self):
        codes, products = {}, set()
        for name, counts in [("PWR1", (87, 109, 12)), ("PDB1", (24, 81, 5))]:
            parts = jlc.load_bom(name, self.entries(name))
            self.assertEqual(Counter(r["jlc_class"] for r in parts.values()),
                             dict(zip(("Basic", "Extended", "Check"), counts)))
            for r in parts.values():
                product = r["manufacturer"], r["mpn"]
                products.add(product)
                code = r["jlcpcb"]
                if code:
                    self.assertEqual(codes.setdefault(code, product), product)
            self.assertEqual(parts["R76" if name == "PWR1" else "R101"]["jlcpcb"], "C4212098")
            self.assertNotIn("J1" if name == "PWR1" else "J101", parts)
            if name == "PWR1":
                self.assertEqual(parts["C1"]["jlcpcb"], parts["C4"]["jlcpcb"])
                self.assertEqual(parts["C4"]["value"], "100n 100V")
                self.assertEqual(parts["D1"]["manufacturer"], "Vishay")
                self.assertEqual(parts["D1"]["jlcpcb"], "")
                self.assertEqual(parts["U17"]["jlcpcb"], "C32712901")
                self.assertEqual(parts["U7"]["jlcpcb"], "C2862638")
                self.assertEqual(parts["R85"]["jlcpcb"], parts["R110"]["jlcpcb"])
            else:
                self.assertEqual(parts["J2"]["mpn"], "2060-452/998-404")
                self.assertEqual(parts["J2"]["jlcpcb"], "C2765055")
                self.assertEqual(parts["J1"]["jlcpcb"], "C158006")
        self.assertEqual((len(codes), len(products)), (89, 98))

    def test_pdb1_quote_covers_both_complete_jobs(self):
        entries = self.entries("PDB1")
        parts = jlc.load_bom("PDB1", entries)
        inventory = []
        for e in entries:
            if e["scope"] != "fit":
                continue
            refs, n = e["ref"].split(), int(e["qty"])
            mount = "THT" if refs[0] in order.LATER | {"J1"} else "SMD"
            for ref in refs:
                parts[ref] = dict(parts[ref], layer="Top", mount=mount)
            inventory.append(["PDB1", e["ref"], n, mount, e["manufacturer"], e["mpn"],
                              e["jlc_class"], e["jlcpcb"], n, 0])
        rows = order.quote_table(inventory, parts)[1:]
        self.assertEqual(len(rows), 33)
        self.assertEqual([sum(r[i] for r in rows) for i in (6, 7, 8)], [110, 220, 550])
        self.assertEqual([sum(r[6] for r in rows if r[-1] == f"Stage {n}") for n in (1, 2)], [105, 5])
        self.assertEqual({r[0] for r in rows if r[-1] == "Stage 2"}, {"U1", "C106 C206 C306 C406"})
        self.assertTrue(all(r[9] == "Fit" and r[4] == "Top" for r in rows))
        for bad in (inventory[:-1], inventory + inventory[:1]):
            with self.assertRaises(ValueError):
                order.quote_table(bad, parts)
        for column, bad in [(1, "C999"), (2, 99), (5, "other"), (7, "C12345"), (9, 1)]:
            with self.subTest(column=column), self.assertRaises(ValueError):
                changed = inventory[0].copy()
                changed[column] = bad
                order.quote_table([changed, *inventory[1:]], parts)

    def test_pdb1_split_keeps_all_smd_and_j1(self):
        bom = jlc.load_bom("PDB1", self.entries("PDB1"))
        later = {"U1", "C106", "C206", "C306", "C406"}
        parts = {
            ref: dict(layer="Top", mount="THT" if ref in later | {"J1"} else "SMD")
            for ref in bom
        }
        self.assertEqual(set(order.first_stage(bom, parts)), set(bom) - later)
        for ref, field, value in (
            ("U1", "mount", "SMD"), ("C406", "layer", "Bottom"), ("J1", "mount", "SMD"),
            ("J2", "mount", "THT"), ("C3", "layer", "Bottom"),
        ):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                order.first_stage(bom, parts | {ref: parts[ref] | {field: value}})
        for ref, field, value in (
            ("U1", "mpn", "RP50-4812SAW/N"), ("U1", "jlcpcb", "C123"),
            ("C106", "mpn", "other"), ("R4", "jlcpcb", ""),
        ):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                order.first_stage(bom | {ref: bom[ref] | {field: value}}, parts)

    def test_pdb1_j2_land_pairs(self):
        lands = [(p, net, x, y, 2, h)
                 for p, net, x in (("1", "/PD_12V", 168), ("2", "/PD_RTN", 172))
                 for y, h in ((-101.75, 3.5), (-111, 6))]
        apertures = [pad[2:] for pad in lands]
        order.check_lands(lands, apertures, apertures)
        order.check_j2_copper([pad[:4] for pad in lands], "F")
        for bad in (lands[:-1], lands + lands[:1], [("2", *lands[0][1:]), *lands[1:]]):
            with self.assertRaises(ValueError):
                order.check_lands(bad, apertures, apertures)
            with self.assertRaises(ValueError):
                order.check_j2_copper([pad[:4] for pad in bad], "F")
        with self.assertRaises(ValueError):
            order.check_j2_copper([pad[:4] for pad in lands], "B")
        for mask, paste in [(apertures[:2], apertures), (apertures, apertures[1:])]:
            with self.assertRaises(ValueError):
                order.check_lands(lands, mask, paste)

    def test_wrong_qty_duplicate_omitted_and_fabricated_matches_fail(self):
        for ref, field, value in [("C1", "qty", "1"), ("D1", "refs", "F7"),
                                  ("D1", "type", "WIRE"), ("D1", "jlcpcb", "C1"),
                                  ("C1", "jlcpcb", "28233"), ("C1", "jlc_class", "unknown"),
                                  ("C1", "jlc_class", "Extended")]:
            with self.subTest(ref=ref, field=field):
                data = self.entries("PWR1")
                next(r for r in data if ref in r["refs"].split())[field] = value
                with self.assertRaises(ValueError):
                    jlc.load_bom("PWR1", data)

    def test_printed_procurement_quantities_include_every_unmatched_part(self):
        inventory = []
        for name in jlc.SPECS:
            for row in self.entries(name):
                if row["jlc_class"]:
                    inventory.append([name, row.get("refs", row.get("ref")), int(row["qty"]),
                                      "", row["manufacturer"], row["mpn"], row["jlc_class"], row["jlcpcb"]])
        guide = jlc.order_guide({"value": "</script>"}, inventory)
        self.assertIn("全318点のうち301点", guide)
        self.assertIn("残る9品種17点", guide)
        self.assertIn("PDB1-r06-Gerber.zip", guide)
        self.assertIn("RECOM Power RP50-4812SAW/P", guide)
        self.assertIn("208点 / 110点", guide)
        self.assertIn("表24＋裏166＋挿入18点", guide)
        self.assertIn("Fit all 208 parts including 18 through-hole parts", guide)
        self.assertIn(r"\u003c/script>", guide)
        self.assertNotIn("{{", guide)
        self.assertIn("TPSMB64A-L", guide)
        self.assertIn("帯はパッド1（BLOCK）側", guide)
        self.assertIn("RS2は4 mΩ", guide)
        for anchor in re.findall(r'href="#([^"]+)"', guide):
            self.assertIn(f'id="{anchor}"', guide)
        unknown = [row.copy() for row in inventory]
        next(row for row in unknown if row[5] == "TPSMB64A-L")[5] = "unverified"
        with self.assertRaisesRegex(ValueError, "unresolved MPNs"):
            jlc.order_guide({}, unknown)
        with self.assertRaises(ValueError):
            jlc.order_guide({}, inventory + [inventory[-1]])
        table = ET.fromstring("<tbody>" + jlc.pending_table(inventory) + "</tbody>")
        self.assertEqual(len(table), 9)
        totals = [sum(int(row[col].text) for row in table) for col in (3, 4, 5)]
        self.assertEqual(totals, [17, 34, 85])
        for name, expected in jlc.UNMATCHED.items():
            refs = {ref for row in table if row[0].text == name for ref in row[1].text.split()}
            self.assertEqual(refs, expected)

    def test_center_layer_rotation_and_csv_quotes(self):
        # J7 places its pin 1 at the KiCad origin of this asymmetric connector.
        self.assertEqual(jlc.center({"body": [133.48, -152.6, 143.48, -142.6]}), [138.48, -147.6])
        refs = ["D7", "D9", "D1"]
        approved = jlc.load_bom("PWR1", self.entries("PWR1"))
        parts = {r: dict(package=approved[r]["footprint"].split(":")[1], center=[101.2, -116.9],
                         rotation=270, layer="Bottom") for r in refs}
        bom, cpl = jlc.upload_rows(approved, parts)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bom.csv"
            jlc.write_csv(path, jlc.BOM_HEADER, bom)
            with path.open(newline="") as f:
                header, d1, d79 = csv.reader(f)
            self.assertEqual(tuple(header), jlc.BOM_HEADER)
            self.assertEqual(d79[:2], ["BZT52H-B12,115", "D7,D9"])
            self.assertEqual((d1[0], d1[-1]), ("Vishay XFD11K45CA-M3/I", ""))
            self.assertEqual(cpl[0], ["D1", "101.200000", "-116.900000", "270.000000", "Bottom"])

    def test_bottom_centroid_uses_top_view_and_matches_the_reviewed_origin(self):
        part = dict(mount="SMD", layer="Bottom", rotation=270, package="R_0805", value="100",
                    origin=[100, -120], body=[98, -122, 102, -118], pin1=[[100, -119]], number="C17408")
        row = dict(Ref="R1", Package="R_0805", Side="bottom", Rot="-90", Val="100",
                   PosX="100", PosY="-120")
        bom = {"R1": dict(type="SMD", jlcpcb="C17408")}
        with patch.dict(jlc.SPECS, PWR1=dict(top=0, bottom=1, tht=0)):
            def verify(fp, actual, reviewed):
                jlc.check_positions("PWR1", bom, {"R1": fp}, [actual], [reviewed])

            verify(part, row, row)
            self.assertEqual(part["center"], [100, -120])
            for key, value in (("PosX", "-100"), ("PosY", "120"), ("Rot", "90"),
                               ("Side", "top"), ("Ref", "R2")):
                changed = dict(row, **{key: value})
                with self.subTest(key=key), self.assertRaises(ValueError):
                    verify(part, changed, changed)
            with self.assertRaises(ValueError):
                verify(part, row, dict(row, PosX="101"))
            with self.assertRaises(ValueError):
                verify(dict(part, pin1=[]), row, row)
            with self.assertRaises(ValueError):
                verify(dict(part, number="C17409"), row, row)

    def test_print_and_spacing_guards(self):
        silk = "%TF.FileFunction,Legend,Top*%\n%ADD12C,0.120000*%\nD12*\nX1Y1D01*\n"
        self.assertIn("0.150000", jlc.silk_width(silk))
        for invalid in [silk.replace("Legend", "Copper"), silk.replace("D01", "D03"),
                        silk.replace("0.120000", "0.010000")]:
            with self.assertRaises(ValueError):
                jlc.silk_width(invalid)
        self.assertEqual(jlc.spacing("R_0805", "SOIC-8"), 0.4)
        self.assertEqual(jlc.spacing("TQFP-32", "SOT-23"), 1.0)
        self.assertEqual(jlc.spacing("WQFN-20-1EP", "C_0805"), 1.0)
        self.assertEqual(jlc.spacing("SOT-23", "WQFN-20-1EP"), 1.0)
        self.assertIsNone(jlc.spacing("R_2512", "D2PAK_ST"))

    def test_copper_pin_one_including_the_relay_contact_pair(self):
        parts = {"K1": dict(layer="Top", mount="THT", pin1=[[10, -12], [14.4, -12]]),
                 "Q2": dict(layer="Bottom", mount="SMD", pin1=[[24, -18]])}
        relay = [("K1", "1", 10, -12), ("K1", "1", 14.4, -12)]
        transistor = ("Q2", "1", 24, -18)
        self.assertEqual(jlc.check_pin1(parts, "Top", relay + [("J1", "1", 30, -12)]), 2)
        self.assertEqual(jlc.check_pin1(parts, "Bottom", [transistor, *relay]), 3)
        for face, pins in [("Top", relay[:1]), ("Top", relay + [transistor]),
                           ("Bottom", relay + [("Q2", "1", -24, -18)])]:
            with self.subTest(face=face), self.assertRaises(ValueError):
                jlc.check_pin1(parts, face, pins)

    def test_drill_units_and_multiplicity(self):
        program = "M48\nMETRIC\nT1C3.400\n%\nG90\nT1\nX68.0Y-49.0\nM30\n"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "holes.drl"
            path.write_text(program)
            self.assertEqual(jlc.drill_map(path), {(68.0, -49.0, 3.4): 1})
            for invalid in (program * 2, program.replace("METRIC", "INCH"), program.replace("G90", "G91")):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    jlc.drill_map(path)

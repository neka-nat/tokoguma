"""PDB1 faults detectable before invoking KiCad or connecting hardware."""

import csv
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from tokoguma.onboard import pdb1, shunt, wiring
from tools import export_pdb1 as fab
from tools import pdb1_assembly as panel


class PdbTests(unittest.TestCase):
    def test_control_pinout(self):
        self.assertEqual(fab.NETS["/PI_5V"], {"U1.3", "C1.1", "TP3.1", "J2.1", "J2.2"})
        self.assertEqual(fab.NETS["/PI_RTN"], {"U1.5", "C1.2", "TP4.1", "J2.3", "J2.4"})
        self.assertEqual(fab.NETS["/BAT_F"], {"J1.1", "U1.1", "TP1.1"})
        self.assertEqual(fab.NETS["/BAT_RTN"], {"J1.2", "U1.2", "TP2.1"})
        for n in (4, 6):
            self.assertEqual(fab.NETS[fab.PIN_NET[f"U1.{n}"]], {f"U1.{n}"})

    def test_diameter_and_origin(self):
        data = "M48\nMETRIC\nT1C3.400\nG90\nT1\nX90.0Y-24.0\nX210.0Y-176.0\nM30"
        self.assertEqual(fab.read_drill(data, pdb1.ORIGIN), {(-60, -76, 3.4): 1, (60, 76, 3.4): 1})
        for bad in ("METRIC", "G90", "T1C", "X90.", "M30"):
            with self.assertRaises(ValueError):
                fab.read_drill(data.replace(bad, ""), pdb1.ORIGIN)

    def test_stack_includes_specified_copper(self):
        job = {
            "GeneralSpecs": {"LayerNumber": 2, "BoardThickness": 1.6},
            "MaterialStackup": [
                {"Type": "Copper", "Name": "F.Cu", "Thickness": 0.07},
                {"Type": "Dielectric", "Material": "FR4", "Thickness": 1.44},
                {"Type": "Copper", "Name": "B.Cu", "Thickness": 0.07},
            ],
        }
        fab.check_stack(job)
        job["MaterialStackup"][0]["Thickness"] = 0.035
        with self.assertRaises(ValueError):
            fab.check_stack(job)

    def test_branch_table_matches_terminals(self):
        stock = {k: (a, b) for k, (a, b, _) in wiring.endpoints()}
        expected = ("FL", "FR", "RR", "RL")
        self.assertEqual(pdb1.LEGS, expected)
        for n, leg in enumerate(expected, 1):
            self.assertEqual(stock[f"feed_M{n}"], (f"PWR1 J{n + 2}", f"XT{n} F"))
            self.assertEqual(stock[f"feed_M{n}_top"], (f"XT{n} M", f"PDB1 J{n}01"))
            self.assertEqual(stock[f"W1P_{leg}"], (f"PDB1 J{n}02", f"split_{leg}"))
            self.assertEqual(stock[f"W1C_{leg}"][1], f"split_{leg}")
            self.assertEqual(stock[f"W1_{leg}"], (f"split_{leg}", f"{leg}_HAA_A"))
            self.assertEqual(stock[f"RD{n}"][0], f"PDB1 J{n}03")
            for j, (p, r) in enumerate(pdb1.terminals(n), 1):
                self.assertEqual(abs(p[0] - r[0]), 8)
                self.assertEqual(fab.PIN_NET[f"J{n}0{j}.1"], f"/M{n}_BUS")
                self.assertEqual(fab.PIN_NET[f"J{n}0{j}.2"], f"/M{n}_" + ("SW" if j == 3 else "RTN"))
            plus, minus, _ = pdb1.reservoir(n)
            self.assertEqual(abs(plus[0] - minus[0]), 7.5)
            self.assertGreater(abs(plus[0]), abs(minus[0]))
            for ref in (f"C{n}06", f"R{n}12"):
                self.assertEqual(fab.PIN_NET[f"{ref}.1"], f"/M{n}_BUS")
                self.assertEqual(fab.PIN_NET[f"{ref}.2"], f"/M{n}_RTN")
            for face in (True, False):
                pads = fab.pad_centres(face)
                self.assertEqual((pads[f"C{n}06.1"], pads[f"C{n}06.2"]), (plus, minus))
        self.assertEqual(set(fab.pad_centres(True)), set(fab.PIN_NET))
        self.assertEqual(len(set(fab.pad_centres(True).values())), 294)
        self.assertEqual(Counter(p for *_, p in pdb1.bores()), {True: 48, False: 36})

    def test_altered_polarity_or_bridge_fails(self):
        tree = ET.Element("export")
        nets = ET.SubElement(tree, "nets")
        comps = ET.SubElement(tree, "components")
        for name, pins in fab.NETS.items():
            net = ET.SubElement(nets, "net", name=name)
            for p in pins:
                ref, pin = p.split(".")
                ET.SubElement(net, "node", ref=ref, pin=pin)
        numbers = fab.part_numbers(fab.SOURCE / "bom.csv")
        for name, (value, maker, mpn) in fab.FITTED.items():
            component = ET.SubElement(comps, "comp", ref=name)
            ET.SubElement(component, "value").text = value
            fields = ET.SubElement(component, "fields")
            ET.SubElement(fields, "field", name="Manufacturer").text = maker
            ET.SubElement(fields, "field", name="MPN").text = mpn
            if numbers[name]:
                ET.SubElement(fields, "field", name="LCSC Part #").text = numbers[name]
        for n, leg in enumerate(pdb1.LEGS, 1):
            for key, val in enumerate((f"PB M{n}", f"W1P {leg}", f"RD{n} 2R0 EXT"), 1):
                ET.SubElement(ET.SubElement(comps, "comp", ref=f"J{n}0{key}"), "value").text = val
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "net.xml"
            ET.ElementTree(tree).write(file)
            fab.check_nets(file)
            original = file.read_text()
            for before, after in [
                ('ref="J303" pin="2"', 'ref="J303" pin="1"'),
                ('name="/M2_RTN"', 'name="/M3_RTN"'),
                ('ref="Q401" pin="1"', 'ref="Q401" pin="3"'),
                ('ref="U103" pin="6"', 'ref="U103" pin="1"'),
                ('ref="J2" pin="2"', 'ref="J2" pin="3"'),
                ("Trim", "RC"),
                ("THN30-4811WI", "THN30-4812WI"),
                ("1.5M", "750k"),
                ("10.5k", "10k"),
                ("W1P RL", "W1P RR"),
            ]:
                file.write_text(original.replace(before, after))
                with self.subTest(before=before), self.assertRaises(ValueError):
                    fab.check_nets(file)

    def test_bom_and_rules(self):
        source = fab.SOURCE / "bom.csv"
        fab.check_bom(source)
        self.assertEqual(set(fab.CHANNEL), set(pdb1.LANDS) | {"C06", "R12"})
        self.assertEqual((len(fab.FITTED), len(fab.positions())), (100, 93))
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "bad.csv"
            for before, after in [
                ("STB100N10F7", "STD100N10F7"),
                ("R410,4", "R410,8"),
                ("THN 30-4811WI", "THN 30-4812WI"),
                ("EKYC800ELL122MM25S", "EKZN800ELL152MMP1S"),
                ("STPS41H100CG-TR", "STPS20H100CG-TR"),
                ("J2,1,JST", "J2,2,JST"),
                ("TPS3700DDCR", "TPS3700DSET"),
                ("R103 R203", "R103 R103"),
            ]:
                file.write_text(source.read_text().replace(before, after))
                with self.subTest(before=before), self.assertRaises(ValueError):
                    fab.check_bom(file)
        proj = json.loads((fab.SOURCE / "PDB1.kicad_pro").read_text())
        fab.check_rules(proj)
        proj["net_settings"]["netclass_patterns"] = []
        with self.assertRaises(ValueError):
            fab.check_rules(proj)

    def test_partial_export(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            with (
                patch.object(fab, "cli", return_value="9.0.9"),
                patch.object(fab, "run_checks", side_effect=RuntimeError),
                self.assertRaises(RuntimeError),
            ):
                fab.export(out)
            self.assertEqual(json.loads((out / "review.json").read_text())["status"], "INCOMPLETE")
            self.assertFalse(list(out.glob("*.zip")))

    def test_motor_spine_not_a_signal_track(self):
        # Isolate the four back return rails from the separate flash tests.
        strokes = ["%MOMM*%", "%FSLAX46Y46*%", "%ADD10C,7.000000*%", "D10*"]
        for n, x, y in ((1, 232, 54), (2, 232, 108), (3, 68, 108), (4, 68, 54)):
            strokes += [
                f"%TO.N,/M{n}_RTN*%",
                f"X{x}000000Y-{y}000000D02*",
                f"X{x}000000Y-{y + 38}000000D01*",
            ]
        data = "\n".join([*strokes, "M02*"])
        with patch.object(fab, "pad_centres", return_value={}):
            self.assertEqual(fab.check_copper(data, False), {})
            for bad in (data.replace("7.000", "0.700"), data.replace("M3_RTN", "M1_RTN")):
                with self.assertRaisesRegex(ValueError, "bus segments"):
                    fab.check_copper(bad, False)

    def test_mask_pin_one_and_sw(self):
        mask = """%TF.FileFunction,Soldermask,Top*%
%MOMM*%
%FSLAX46Y46*%
%ADD10R,6X6*%
%ADD11C,6*%
%TO.C,J103*%
D10*
X224000000Y-73000000D03*
D11*
X216000000Y-73000000D03*
M02*"""
        pads = {p: xy for p, xy in fab.pad_centres(True).items() if p.startswith("J103.")}
        with (
            patch.object(fab, "pad_centres", return_value=pads),
            patch.object(pdb1, "bores", return_value=[]),
        ):
            self.assertEqual(fab.check_mask(mask, True), 2)
            for bad in (mask.replace("D10*", "D11*"), mask.replace("216000000", "217000000")):
                with self.assertRaises(ValueError):
                    fab.check_mask(bad, True)

    def test_via_must_clear_the_entire_mask_opening(self):
        # R112.2 on the top Gerber. The old drill just clipped the straight
        # edge of the rounded pad despite having no mask opening of its own.
        mask = """%TF.FileFunction,Soldermask,Top*%
%MOMM*%
%FSLAX46Y46*%
%ADD10RoundRect,0.25X0.3625X1.075X-0.3625X1.075X-0.3625X-1.075X0.3625X-1.075X0*%
%TO.C,R112*%
D10*
X177687500Y-45000000D03*
M02*"""
        with (
            patch.object(fab, "pad_centres", return_value={"R112.2": (27.6875, 55.0)}),
            patch.object(pdb1, "bores", return_value=[]),
        ):
            with self.assertRaisesRegex(ValueError, r"R112 top mask opening .*?-0\.0750 mm"):
                fab.check_mask(mask, True, {(27.688, 53.5): 0.5})
            self.assertEqual(fab.check_mask(mask, True, {(27.688, 52.75): 0.5}), 1)
            # The bounding boxes overlap, but the two rounded corners clear.
            self.assertEqual(fab.check_mask(mask, True, {(28.5, 53.5): 0.5}), 1)

    def test_bottom_mask_rejects_drill_contact(self):
        mask = """%TF.FileFunction,Soldermask,Bot*%
%MOMM*%
%FSLAX46Y46*%
%ADD10C,2*%
%TO.C,TP1*%
D10*
X150000000Y-100000000D03*
M02*"""
        with (
            patch.object(fab, "pad_centres", return_value={"TP1.1": (0, 0)}),
            patch.object(pdb1, "bores", return_value=[]),
        ):
            with self.assertRaisesRegex(ValueError, "TP1 bottom mask opening"):
                fab.check_mask(mask, False, {(0.75, 1): 0.5})
            self.assertEqual(fab.check_mask(mask, False, {(0.75, 1.1): 0.5}), 1)

    def test_tab_stencil_registration(self):
        stencil = """%TF.FileFunction,Paste,Top*%
%MOMM*%
%FSLAX46Y46*%
%ADD10R,4.1X5.2*%
D10*
%TO.C,Q101*%
X208700000Y-58650000D03*
X208700000Y-64350000D03*
X213300000Y-58650000D03*
X213300000Y-64350000D03*
M02*"""
        with patch.object(fab, "pad_centres", return_value={"Q101.2": (61, 38.5)}):
            fab.check_paste(stencil)
            for bad in (
                stencil.replace("5.2", "5.8"),
                stencil.replace("2133", "2135"),
                stencil.replace("Q101", "D101"),
            ):
                with self.assertRaises(ValueError):
                    fab.check_paste(bad)

    def test_partial_population_excludes_copper_and_other_sections(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "population.csv"
            components = ET.Element("export")
            specs = ET.SubElement(components, "components")
            for name in {key.split(".")[0] for key in fab.PIN_NET}:
                part = ET.SubElement(specs, "comp", ref=name)
                ET.SubElement(part, "value").text = name
                ET.SubElement(part, "footprint").text = "test:package"
            xml = out.with_suffix(".xml")
            ET.ElementTree(components).write(xml)
            parts = list(panel.components(fab.SOURCE / "bom.csv", xml, fab.pad_centres(True), fab.PIN_NET))
            self.assertEqual(len(parts), 132)
            rd = next(p for p in parts if p["ref"] == "J103")
            self.assertEqual(rd["pins"], [[1, 224, 73, "/M1_BUS"], [2, 216, 73, "/M1_SW"]])
            panel.populate(out, parts)
            with out.open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual({r["ref"] for r in rows}, set(fab.FITTED))
            self.assertEqual({r["ref"] for r in rows if int(r["5V_only"])}, {"U1", "J1", "J2", "C1"})
            self.assertEqual(
                {r["ref"] for r in rows if int(r["M1_only"])}, {fab.ref(1, k) for k in fab.CHANNEL}
            )

    def test_threshold_envelope_and_feedback(self):
        on, off = shunt.thresholds()
        self.assertAlmostEqual(on, 45.78498, places=4)
        self.assertAlmostEqual(off, 44.08930, places=4)
        rows = list(shunt.corners())
        self.assertEqual(len(rows), 256)
        for row in rows:
            self.assertLessEqual(row["on_v"], shunt.ON_V)
            self.assertLessEqual(row["off_v"], shunt.OFF_V)
            self.assertGreater(row["band_v"], 1.15)
            self.assertGreater(row["off_v"], 42)
        self.assertAlmostEqual(0.4 * shunt.UV_RATIO, 10.84)
        self.assertTrue(all(10 < r["rail_v"] < 11.1 for r in shunt.uvlo()))
        self.assertTrue(all(r["reference_ua"] > 80 for r in shunt.bias()))

    def test_no_cold_start_credit(self):
        cases = {(r["bus_mf"], r["bias_uf"], r["pulse_ms"]): r for r in shunt.cold_start(11.58)}
        self.assertEqual(cases[0.001, 0.67, 100]["status"], "NO_CREDIT")
        self.assertEqual(cases[0.25, 0.67, 20]["status"], "NO_CREDIT")
        self.assertEqual(cases[shunt.LOCAL_MIN_MF, 2.4, 10]["status"], "NO_CREDIT")
        self.assertEqual(cases[shunt.LOCAL_MIN_MF, 0.67, 20]["status"], "CHECK_TIMING")
        case = cases[shunt.LOCAL_MF, 0.67, 20]
        self.assertLess(case["bias_ready_us"], case["open_55_us"])
        self.assertAlmostEqual(case["open_60_us"], 1.8 * shunt.LOCAL_MF / 579 * 1e6)
        self.assertIn("CHECK_TIMING", {r["status"] for r in cases.values()})
        # Less reservoir charge can cost the complete typical UVLO band.
        self.assertTrue(any(r["nominal_margin_at_release_v"] < 0 for r in shunt.gate_charge()))
        self.assertAlmostEqual(shunt.idle_w(42), 1.815, delta=0.005)


if __name__ == "__main__":
    unittest.main()

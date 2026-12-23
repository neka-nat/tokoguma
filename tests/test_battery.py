"""Check the proposed pack interface and the analytical screens. No hardware I/O."""

import math
import unittest
from unittest.mock import patch

from tokoguma.onboard import (
    battery,
    bill,
    cassette,
    loads,
    power,
    protection,
    pwr1,
    shunt,
)
from tools import export_pwr1


class PackTests(unittest.TestCase):
    def test_complete_ordering_key_and_budget(self):
        parts = {key: (name, count, note) for key, name, count, note in bill.purchases()}
        model, count, note = parts["pack"]
        self.assertEqual(count, 1)
        for field in ("DNK-LTB10S1PC21P45B", "10S1P", "4.5 Ah", "20 A", "110×30×143"):
            self.assertIn(field, model)
        self.assertIn("150×120×50", note)
        self.assertIn("発注保留", note)
        charger, count, note = parts["charger"]
        self.assertEqual(count, 1)
        self.assertIn("CC/CV", charger)
        self.assertIn("42.0 V・1 A", note)
        self.assertEqual(loads.UNIT_G["pack"], 900)
        self.assertEqual(power.NOMINAL_V * power.AH, 162)
        self.assertLess(power.PLAN_A, battery.REQUIRED_A)
        self.assertLessEqual(battery.REQUIRED_A, battery.LISTED_A)

    def test_cad_contains_one_partitioned_envelope(self):
        pack = cassette.moving()["pack"]
        outer = pack.bounding_box()
        core = next(q for q in pack.children if q.label == "P45B_10S1P_20A_envelope").bounding_box()
        self.assertEqual(tuple(outer.size), battery.LIMIT_MM)
        self.assertEqual(tuple(core.size), (143, 110, 30))
        self.assertEqual(sorted(core.size), sorted(battery.LISTED_MM))
        self.assertEqual(tuple(core.min - outer.min), (3.5, 5, 10))
        self.assertEqual(tuple(outer.max - core.max), (3.5, 5, 10))
        self.assertEqual(outer.min.Z, -108)
        self.assertAlmostEqual(sum(p.volume for p in pack.children), math.prod(battery.LIMIT_MM))
        for i, child in enumerate(pack.children):
            for other in pack.children[:i]:
                self.assertFalse((other & child).solids())

    def test_divider_and_trip_polarity(self):
        self.assertEqual(pwr1.LAYOUT["U13"].nets, ("CLEAR_N", "GND", "S_UV", "S_OV", "VCC", "CLEAR_N"))
        with patch.object(battery, "LOW", 1100), self.assertRaisesRegex(ValueError, "PACK window"):
            export_pwr1.read_bom(export_pwr1.SOURCE / "bom.csv")
        rows = list(battery.window())
        self.assertEqual(len(rows), 12)
        for r in rows:
            node, edge, vf = r["input"], r["edge"], r["D10_V"]
            reference = 0.400 if edge == "rise" else 0.3945
            expected = reference * 121690 / (1690 if node == "UV" else 1130)
            self.assertAlmostEqual(r["pack_typ_V"] - vf, expected)
            self.assertLess(r["pack_min_V"], r["pack_typ_V"])
            self.assertLess(r["pack_typ_V"], r["pack_max_V"])
            self.assertEqual(r["assert_clear"], (node, edge) in {("UV", "fall"), ("OV", "rise")})
            if edge == "rise":
                if node == "OV":
                    self.assertGreater(r["pack_min_V"], battery.FULL_V)
                else:
                    self.assertLess(r["pack_max_V"], battery.START_V)
        with self.assertRaises(ValueError):
            battery.trip_v("VB", 0.4, 0.6)

    def test_j1_output_capacitance_and_unsensed_current(self):
        rows = {r["isolated_total_uF"]: r for r in battery.hold_up()}
        self.assertAlmostEqual(rows[0.1]["decay_ms"], 0.42, places=2)
        self.assertAlmostEqual(rows[10]["decay_ms"], rows[0.1]["decay_ms"] * 100)
        self.assertGreater(battery.UNSENSED_A, battery.IDLE_W / battery.FULL_V)
        for row in protection.current_limits():
            self.assertAlmostEqual(
                row["max_A"] + row["monitor_outside_RS1_A"] + row["margin_to_pack_A"], battery.REQUIRED_A
            )
            self.assertGreater(row["margin_to_pack_A"], 0)

    def test_source_headroom_and_motion(self):
        points = {(r["ocv_V"], r["source_ohm"], r["load_A"]): r for r in battery.load_line()}
        self.assertEqual(points[33, 0.25, 12]["J1_V"], 30)
        self.assertLess(points[33, 0.25, 12]["drive_headroom_V"], 0)
        self.assertAlmostEqual(points[36, 0.2, 12]["source_loss_W"], 28.8)
        self.assertGreater(points[36, 0.2, 12]["start_headroom_V"], 0)
        supply = {(r["voltage_V"], r["drive_bus_W"]): r for r in power.supply()}
        self.assertIsNone(supply[30, 0]["minutes_80pct_Wh"])
        self.assertAlmostEqual(supply[36, 200]["control_input_budget_W"], 34 / 0.88 + 0.5)
        self.assertAlmostEqual(supply[36, 200]["minutes_80pct_Wh"], 30.52, delta=0.01)
        for r in power.drive():
            if r["voltage_V"] == 30:
                self.assertTrue(r["trip_nominal"])
                self.assertFalse(r["within_reserve"] or r["within_12A"])
        case = next(
            r for r in power.drive() if r["voltage_V"] == 36 and r["torque_Nm"] == 4
            and r["rpm"] == 50 and r["active_legs"] == 4 and r["winding_C"] == 80
        )
        self.assertAlmostEqual(case["pack_input_A"], 14.41, delta=0.01)
        self.assertFalse(case["within_12A"])

    def test_esr_sensitivity_for_isolated_branch_only(self):
        rows = {(r["case"], r["events_Hz"]): r for r in protection.ripple(12.5165)}
        row = rows["XT_open_250us", 1]
        band = min(r["band_v"] for r in shunt.corners())
        self.assertLess(row["single_30m_step_V"], band)
        self.assertGreater(2 * row["single_30m_step_V"], band)
        self.assertAlmostEqual(row["single_30m_pulse_loss_W"], row["bank_pulse_rms_A"] ** 2 * 0.03)
        self.assertAlmostEqual(row["single_band_over_peak_mohm"] * row["peak_A"], band * 1000)
        self.assertIsNone(rows["PDB1_concentrated", 1]["single_30m_step_V"])

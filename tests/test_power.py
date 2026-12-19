"""Synthetic traces only, with deliberate faults. No hardware or CAN interface."""

import itertools
import math
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from tokoguma import bus as p
from tokoguma import records
from tokoguma.files import write_csv
from tokoguma.onboard import power, protection


class BusTests(unittest.TestCase):
    def test_open_circuit_time(self):
        case = p.Case("open", 50, None, 1, power.pulse_j(12))
        row, _ = p.simulate(case)
        self.assertEqual(row["status"], "STOP_60V")
        headroom = 0.001 * (60**2 - 42**2) / 2
        self.assertAlmostEqual(row["simulated_ms"], 50 * headroom / case.return_j)
        self.assertAlmostEqual(row["applied_j"], headroom)
        self.assertEqual(row["dump_j"], 0)

    def test_capacitor_and_dump_path_pulse_currents(self):
        # I = P/V with no dump. The event integration stops at the voltage limit.
        case = p.Case("open", 20, None, 2, 12)
        row, events = p.simulate(case)
        amps, integral = protection.capacitor_pulse(row, events)
        self.assertAlmostEqual(amps, 600 / 42)
        self.assertAlmostEqual(integral, 0.002 * 600 * math.log(60 / 42))
        # Only the capacitor supplies the resistor after the pulse.
        trace = [
            {"t_ms": 20, "event": "pulse_end", "bus_v": 50, "dump_a_after": 25},
            {"t_ms": 20 + 4 * math.log(50 / 47), "event": "off", "bus_v": 47, "dump_a_after": 0},
        ]
        amps, integral = protection.capacitor_pulse(row, trace)
        self.assertEqual(amps, 25)
        self.assertAlmostEqual(integral, 0.002 * (50**2 - 47**2) / 4)
        rows = [r for r in protection.ripple(12) if r["case"] == "PDB1_concentrated"]
        self.assertEqual(len(rows), 4)
        for r in rows:
            self.assertNotEqual(r["RD_path_A2s"], r["bank_pulse_A2s"])
            self.assertAlmostEqual(r["bank_pulse_rms_A"]**2, r["bank_pulse_A2s"] * r["events_Hz"])

    def test_diagnostics_and_balance(self):
        results = {}
        for row, events in power.regen(12):
            results[row["case"]] = row
            self.assertAlmostEqual(row["applied_j"], row["delta_cap_j"] + row["dump_j"])
            self.assertGreaterEqual(row["peak_v"], row["final_v"])
            self.assertTrue(all(a["t_ms"] <= b["t_ms"] for a, b in itertools.pairwise(events)))
        for key in ("PDB1_overload", "open_no_shunt", "XT_open_no_shunt", "local_cap_open"):
            self.assertEqual(results[key]["status"], "STOP_60V")
        self.assertEqual(results["PDB1_lag"]["status"], "MODEL_ONLY")
        for key in ("PDB1_10ms", "PDB1_onboard_C_only", "PDB1_lag_derated", "PDB1_lag_500us"):
            self.assertEqual(results[key]["status"], "MODEL_ONLY")
        self.assertEqual(results["XT_open_250us"]["status"], "MODEL_ONLY")
        self.assertEqual(results["XT_open_derated_250us"]["status"], "OVER_55V")
        self.assertEqual(results["PDB1_concentrated"]["status"], "MODEL_ONLY")

    def test_zero_delay_and_early_pulse_end(self):
        case = p.Case("instant", 50, p.Path(48, 44, 4.7, 0), 1, power.pulse_j(12))
        row, _ = p.simulate(case)
        self.assertAlmostEqual(row["peak_v"], 48)
        row, _ = p.simulate(replace(case, return_j=0.05))
        self.assertAlmostEqual(row["final_v"], math.sqrt(42**2 + 2 * 0.05 / 0.001))
        self.assertEqual(row["dump_j"], 0)
        for bad in (
            replace(case, pulse_ms=0),
            replace(case, cap_mf=math.nan),
            replace(case, path=p.Path(44, 48, 4.7, 0)),
        ):
            with self.assertRaises(ValueError):
                p.simulate(bad)

    def test_tolerance_sweep(self):
        rows = list(power.sweep(12))
        self.assertEqual(len(rows), 672)
        self.assertEqual({r["case"] for r in rows}, {"PDB1"})
        for r in rows:
            self.assertAlmostEqual(r["ohm"], power.RESISTOR * (1 + r["tol_pct"] / 100) + r["series_ohm"])
        trial = [
            r
            for r in rows
            if (r["pulse_ms"], r["cap_mf"], r["delay_us"], r["series_ohm"]) == (20, power.MIN_MF, 50, 0)
        ]
        self.assertEqual([r["tol_pct"] for r in trial], [-5, 0, 5])
        self.assertGreater(trial[0]["peak_a"], trial[-1]["peak_a"])
        self.assertLess(trial[-1]["peak_v"], 55)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.path = self.folder / "power.csv"

    def capture(self, rows, limit=20):
        write_csv(self.path, rows)
        return records.inspect_power(self.path, max_gap=5, voltage_error=0.5, stop_limit=limit)

    def trace(self):
        rows = []
        for i in range(10):
            r = dict.fromkeys(records.POWER, 0)
            r.update(
                t_us=5 * i,
                bat_v=41.5,
                block_v=42,
                ks_v=42,
                bus_v=47,
                branch_v=48,
                kfe_v=49,
                bat_a=0,
                branch_a=-2,
                w11_v=48,
                w11_a=1.5,
                pi_v=5,
                aux12_v=12,
                stop=int(2 <= i <= 4),
                drive=int(i < 3 or i >= 9),
                reset=int(i == 6),
                start=int(i == 8),
            )
            rows.append(r)
        return rows

    def test_observed_stop_and_signed_energy(self):
        r = self.capture(self.trace())
        self.assertEqual(r["status"], "REVIEW_ONLY")
        self.assertEqual(r["issues"], [])
        self.assertEqual(r["stop_delays_us"], [5])
        self.assertEqual(r["energy"]["bat_return_j"], 0)
        self.assertAlmostEqual(r["energy"]["branch_return_j"], 48 * 2 * 45e-6)
        self.assertAlmostEqual(r["energy"]["w11_j"], 48 * 1.5 * 45e-6)

    def test_pack_and_fused_branch_screen(self):
        rows = self.trace()
        rows[0].update(bat_a=12, bat_v=41.5, branch_a=4.9)
        self.assertEqual(self.capture(rows)["issues"], [])
        for a in (-5, 5):
            rows[0].update(bat_a=12.1, bat_v=42.6, branch_a=a)
            self.assertEqual(set(self.capture(rows)["issues"]),
                             {"pack_budget_review", "charge_limit_review", "branch_current_review"})

    def test_pack_loss_with_regenerated_bus_and_measurement_error(self):
        rows = self.trace()
        rows[0]["bat_v"] = 41.51
        self.assertIn("charge_limit_review", self.capture(rows)["issues"])
        rows[0]["bat_v"] = 30.4
        self.assertIn("pack_undervoltage_review", self.capture(rows)["issues"])
        rows = self.trace()
        for r in rows:
            r.update(bat_v=0 if r["stop"] else 40, stop=0, reset=0, block_v=47, ks_v=47)
        report = self.capture(rows)
        self.assertEqual(report["stop_delays_us"], [5])
        self.assertIn("pack_undervoltage_review", report["issues"])
        self.assertIn("unexpected_restart", report["issues"])
        rows[6]["reset"] = 1
        self.assertNotIn("unexpected_restart", self.capture(rows)["issues"])

    def test_external_overvoltage_requires_fresh_edges(self):
        rows = self.trace()
        for r in rows:
            r.update(bat_v=46 if r["stop"] else 40, stop=0, start=0, block_v=47, ks_v=47)
        report = self.capture(rows)
        self.assertEqual(report["stop_delays_us"], [5])
        self.assertIn("charge_limit_review", report["issues"])
        self.assertIn("unexpected_restart", report["issues"])
        rows[8]["start"] = 1
        self.assertNotIn("unexpected_restart", self.capture(rows)["issues"])

    def test_faults_and_missing_edges(self):
        rows = self.trace()
        rows[6]["reset"] = 0
        rows[7]["bat_a"] = -1
        rows[8]["kfe_v"] = 54.6
        rows[9]["t_us"] += 2
        result = self.capture(rows, limit=7)
        for error in (
            "unexpected_restart",
            "source_reverse_current_review",
            "over_target_kfe_v",
            "sampling_gap",
            "stop_too_slow_with_sampling_uncertainty",
        ):
            self.assertIn(error, result["issues"])
        rows = self.trace()
        rows[3]["drive"] = 1
        self.assertIn("incomplete_stop_capture", self.capture(rows[:4])["issues"])
        rows = self.trace()
        for row in rows:
            row["start"] = 1
        self.assertIn("unexpected_restart", self.capture(rows)["issues"])

    def test_open_thermal_chain_and_transient_capture(self):
        rows = self.trace()
        for row in rows:
            row["ts_open"], row["stop"] = row["stop"], 0
            row["assist_a"] = 2
        report = self.capture(rows)
        self.assertEqual(report["stop_delays_us"], [5])
        self.assertAlmostEqual(report["integral_A2s"]["assist"], 4 * 45e-6)
        self.assertEqual(report["issues"], [])
        rows[7]["reset"] = rows[6]["reset"] = 0
        rows[0].update(bat_v=-42, block_v=42)
        self.assertIn("unexpected_restart", self.capture(rows)["issues"])
        self.assertIn("U1_differential_limit", self.capture(rows)["issues"])
        rows[0]["ks_v"] = 20
        report = self.capture(rows)
        self.assertEqual(report["high"]["q1_vds_v"], 84)
        self.assertEqual(report["high"]["u1_diff_v"], 62)
        self.assertIn("sense_clamp_review", report["issues"])
        self.assertNotIn("U1_differential_limit", report["issues"])
        rows[0].update(block_v=109)
        self.assertIn("Q1_VDS_limit", self.capture(rows)["issues"])
        slow = [dict.fromkeys(records.THERMAL, 25) for _ in range(2)]
        slow[0]["t_s"] = 0
        slow[1]["ts4_c"] = 60
        write_csv(self.path, slow)
        self.assertIn("thermal_trip_region_review", records.inspect_slow(self.path, "thermal")["issues"])

    def test_bad_inputs_and_preserve_measurements(self):
        records.templates(self.folder)
        with self.assertRaises(ValueError):
            records.inspect_power(self.path, voltage_error=0.1, max_gap=20)
        for key, value in (("t_us", 0), ("kfe_v", float("nan")), ("drive", 2), ("branch_v", None)):
            rows = self.trace()
            rows[1][key] = value
            with self.assertRaises(ValueError):
                self.capture(rows)
        before = self.path.read_bytes()
        records.templates(self.folder)
        self.assertEqual(self.path.read_bytes(), before)
        self.path.write_text("t_us,bad\n0,1\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            records.inspect_power(self.path, voltage_error=0.1, max_gap=20)

    def test_slow_load_cycle(self):
        rows = [dict.fromkeys(records.LEG, 0) for _ in range(3)]
        rows[1].update(t_s=1, fz_n=40, tip_mm=2)
        rows[2].update(t_s=2, tip_mm=0.1)
        write_csv(self.path, rows)
        result = records.inspect_slow(self.path, "leg")
        self.assertEqual(result["high"]["fz_n"], 40)
        self.assertEqual(result["residual_tip_mm"], 0.1)
        write_csv(self.path, rows[:2])
        self.assertIn("unloaded_endpoints_missing", records.inspect_slow(self.path, "leg")["issues"])

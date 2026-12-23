"""Synthetic USB-C and F5 records only. No access to hardware."""

import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tokoguma import main, records
from tokoguma.files import write_csv
from tokoguma.onboard import pd


class PathBudget(unittest.TestCase):
    def test_12v_loop_and_trip_margins(self):
        rows = [r for mm in (145, 150, 155) for r in pd.w13_drop(mm)]
        self.assertEqual(len(rows), 972)
        self.assertFalse(any(r["over_screen"] for r in rows))
        self.assertAlmostEqual(max(r["W13_A"] for r in rows), 2.946, places=3)
        self.assertAlmostEqual(min(r["trip_margin_A"] for r in rows), 0.256, places=3)
        for r in rows:
            self.assertAlmostEqual(
                r["PD_input_V"] * r["W13_A"] * r["PD_efficiency"], r["USB_A"] * r["PD_source_V"]
            )
        with self.assertRaises(ValueError):
            pd.current(10, 26, 1)
        low, mid, high = pd.thresholds()
        self.assertLess(high["trip_A"], pd.U1_A)
        self.assertLess(low["OV_off_V"], high["OV_off_V"])
        self.assertLess(pd.U1_HIGH, low["OV_off_V"])
        self.assertLess(high["UV_on_V"], pd.U1_LOW - pd.U1_STEP)
        self.assertAlmostEqual(mid["rise_12V_ms"], 33.277, places=3)
        self.assertTrue(any(r["over_screen"] for r in pd.thermal()))

    def test_bridge_drop_and_primary_input(self):
        bridge = {(r["PD_source_V"], r["USB_A"], r["bridge_loop_mohm"]): r for r in pd.bridge()}
        self.assertAlmostEqual(bridge[5.1, 5, 30]["pi_V"], 4.95)
        self.assertFalse(bridge[5, 5, 40]["voltage_window_only"])  # exactly 4.8 V
        self.assertAlmostEqual(bridge[5, 5, 60]["pi_V"], 4.70)
        self.assertLess(max(r["F5_A"] for r in pd.input_path(300)), 3.15 * 0.75)


class Capture(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.path = self.folder / "capture.csv"
        self.rows = [
            dict(t_us=1000 * i, pd_in_v=11.7, w13_a=2.5 if i > 0 else 0.05,
                 port_v=5.10, pi_v=4.95 if i > 0 else 5.10, usb_a=5 if i > 0 else 0,
                 pd_5v5a=int(i >= 0), full_load=int(i > 0))
            for i in range(-1, 8)
        ]
        self.probes = dict(voltage_error=0.015, current_error=0.025, max_gap=1000)

    def pd_report(self, rows=None, seconds=0.006, **kwargs):
        write_csv(self.path, self.rows if rows is None else rows, columns=records.PD)
        return records.inspect_pd(self.path, min_load_s=seconds, **(self.probes | kwargs))

    def test_capture_never_releases(self):
        result = self.pd_report()
        self.assertEqual(result["status"], "REVIEW_ONLY")
        self.assertEqual(result["issues"], [])
        self.assertAlmostEqual(result["max_load_bridge_drop_v"], 0.15)
        self.assertAlmostEqual(result["longest_5A_s"], 0.006)
        self.assertEqual(result["min_load_pi_v"], 4.95)
        self.assertEqual((result["first_contract_us"], result["first_load_us"]), (0, 1000))
        self.assertAlmostEqual(result["min_load_PD1_efficiency_lower"], 5.085 * 4.975 / (11.715 * 2.525))
        self.assertIn("insufficient_continuous_5A_capture", self.pd_report(seconds=0.007)["issues"])

    def test_flag_contract_loss_errors_and_discontinuity(self):
        for key, value, reason in [
            ("pd_5v5a", 0, "lost_5V5A_contract"),
            ("pd_5v5a", 0, "missing_5V5A_contract"),
            ("pd_in_v", 7.01, "PD1_input_review"),
            ("pi_v", 4.815, "USB_undervoltage_review"),
            ("port_v", 5.24, "USB_overvoltage_review"),
            ("usb_a", 4.7, "USB_load_review"),
            ("usb_a", 5.1, "USB_overcurrent_review"),
            ("w13_a", 3.19, "W13_trip_margin_review"),
            ("w13_a", 2.9, "PD1_efficiency_review"),
            ("w13_a", -0.2, "reverse_or_probe_polarity"),
            ("w13_a", 0.2, "power_balance_review"),
            ("pi_v", 5.2, "bridge_probe_or_backfeed_review"),
        ]:
            with self.subTest(key=key, value=value):
                rows = self.rows.copy()
                rows[3] = dict(rows[3], **{key: value})
                self.assertIn(reason, self.pd_report(rows)["issues"])
        self.assertIn("missing_precontract_capture", self.pd_report(self.rows[1:])["issues"])
        self.assertIn("missing_prior_5V5A_contract", self.pd_report(self.rows[2:])["issues"])
        gap = self.pd_report(self.rows[:5] + self.rows[6:])
        self.assertIn("sampling_gap", gap["issues"])
        self.assertAlmostEqual(gap["longest_5A_s"], 0.002)
        for r in self.rows[2:]:
            r["w13_a"] = 3.3
        self.assertIn("W13_typical_timer_review", self.pd_report()["issues"])

    def test_invalid_or_empty(self):
        for kwargs in (dict(current_error=math.nan), dict(current_error=1), dict(max_gap=0),
                       dict(seconds=0), dict(voltage_error=-1)):
            with self.assertRaises(ValueError):
                self.pd_report(**kwargs)
        for rows in ([], self.rows[:1], self.rows[:3] * 2, self.rows + [dict(self.rows[-1], t_us=8200, full_load=2)]):
            with self.assertRaises(ValueError):
                self.pd_report(rows)
        records.templates(self.folder)
        for name in ("f5", "pd", "pd-temp", "u2"):
            path = self.folder / f"{name}.csv"
            self.assertEqual(list(records.samples(path, records.SCHEMAS[name])), [])
            path.write_text("preserve")
            records.templates(self.folder)
            self.assertEqual(path.read_text(), "preserve")

    def u2_capture(self, edits=(), skip=()):
        rows = [dict(t_us=i * 1000, tp6_v=12 if i else 0, tp3_v=11.85 if i >= 2 else 0,
                     tp5_v=1.33 if i >= 3 else 0, pd_in_v=11.7 if i >= 2 else 0,
                     w13_a=2.41 if i >= 3 else 0, full_load=int(i >= 3)) for i in range(9)]
        for i, fields in edits:
            rows[i].update(fields)
        write_csv(self.path, [r for i, r in enumerate(rows) if i not in skip], columns=records.U2)
        return records.inspect_u2(self.path, **self.probes)

    def test_u2_measured_observation_levels(self):
        startup = self.u2_capture()
        self.assertEqual(startup["issues"], [])
        self.assertEqual(startup["status"], "REVIEW_ONLY")
        self.assertEqual(startup["protection"], "NOT_ASSESSED")
        self.assertEqual([startup[k] for k in ("first_tp6_11v_us", "first_tp3_11v_us", "first_load_us")],
                         [1000, 2000, 3000])
        self.assertAlmostEqual(startup["max_load_W13_drop_v"], 0.15)
        self.assertIsNone(startup["next_tp3_11v_us"])
        args = ["tokoguma", "inspect", "u2", str(self.path), "--voltage-error-v", "0.015",
                "--current-error-a", "0.025", "--max-gap-us", "1000"]
        out = io.StringIO()
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(out):
            main()
        self.assertEqual(json.loads(out.getvalue()), startup)
        drop = self.u2_capture([(4, dict(tp3_v=6, pd_in_v=5.9)), (5, dict(tp3_v=10, pd_in_v=9.9))])
        self.assertEqual(drop["first_tp3_below_9v_us"], 4000)
        self.assertEqual(drop["next_tp3_11v_us"], 6000)
        self.assertEqual(set(drop["issues"]), {"TP3_dropout_review", "PD1_input_review"})

    def test_u2_never_infers_current_from_monitor_or_through_gaps(self):
        high = [(i, {"w13_a": 3.19}) for i in range(3, 9)]
        self.assertIn("W13_typical_timer_review", self.u2_capture(high)["issues"])
        broken = self.u2_capture(high, skip=[6])
        self.assertEqual(broken["longest_W13_over_us"], 2000)
        self.assertEqual(set(broken["issues"]), {"W13_trip_margin_review", "sampling_gap"})
        for i, fields, reason in [
            (0, {"tp6_v": 3}, "missing_pretrigger"),
            (2, {"full_load": 1}, "load_before_observed_rise"),
            (3, {"tp5_v": 5.99}, "U2_voltage_review"),
            (4, {"w13_a": 0}, "W13_current_missing"),
            (5, {"pd_in_v": 12.3}, "W13_probe_or_backfeed_review"),
            (6, {"tp6_v": -2}, "reverse_or_probe_polarity"),
        ]:
            with self.subTest(field=fields):
                self.assertIn(reason, self.u2_capture([(i, fields)])["issues"])
        with self.assertRaises(ValueError):
            self.u2_capture([(4, {"full_load": 2})])
        self.assertIn("missing_load_interval", self.u2_capture(skip=range(4, 9))["issues"])
        self.assertIn("missing_12V_start", self.u2_capture(skip=range(2, 9))["issues"])

    def test_single_f5_start_with_error(self):
        def report(peak, start=0, final=1):
            rows = [dict(t_us=1000*i, u1_in_v=v, f5_a=a)
                    for i, (v, a) in enumerate([(start, 0), (40, peak), (42, final)])]
            write_csv(self.path, rows, columns=records.F5)
            return records.inspect_f5(self.path, **self.probes)
        safe = report(10)
        self.assertAlmostEqual(safe["integral_A2s"], 0.1005)
        self.assertGreater(safe["with_probe_error_A2s"], safe["integral_A2s"])
        self.assertEqual(safe["issues"], [])
        self.assertIn("missing_pretrigger", report(10, start=12)["issues"])
        self.assertIn("F5_repetition_review", report(51.65)["issues"])
        self.assertIn("F5_melt_review", report(120)["issues"])

        self.assertIn("incomplete_start_or_settling", report(10, final=0)["issues"])
        rows = [dict(t_us=i, u1_in_v=v, f5_a=a)
                for i, (v, a) in enumerate([(0, 0), (40, 10), (14, 0), (42, 1)])]
        write_csv(self.path, rows, columns=records.F5)
        self.assertIn("U1_input_dropout_review", records.inspect_f5(self.path, **self.probes)["issues"])

    def test_temperature_and_current_share_the_same_interval(self):
        def report(rows):
            write_csv(self.path, rows, columns=records.PD_TEMP)
            return records.inspect_pd_temp(
                self.path, temperature_error=2, current_error=0.03, max_gap=1, min_load_s=6
            )
        rows = [dict(dict.fromkeys(records.PD_TEMP, 25), t_s=i, pd_5v5a=1, usb_a=5,
                     u1_case_c=40 + 2*i, ambient_c=20+i) for i in range(7)]
        result = report(rows)
        self.assertEqual(result["status"], "REVIEW_ONLY")
        self.assertEqual(result["equilibrium"], "NOT_ASSESSED")
        self.assertEqual(result["max_rise_C"]["u1_case_c"], 26)
        self.assertEqual(result["longest_5A_s"], 6)
        self.assertEqual(result["issues"], [])
        out = io.StringIO()
        args = ["tokoguma", "inspect", "pd-temp", str(self.path), "--current-error-a", "0.03",
                "--temperature-error-c", "2", "--max-gap-s", "1", "--min-load-s", "6"]
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(out):
            main()
        self.assertEqual(json.loads(out.getvalue()), result)
        self.assertIn("sampling_gap", report(rows[:3] + rows[4:])["issues"])
        for flag, amp in ((0, 5), (1, 4.1)):
            rows[3].update(u1_case_c=108, w13_c=78, pd_5v5a=flag, usb_a=amp)
            r = report(rows)
            self.assertEqual(r["longest_5A_s"], 2)
            self.assertEqual(set(r["issues"]), {"load_or_contract_interrupted", "W13_temperature_review",
                                               "U1_case_temperature_review", "insufficient_continuous_5A_capture"})
        rows[3]["pd_5v5a"] = 2
        with self.assertRaises(ValueError):
            report(rows)

    def test_cli(self):
        self.pd_report()
        args = ["tokoguma", "inspect", "pd", str(self.path), "--voltage-error-v", "0.015",
                "--current-error-a", "0.025", "--max-gap-us", "1000", "--min-load-s"]
        out = io.StringIO()
        with patch.object(sys, "argv", args + ["0.006"]), contextlib.redirect_stdout(out):
            main()
        self.assertEqual(json.loads(out.getvalue())["status"], "REVIEW_ONLY")
        for argv, code in [(args + ["1"], 1), (args[:-1], 2), (args + ["1", "--stop-limit-us", "5"], 2)]:
            with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                main()
            self.assertEqual(error.exception.code, code)

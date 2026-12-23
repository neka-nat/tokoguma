"""Synthetic and ngspice-backed regressions. Never access an attached board."""

import csv
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

from electronics.PWR1.firmware import replay_all
from tokoguma.onboard import battery, contact, shunt
from tools.spice import (
    board,
    burst,
    cases,
    charge,
    controller,
    efuse,
    engine,
    midpoint,
    pack,
    regen,
    run,
    timing,
)
from tools.spice.__main__ import EFUSE_QUICK, QUICK, report


class Contracts(unittest.TestCase):
    def test_optional_breaker_cases_and_pins(self):
        variants = list(efuse.cases())
        names = {p.name for p in variants}
        self.assertEqual(len(names), 24)
        self.assertEqual(len({replace(p, name="") for p in variants}), len(variants))
        self.assertFalse(EFUSE_QUICK - names)
        self.assertFalse(names & {p.name for p in cases.matrix(True)})
        for p in variants:
            d = efuse.deck(p)
            self.assertEqual(d.body, efuse.deck(cases.finer(p)).body)
            self.assertEqual(d.step, 2 * efuse.deck(cases.finer(p)).step)
            self.assertEqual(d.text().count(".include tps25944l.lib"), 1)
            self.assertIn("R5 imon 0 10.5k", d.body)
            self.assertIn("R4 ilim 0 24.9k", d.body)
            self.assertIn("C3 slew 0 33n", d.body)
            self.assertIn("XU2 en 0 pg ilim slew imon ovp 0\n"
                          "+ sw sw sw sw sw flt vin vin vin vin vin 0 0 TPS25944L_TRANS", d.body)
            self.assertIn("v(xu2.time_out)", d.probes.split())
            self.assertEqual("Bx pd" in d.body, p.mode == "overload")
            self.assertEqual(p.sag_v > 0, p.mode in ("dip", "step"))
            self.assertNotIn(str(engine.ROOT), d.text())
            self.assertNotIn("v(pi)", d.probes)
        for bad in (dict(mode="other"), dict(usb_a=0), dict(limit_a=-1),
                    dict(rise_ms=56), dict(step_us=0), dict(mode="step"),
                    dict(mode="dip", sag_v=12), dict(mode="overload"), dict(cap_uf=np.nan)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                efuse.deck(efuse.Efuse("bad", **bad))

    def test_monitoring_latch_and_sustained_recovery(self):
        # Synthetic model states only. The breaker's timer is distinct
        # from crossings of a current threshold or a fast comparator.
        p = efuse.Efuse("monitor")
        ms = np.array([0, 1, 20, 40, 55, 58, 61, 62, 63, 64, 65, 66, 68, 70, 100, 115])
        w = {key: np.zeros_like(ms, float) for key in efuse.PROBES.split()}
        w["time"] = ms / 1000
        w["v(xu2.enable)"][1:] = w["v(xu2.ovpb)"][1:] = 1
        w["v(vin)"][1:] = 12
        w["v(j2)"][3:] = 11.9
        w["v(pd)"][3:] = 11.7
        w["v(imon)"][4:10] = 1.33
        w["i(vprobe)"][4:10] = w["i(lw13)"][4:10] = 2.41
        before = efuse.metrics(p, w)
        self.assertEqual(before["status"], "MODEL_ONLY")
        self.assertAlmostEqual(before["TP5_at58_V"], 1.33)
        self.assertAlmostEqual(before["plateau_A"], 2.41)
        self.assertIsNone(before["TP3_again_ms"])
        w["v(xu2.enable)"][7:10] = 0
        w["v(j2)"][7:10] = 6.5
        recovered = efuse.metrics(p, w)
        self.assertEqual(recovered["status"], "U2_UV")
        self.assertGreater(recovered["TP3_again_ms"], 64)
        w["v(xu2.enable)"][7:10] = 1
        w["v(xu2.fasttrip)"][7] = 1
        w["v(xu2.time_out)"][11:] = 1
        w["v(j2)"][11:] = 0.6
        trip = efuse.metrics(p, w)
        self.assertEqual(trip["status"], "U2_TIMEOUT")
        self.assertLess(trip["fast_ms"], trip["timer_ms"])
        self.assertIsNone(trip["TP3_again_ms"])
        self.assertEqual(trip["TP3_end_V"], 0.6)
        self.assertEqual(trip["TP6_end_V"], 12)
        with self.assertRaises(ValueError):
            efuse.metrics(p, {key: v[:-1] for key, v in w.items()})
        with self.assertRaisesRegex(ValueError, "time step changes status"):
            run.compare({"monitor": before, "monitor_fine": trip}, {"monitor"})
        with self.assertRaisesRegex(ValueError, "TP5_at58_V"):
            run.compare({"monitor": before, "monitor_fine": before | {"TP5_at58_V": 1}}, {"monitor"})

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional")
    def test_inline_scripts_parse_before_running_transients(self):
        page = (engine.ROOT / "tools/spice/report.html").read_text()
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        subprocess.run(["node", "--check"], input=script, text=True, check=True)

    def test_pcb_and_passives(self):
        board.validate()
        with (
            patch.object(shunt, "FILTER_PF", 220),
            self.assertRaisesRegex(ValueError, "C103"),
        ):
            board.validate()
        self.assertAlmostEqual(board.length("RD4"), 0.255)
        self.assertIn("C103 vs 0 2200p", regen.deck(regen.Regen("xt")).text())

    def test_open_xt_keeps_upstream_caps_when_fuses_are_intact(self):
        one = regen.Regen("xt4_only", branches=1, banks=4)
        text = regen.deck(one).text()
        for i in range(1, 5):
            self.assertIn(f"Cbank{i} bank{i}", text)
            self.assertEqual(f"Rfeed{i} " in text, i == 4)
            self.assertEqual(f"X{i} " in text, i == 4)
        with self.assertRaises(ValueError):
            regen.deck(replace(one, banks=0))

    def test_contact_load_matches_the_board(self):
        p = charge.Charge("proof")
        text = charge.deck(p, charge.Schedule()).text()
        self.assertIn("RS2 tap link2b 0.004", text)
        self.assertIn("C50 k2_f 0 2.2n", text)
        self.assertIn("R95 mosi 0 47k", text)
        fitted = board.pads(board.export_pwr1.SOURCE / "PWR1.kicad_pcb")
        for n in range(98, 106):
            pins = fitted[f"R{n}"][1]
            nodes = [
                "test_bus" if pins[i] == "BUS" else pins[i].lower() for i in (1, 2)
            ]
            self.assertIn(f"R{n} {' '.join(nodes)} 30.0\n", text)
        for changes in (
            {"sense_corner": 2},
            {"filter_nf": 0},
            {"late_open_ms": -1},
            {"late_pole": "left"},
            {"late_pole": "invalid"},
            {"guard_corner": 2},
            {"guard_nf": 0},
            {"clear_pf": 0},
            {"coss_pf": 0},
            {"bounce_us": 1},
            {"late_open_ms": 1321, "bounce_us": 5},
            {"link_k": 0},
            {"link_ua": -5},
            {"input_ua": -1},
            {"feedback_us": -100},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                charge.deck(replace(p, **changes), charge.Schedule())

    def test_motor_wire_open_isolates_the_correct_terminal(self):
        normal = regen.Regen("knee", injection="kfe")
        for cut, suffix in [("W1", "haa"), ("W2", "hfe"), ("W3", "")]:
            net = regen.deck(replace(normal, cut=cut))
            self.assertEqual(net.text().count(" 1000000000.0\n"), 1)
            self.assertIn(f"line{suffix} 1000000000.0", net.text())
            self.assertIn(f"i(lmotor{suffix})", net.probes)
        for changes in (
            dict(cut="W4"),
            dict(cut="W1", injection="lumped"),
            dict(bias_uf=0),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                regen.deck(replace(normal, **changes))

    def test_midpoint_corners_and_power_off_gate(self):
        values = midpoint.limits()
        self.assertEqual(values["corners"], 1024)
        self.assertAlmostEqual(values["trip_min_V"], 10.525, delta=0.001)
        self.assertAlmostEqual(values["trip_max_V"], 22.293, delta=0.001)
        self.assertGreater(values["overlap_min_V"], 0.1)
        self.assertGreater(values["idle_min_V"], 0.23)
        for key in ("peak_60_V", "top_short_60_V", "bottom_open_60_V"):
            self.assertLess(values[key], 4.7)
        self.assertLess(values["clear_sink_mA"], 1.2)
        self.assertGreater(values["g3_47k_60V_10uA"], 1.2)
        self.assertLess(values["g3_4.7k_60V_10uA"], 0.24)
        p = charge.Charge("guard")
        text = charge.deck(p, charge.Schedule(100, 200, 260, 450, reset=350.25)).text()
        self.assertIn("R85 link2b 0 39k", text)
        self.assertIn("C51 k2_p 0 2.2n", text)
        self.assertIn("Coss6 pre sw2 800p", text)
        self.assertIn("Coss10 sw2 boostd 800p", text)
        self.assertIn("R32 vg clr 4700", text)
        self.assertIn("Vrequest cmd 0 pwl(0 0 200m 0 200.001m 5 450m 5", text)
        self.assertIn("Vrun1 c1 0 pwl(0 5 360.25m 5", text)

    def test_sustained_and_short_u17_clear(self):
        p = charge.Charge("reset")
        w = {"time": np.arange(160) * 1e-9, "v(clr)": np.full(160, 5.0)}
        self.assertIsNone(midpoint.reset_ms(p, w))
        w["v(clr)"][10:20] = 0
        self.assertIsNone(midpoint.reset_ms(p, w))
        w["v(clr)"][45:58] = 0
        w["v(clr)"][80:] = 0
        self.assertAlmostEqual(midpoint.reset_ms(p, w) * 1e6, 44.8 + 100 + 19)
        self.assertIsNone(midpoint.reset_ms(replace(p, guard=False), w))
        w["v(clr)"][0] = 0
        with self.assertRaises(ValueError):
            midpoint.reset_ms(p, w)

    def test_cases_are_unique_and_repeatable(self):
        for ti in (False, True):
            ps = cases.matrix(ti)
            names = {p.name for p in ps}
            if ti:
                self.assertFalse(QUICK - names)
            self.assertEqual(len(names), len(ps))
            self.assertEqual(len({replace(p, name="") for p in ps}), len(ps))
            self.assertEqual(
                {p.name.removesuffix("_fine") for p in ps if p.name.endswith("_fine")},
                cases.CHECKS,
            )
            self.assertEqual(
                sum(isinstance(p, regen.Regen) and p.vendor for p in ps), 3 if ti else 0
            )
            for p in ps:
                if isinstance(p, regen.Regen):
                    d = regen.deck(p)
                elif isinstance(p, charge.Charge):
                    d = charge.deck(p, charge.Schedule())
                elif isinstance(p, pack.Loss):
                    d = pack.loss(p)
                elif isinstance(p, controller.Controller):
                    d = controller.deck(p)
                else:
                    d = pack.enable(p)
                self.assertTrue(d.text().endswith(".end\n"))
                self.assertNotIn(str(engine.ROOT), d.text())
                self.assertEqual(len(set(d.probes.split())), len(d.probes.split()))
        with self.assertRaises(ValueError):
            regen.deck(regen.Regen("bad", branches=3))
        with self.assertRaises(ValueError):
            pack.loss(pack.Loss("bad", total_uf=0.01))

    def test_incomplete_transients(self):
        d = engine.Deck("rc", "", "v(out)", 0.5, 0.25)
        header = (
            b"Plotname: Transient Analysis\nFlags: real\nNo. Points: 3\nNo. Variables: 2\n"
            b"Variables:\n0 time time\n1 v(out) voltage\nBinary:\n"
        )
        values = np.array([[0.0, 0.0], [0.25, 2.0], [0.5, 4.0]])
        raw = header + values.tobytes()
        data = engine.waveform(raw, d)
        np.testing.assert_equal(data["v(out)"], [0, 2, 4])
        for broken in (
            raw[:-8],
            raw + b"x",
            raw.replace(b"out", b"wrong"),
            raw.replace(b"real", b"complex"),
            header + values[::-1].tobytes(),
            header + (values * np.nan).tobytes(),
        ):
            with self.assertRaises(ValueError):
                engine.waveform(broken, d)
        with self.assertRaises(ValueError):
            engine.waveform(raw, replace(d, stop=1))
        with self.assertRaises(ValueError):
            engine.waveform(raw, replace(d, step=0.20))

    def test_first_60v_only(self):
        w = {
            "time": np.array([0.0, 0.4, 1]),
            "v(a)": np.array([42.0, 42, 69]),
            "v(b)": np.array([42.0, 58, 64]),
        }
        clipped, stopped = engine.truncate(w, ["v(a)", "v(b)"], 60)
        self.assertTrue(stopped)
        self.assertAlmostEqual(clipped["time"][-1], 0.6)
        self.assertAlmostEqual(clipped["v(a)"][-1], 51)
        self.assertAlmostEqual(clipped["v(b)"][-1], 60)
        same, stopped = engine.truncate(w, ["v(a)", "v(b)"], 70)
        self.assertFalse(stopped)
        self.assertIs(same, w)
        with self.assertRaises(ValueError):
            engine.truncate(w, ["v(a)"], 40)

    def test_peak_and_minimum_survive_report(self):
        x = np.linspace(0, 1, 13001)
        a = np.zeros_like(x)
        b = np.ones_like(x)
        a[19], b[17], b[-2] = 70, -10, 7
        sample = run.compact({"time": x, "a": a, "b": b}, ["a", "b"], 12)
        self.assertEqual(
            (max(sample["a"]), min(sample["b"]), max(sample["b"])), (70, -10, 7)
        )
        self.assertEqual((sample["ms"][0], sample["ms"][-1]), (0, 1000))
        self.assertTrue(all(np.diff(sample["ms"]) > 0))

    def test_bad_convergence_blocks_report(self):
        a = {"status": "MODEL_ONLY", "bus_V": 46.0}
        with patch.object(run, "CHECKS", {"demo"}):
            for b in (
                {"status": "OVER_55V", "bus_V": 46.0},
                {"status": "MODEL_ONLY", "bus_V": 47.0},
                {"status": "MODEL_ONLY", "bus_V": None},
                {"status": "MODEL_ONLY", "bus_V": np.nan},
            ):
                with self.assertRaises(ValueError):
                    run.compare({"demo": a, "demo_fine": b})

    def test_no_stale_pack_or_spurious_contact(self):
        self.assertEqual(charge.contact(charge.Charge("a"), 100, 120, False), "0")
        self.assertEqual(charge.contact(charge.Charge("a"), 100, 170, True), "0")
        self.assertEqual(charge.control(0), "5")
        self.assertIn("130m", charge.contact(charge.Charge("a"), 100, 170, False))
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "data").write_text("existing")
            with self.assertRaisesRegex(ValueError, "empty directory"):
                run.run(Path(folder), "missing", None, 1)
            self.assertEqual(Path(folder, "data").read_text(), "existing")
            with self.assertRaisesRegex(ValueError, "empty directory"):
                burst.simulate(Path(folder), "missing", 1)
            self.assertEqual(Path(folder, "data").read_text(), "existing")


class RepeatedBraking(unittest.TestCase):
    def test_spectrum_excludes_dc_and_handles_nyquist(self):
        for n in (4095, 4096):
            t = np.arange(n) / n
            x = 2 + np.sqrt(2) * (
                1.2 * np.sin(2 * np.pi * 120 * t) + 0.87 * np.cos(2 * np.pi * 1000 * t)
            )
            if not n % 2:
                x += np.cos(np.pi * np.arange(n))
            ans = burst.spectrum(x, 1, 1200)
            self.assertAlmostEqual(ans["fft_A"], np.sqrt(np.mean(x * x)))
            self.assertAlmostEqual(ans["low_A"], 0)
            self.assertAlmostEqual(
                ans["equiv_A"] if n % 2 else ans["lower_step_A"],
                np.sqrt(5 + (0 if n % 2 else 1 / 0.87**2)),
            )
        self.assertAlmostEqual(
            burst.spectrum(np.full(64, 3.0), 0.1, 1200)["equiv_A"], 0
        )
        with self.assertRaises(ValueError):
            burst.spectrum([1, np.nan], 1, 1200)

    def test_ripple_with_linear_segments_and_irregular_sampling(self):
        t = np.array([0, 0.0001, 0.0004, 0.0005, 0.001])
        current = np.array([0, 0.2, 0.8, 1.0, 0])
        ans = burst.ripple(t, current, 1200)
        self.assertAlmostEqual(ans["mean_A"], 0.5)
        self.assertAlmostEqual(ans["rms_A"], np.sqrt(1 / 3))
        self.assertAlmostEqual(ans["rms_A"], ans["fft_A"], places=6)
        self.assertGreaterEqual(ans["lower_step_A"], ans["equiv_A"])
        self.assertEqual(ans["rated_A"], 3.35)
        with self.assertRaises(ValueError):
            burst.ripple(t[::-1], current, 1200)

    def test_burst_uses_one_pdb1_reservoir(self):
        trials = list(burst.comparisons())
        self.assertEqual(len({t.circuit.name for t in trials}), len(trials))
        for t in trials:
            net = burst.deck(t)
            self.assertEqual(t.uf, 1200)
            self.assertEqual(net.text().count("C106 "), 1)
            self.assertIn("i(l.x4.lcap)", net.probes)
        for changes in (
            dict(branches=1),
            dict(cut="W3"),
            dict(initial=0),
            dict(step_us=0),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                burst.deck(replace(t, circuit=replace(t.circuit, **changes)))

    def test_complete_periods_before_any_ripple_claim(self):
        t = next(burst.comparisons())
        ts = np.arange(31) * t.period / 10
        v = np.full_like(ts, 42)
        curr = np.full_like(ts, t.circuit.joules / 42 / t.period)
        w = {
            "time": ts,
            "v(kfe)": v,
            "v(bus)": v,
            "v(x4.store)": v,
            "v(x4.gate)": ts * 0,
            "i(vregen)": curr,
            "i(l.x4.lrd)": curr,
            "i(l.x4.lcap)": ts * 0,
        }
        good = burst.analyze(t, w)
        row, caps, pulses = good
        self.assertEqual(len(pulses), 3)
        self.assertAlmostEqual(row["rd_W"], t.circuit.rd * curr[0] ** 2)
        self.assertAlmostEqual(caps[0]["equiv_A"], 0)
        for key, value, reason in (
            ("v(bus)", 61, "60 V"),
            ("i(vregen)", 0, "incorrect energy"),
        ):
            broken = w[key].copy()
            broken[10] = value
            with self.assertRaisesRegex(ValueError, reason):
                burst.analyze(t, {**w, key: broken})
        with self.assertRaisesRegex(ValueError, "incomplete"):
            burst.analyze(t, {k: x[:-1] for k, x in w.items()})
        coarse = dict(row, case=row["case"] + "_coarse", step_us=row["step_us"] * 2)
        self.assertTrue(burst.compare((coarse, caps, pulses), good))
        with self.assertRaisesRegex(ValueError, "over_nominal"):
            burst.compare(({**coarse, "over_nominal": True}, caps, pulses), good)
        with self.assertRaisesRegex(ValueError, "equiv_A"):
            burst.compare((coarse, [dict(caps[0], equiv_A=0.04)], pulses), good)

        # A slow shunt cycle can move energy between successive pulses.
        # Its overall average alone must not hide an excessive discrepancy.
        calls = []

        def simulate(trial, always=False):
            p = trial.circuit
            calls.append(p.step_us)
            record = dict(row, case=p.name, step_us=p.step_us)
            shift = (
                0.17
                if p.name.endswith("_coarse") and (always or p.step_us >= 1.6)
                else 0
            )
            energy = [
                dict(q, rd_J=q["rd_J"] + shift * (q["pulse"] - 2)) for q in pulses
            ]
            return record, caps, energy

        with patch("builtins.print"):
            pair, checks, history = burst.solve_pair(t, simulate)
            self.assertEqual(calls, [0.8, 1.6, 0.4, 0.8])
            self.assertEqual([r["step_us"] for r, _, _ in pair], [0.4, 0.8])
            self.assertEqual(len(history), 1)
            self.assertIn("pulse3_rd_J", history[0]["reason"])
            self.assertEqual(
                {(c["coarse_us"], c["fine_us"]) for c in checks}, {(0.8, 0.4)}
            )
            calls.clear()
            with self.assertRaisesRegex(burst.NotConverged, "pulse3_rd_J"):
                burst.solve_pair(t, lambda trial: simulate(trial, always=True))
            self.assertEqual(calls, [0.8, 1.6, 0.4, 0.8, 0.2, 0.4])
        for key, value in (("over_step", True), ("peak_V", np.nan)):
            calls.clear()

            def broken_pair(trial, key=key, value=value):
                r, c, energy = simulate(trial)
                if trial.circuit.name.endswith("_coarse"):
                    r[key] = value
                return r, c, energy

            with self.assertRaisesRegex(ValueError, key):
                burst.solve_pair(t, broken_pair)
            self.assertEqual(calls, [0.8, 1.6])


@unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
class Supervisor(unittest.TestCase):
    def test_replay_fails_on_incomplete_or_impossible_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = charge.compile_replay(folder)
            for data in (
                "500 500 50 29 1",
                "500 500 50 29 1 1",
                "500 500 50 29 1 2 0",
                "500 500 50 29 1 0 2",
                "1024 500 50 29 1 1 1",
                "500 500 50 29 1 0 0 0",
                "500 500 50 +29 1 0 0",
                "500 500 50 100002 1 0 0",
                "500 500 50 29 1 0 0x",
            ):
                with self.subTest(data=data):
                    res = subprocess.run(
                        [exe, "--replay"],
                        check=False,
                        input=data + "\n",
                        text=True,
                        capture_output=True,
                    )
                    self.assertNotEqual(res.returncode, 0)

    def test_real_supervisor_with_synthetic_sag(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = charge.compile_replay(folder)

            # K2 is requested at 112 ms. K3 drive ends 60 ms later.
            # ADC samples precede the corresponding output change.
            def current(ms):
                return (
                    29
                    if any(
                        start < ms - 172 <= end
                        for start, end in ((32, 80), (752, 800), (1232, 1336))
                    )
                    else 25
                )

            def replay(drop):
                text = "".join(
                    f"567 567 {567 - (drop if i > 50 else 0)} {current(i * 4)} 1 {int(i > 28)} {int(i > 28)}\n"
                    for i in range(1, 451)
                )
                res = subprocess.run(
                    [exe, "--replay"],
                    input=text,
                    text=True,
                    capture_output=True,
                    check=True,
                )
                return np.array(
                    [line.split() for line in res.stdout.splitlines()[1:]], dtype=int
                )

            good = replay(0)
            self.assertEqual(np.flatnonzero(good[:, 1])[0] * 4 + 4, 72)
            self.assertEqual(np.flatnonzero(good[:, 0] & 2)[0] * 4 + 4, 112)
            self.assertEqual(np.flatnonzero(good[:, 2])[0] * 4 + 4, 972)
            self.assertEqual(
                (np.flatnonzero(np.diff(good[:, 5], prepend=0)) * 4 + 4 - 172).tolist(),
                [32, 80, 752, 800, 1232, 1336],
            )
            for drop in (-9, -3, 3, 9):
                bad = replay(drop)
                self.assertFalse(bad[:, 2].any())
                self.assertEqual(bad[-1, 0], 0)
                self.assertNotEqual(bad[-1, 4], 0)


@unittest.skipUnless(
    shutil.which("ngspice"), "install ngspice to run the circuit tests"
)
class Transients(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engine = engine.Engine(folder.name)

    def test_unrecognized_spice_library_is_not_loaded(self):
        path = self.engine.folder / "tlv1805.lib"
        path.write_text("incorrect file")
        with self.assertRaisesRegex(ValueError, "SNOM764"):
            engine.Engine(self.engine.folder, tlv1805=path)
        with self.assertRaisesRegex(ValueError, "Missing TLV1805"):
            self.engine.run(regen.ramp(True))
        with self.assertRaisesRegex(ValueError, "SLVMAA6"):
            engine.Engine(self.engine.folder, tps25944l=path)
        with self.assertRaisesRegex(ValueError, "Missing TPS25944L"):
            self.engine.run(efuse.deck(efuse.Efuse("missing")))

    def test_filter_tradeoff(self):
        def evaluate(pf):
            p = regen.Regen("esr", ms=20, esr=0.09, c_filter_pf=pf)
            row, _ = regen.analyze(p, self.engine.run(regen.deck(p)))
            return row

        old, new = evaluate(220), evaluate(shunt.FILTER_PF)
        self.assertLess(new["switches"], old["switches"] * 0.6)
        self.assertGreater(new["min_period_us"], old["min_period_us"] * 2)
        self.assertGreater(new["cap_loss_J"], old["cap_loss_J"])
        self.assertLess(new["max_V"], 47)

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_archived_report_and_time_origins(self):
        selected = {
            "xt5",
            "pd_normal",
            "k2_32_32",
            "loss_10_3",
            "start_stiff_1",
            "nominal",
            "late_1159",
        }
        checks = {"xt5", "loss_10_3"}
        subset = [
            p
            for p in cases.matrix()
            if p.name in selected or p.name.removesuffix("_fine") in checks
        ]
        root = self.engine.folder / "trial.1"
        with (
            patch.object(run, "CHECKS", checks),
            patch.object(run, "matrix", return_value=subset),
        ):
            info = run.run(root, "ngspice", None, 2)
            report(root)
        self.assertEqual((info["cases"], info["half_step_repeats"]), (7, 2))
        self.assertEqual(info["polling_replays"], 72)
        self.assertEqual(info["timing_replays"], 1491)
        self.assertEqual(info["midpoint"]["corners"], 1024)
        with (root / "timing.csv").open(encoding="utf-8-sig") as f:
            clocks = list(csv.DictReader(f))
        self.assertEqual(len(clocks), info["timing_replays"])
        self.assertEqual({int(x["clock_pct"]) for x in clocks}, set(range(90, 111)))
        self.assertEqual(len(clocks), 1491)
        self.assertLess(max(int(x["initial_low_ms"]) for x in clocks), 60)
        self.assertLess(max(int(x["r04_reject_ms"]) for x in clocks), 80)
        self.assertGreaterEqual(min(float(x["pi_after_probe_ms"]) for x in clocks), 22)
        self.assertLess(max(float(x["pi_after_probe_ms"]) for x in clocks), 39)
        self.assertGreaterEqual(min(int(x["probe_stuck_trials"]) for x in clocks), 12)
        # First ambiguous stuck-low onset must be AFTER the final sample.
        self.assertGreater(
            min(float(x["first_stuck_after_probe_ms"]) for x in clocks), 3.99
        )
        self.assertEqual(max(int(x["stuck_low_ready_ms"]) for x in clocks), 56)
        self.assertLessEqual(max(int(x["lost_rdy_ms"]) for x in clocks), 43)
        with (root / "adc/nominal.csv").open() as f:
            saved = list(csv.DictReader(f))
        for row in saved:
            if int(row["ms"]) > 1748:
                row["rdy"] = 0
        with self.assertRaisesRegex(ValueError, "healthy link dropped"):
            list(timing.clock_sweep(saved, charge.TICK))
        self.assertEqual(len((root / "polling.csv").read_text().splitlines()), 73)
        # Preserve file:// use without asking a browser to parse hundreds
        # of MB as one JSON string. Each case is independently decodable.
        for name, keys in [("index", selected), ("quick", selected & QUICK)]:
            page = (root / (name + ".html")).read_text()
            blocks = page.split('<script id="trace-')[1:]
            self.assertEqual(len(blocks), len(keys))
            for block in blocks:
                case, data = block.split('" type="application/json">', 1)
                self.assertIn(case, keys)
                self.assertEqual(
                    json.loads(data.split("</script>", 1)[0]),
                    json.loads((root / "waves" / (case + ".json")).read_text()),
                )
            self.assertNotIn("WAVEFORMS", page)
        self.assertNotIn("late_1159", (root / "quick.html").read_text())
        self.assertIn("nominal", (root / "quick.html").read_text())
        if browser := os.getenv("TOKOGUMA_CHROMIUM"):
            # Empty fault fields become JSON null. Rendering a healthy case
            # must still reach the draw step in the offline viewer.
            page = subprocess.run(
                [
                    browser,
                    "--headless",
                    "--disable-background-networking",
                    "--disable-extensions",
                    "--no-first-run",
                    f"--user-data-dir={root.parent / 'profile'}",
                    "--dump-dom",
                    (root / "quick.html").as_uri() + "#nominal",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            )
            # Omit the embedded raw waveforms from assertion failures.
            self.assertRegex(
                page.stdout.split('<script id="payload"', 1)[0],
                r'<div id="cursor"[^>]*>表示範囲[^<]*2200 ms',
            )
        self.assertIn("loss_10_3,min_pack_V", (root / "steps.csv").read_text())
        self.assertIsNone(info["tlv1805_sha256"])
        self.assertEqual(info["hardware"], "UNTESTED")
        wave = json.loads((root / "waves/xt5.json").read_text())
        self.assertAlmostEqual(wave["ms"][0], -0.1)
        self.assertAlmostEqual(wave["ms"][-1], 0.767, delta=0.005)
        self.assertAlmostEqual(wave["v(kfe)"][-1], 60)
        self.assertTrue((root / "adc/k2_32_32.csv").is_file())
        feedback = json.loads((root / "waves/k2_32_32.json").read_text())
        self.assertTrue(
            {"i(vs2)", "i(vtest)", "v(mosi)", "v(pole_a)", "v(pole_b)"}.issubset(
                feedback
            )
        )
        self.assertFalse(any(feedback["logic"]["probe"]))
        self.assertIn("v(k2_p)", feedback)
        self.assertIn("v(k2_n)", feedback)
        self.assertIn("v(link2b)", feedback)
        self.assertLess(min(feedback["v(clr)"]), 1)
        self.assertEqual(len(feedback["logic"]["current"]), 550)
        for key in ("k2_current", "k2_final", "recheck"):
            self.assertEqual(len(feedback["logic"][key]), 550)
        self.assertIn("試験末尾", (root / "index.html").read_text())
        self.assertFalse(any(feedback["logic"]["bus_ready"]))
        with ZipFile(root.parent / "trial.1.zip") as archive:
            self.assertIsNone(archive.testzip())
            self.assertFalse(
                any(path.endswith((".lib", ".raw")) for path in archive.namelist())
            )
            self.assertNotIn(b"PAYLOAD", archive.read("trial.1/index.html"))
            for line in archive.read("trial.1/SHA256SUMS").decode().splitlines():
                digest, path = line.split("  ", 1)
                self.assertEqual(
                    digest, sha256(archive.read("trial.1/" + path)).hexdigest()
                )

        traces = replay_all.traces(root)
        self.assertEqual(len(traces), 3)
        self.assertIn((root / "adc/nominal.csv", 29, 0), traces)
        (root / "adc/nominal.csv").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "stale trace"):
            replay_all.traces(root)

    def test_comparator_and_overvoltage(self):
        values = regen.ramp_metrics(self.engine.run(regen.ramp()))
        on, off = shunt.thresholds()
        self.assertAlmostEqual(values["on_v"], on, delta=0.06)
        self.assertAlmostEqual(values["off_v"], off, delta=0.06)
        for p, expected in [
            (regen.Regen("single"), "MODEL_ONLY"),
            (regen.Regen("pulse", ms=5), "STOP_60V"),
            (regen.Regen("open", fault="rd_open"), "STOP_60V"),
            (regen.Regen("lead", edge_us=1, loop_uh_m=2, motor_uf=4.7), "OVER_55V"),
        ]:
            result, w = regen.analyze(p, self.engine.run(regen.deck(p)))
            self.assertEqual(result["status"], expected)
            if expected == "STOP_60V":
                self.assertAlmostEqual(max(w["v(kfe)"]), 60, places=5)
                self.assertLess(result["input_J"], p.joules)
            else:
                self.assertAlmostEqual(result["input_J"], p.joules, delta=0.001)
                self.assertLess(result["bus_V"], 55)

    def test_w3_open_can_reach_the_voltage_limit_before_the_board_detects_it(self):
        models = {p.name: p for p in cases.regen_cases()}
        for watts, limit_us in [(250, 17.7), (400, 11.24), (700, 6.61)]:
            with self.subTest(watts=watts):
                cut = models[f"work_cut_{watts}"]
                intact = models[f"work_kfe_{watts}"]
                r, _ = regen.analyze(cut, self.engine.run(regen.deck(cut)))
                baseline, _ = regen.analyze(intact, self.engine.run(regen.deck(intact)))
                self.assertEqual(r["status"], "STOP_60V")
                self.assertAlmostEqual(r["limit_ms"] * 1e3, limit_us, delta=0.1)
                self.assertEqual(r["peak_node"], "v(kfe)")
                self.assertLess(r["bus_V"], 45)
                self.assertEqual(baseline["status"], "MODEL_ONLY")
                self.assertLess(baseline["kfe_V"], 55)

    def test_release_dip_and_one_way_supply(self):
        for p in cases.regen_cases():
            if p.name not in ("tail_0_2200", "tail_1_2200", "tail_4_2200"):
                continue
            r, w = regen.analyze(p, self.engine.run(regen.deck(p)))
            self.assertLess(r["tail_A"], 0.001)
            self.assertGreater(r["min_store_V"], 43)
            if p.branches:
                self.assertLess(r["supply_peak_A"], 0.001)
                self.assertGreaterEqual(w["i(vpack)"].min(), -1e-6)
            else:
                self.assertLess(r["min_after_V"], 42)
                self.assertIsNone(r["supply_peak_A"])

    def test_controller_distinguishes_heat_current_and_pi_voltage(self):
        points = {p.name: p for p in controller.cases()}
        results = {}
        for name, status in {
            "pd_normal": "MODEL_ONLY", "pd_bridge": "PI_DROP",
            "pd_normal_2200_fast": "MODEL_ONLY", "pd_previous": "TIMER_DEMAND",
            "pd_heat_15": "HEAT_REVIEW", "pd_heat_33": "MODEL_ONLY",
            "pd_boot_3_2200_fast_high": "HEAT_REVIEW",
            "pd_boot_1_470_fast_low": "MODEL_ONLY",
            "pd_early_470_slow": "TIMER_DEMAND", "pd_step_470": "SUPPLY_DEMAND",
            "pd_overload": "TIMER_DEMAND", "pd_short": "FAST_DEMAND",
            "pd_hotplug": "FAST_DEMAND",
        }.items():
            with self.subTest(case=name):
                p = points[name]
                m = controller.metrics(p, self.engine.run(controller.deck(p)))
                results[name] = m
                self.assertEqual(m["status"], status)
        self.assertAlmostEqual(results["pd_normal"]["pi_V"], 4.95, places=3)
        self.assertAlmostEqual(results["pd_bridge"]["pi_V"], 4.70, places=3)
        self.assertGreater(results["pd_heat_15"]["U2_mean_W"], 12)
        self.assertLess(results["pd_heat_33"]["U2_mean_W"], 6.1)
        self.assertGreater(results["pd_heat_33"]["ramp_ms"], 28)
        self.assertGreater(results["pd_early_470_slow"]["over_ms"], 11)
        self.assertIsNone(results["pd_step_470"]["timer_ms"])
        self.assertIsNone(results["pd_hotplug"]["U2_ramp_mJ"])
        self.assertLess(results["pd_short"]["fast_ms"], results["pd_short"]["timer_ms"])
        self.assertIsNone(results["pd_short"]["pi_V"])

    def test_f5_pulse_is_screened_below_the_nominal_melting_integral(self):
        for rise, review, integral in ((1, True, 2.790), (100, False, 1.884), (1000, False, 0.358)):
            with self.subTest(rise_us=rise):
                p = next(p for p in cases.pack_cases() if p.name == f"f5_470_{rise}")
                d = pack.enable_metrics(p, self.engine.run(pack.enable(p)))
                self.assertEqual(d["status"], "F5_PULSE" if review else "MODEL_ONLY")
                self.assertEqual(d["f5_review"], review)
                self.assertAlmostEqual(d["f5_A2s"], integral, delta=0.005)
                self.assertLess(d["f5_pulse_fraction"], 1)

    def test_rc_discharge_and_inrush(self):
        for current in (0, 3):
            p = pack.Loss("loss", total_uf=10, leak_ma=current, open_ms=100)
            d = pack.loss_metrics(p, self.engine.run(pack.loss(p)))
            self.assertAlmostEqual(d["uv_V"], battery.trip_v("UV", 0.3945, 0.6))
            if not current:
                self.assertAlmostEqual(d["uv_ms"], d["ideal_ms"], delta=0.01)
                self.assertAlmostEqual(d["clear_ms"], 34.27, delta=0.05)
            else:
                self.assertEqual(d["status"], "MISSED")
                self.assertGreater(d["ideal_ms"], p.open_ms)
        for rise in (1, 1000):
            p = pack.Enable("inrush", rise, 0.05, 2, 47, 10)
            d = pack.enable_metrics(p, self.engine.run(pack.enable(p)))
            if rise == 1:
                self.assertEqual(d["status"], "D1_RANGE")
                self.assertGreater(d["peak_A"], 100)
            else:
                self.assertLess(d["peak_A"], 4)
                self.assertLess(d["open_peak_V"], 45)

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_k2_inrush_can_fall_between_adc_samples(self):
        """A missing step in RS1 current need not mean an open contact."""
        exe = charge.compile_replay(self.engine.folder)
        for pickup in (20, 23, 27, 30):
            p = charge.Charge(
                f"pickup_{pickup}", volts=36, mf=8.64, assist_ohm=0.11, pickup=pickup
            )
            row, w, samples = charge.solve(self.engine, exe, p)
            self.assertEqual(row["status"], "MODEL_ONLY")
            self.assertGreater(row["k2_peak_A"], 0.1)
            self.assertTrue((w["v(c2)"] > 2.5).any())
            during = (samples["ms"] >= row["k2_ms"]) & (
                samples["ms"] <= row["release_ms"]
            )
            rise = np.diff(samples["current"][during]).max()
            if pickup in (23, 27):
                self.assertEqual(rise, 0)
                self.assertEqual(len(set(samples["current"][during])), 1)
            else:
                self.assertGreaterEqual(rise, 1)

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_k2_external_source_can_veto_a_closed_relay(self):
        exe = charge.compile_replay(self.engine.folder)
        # A source at BUS supplies part of the load without crossing RS2.
        # Do not weaken the feedback requirement to pass this case.
        limit = contact.window()["rise_max_A"]
        ps = {p.name: p for p in cases.matrix() if isinstance(p, charge.Charge)}
        for corner, ma, fault in ((-1, 65, 0), (-1, 75, 16), (0, 75, 0)):
            for step in (100, 50):
                p = ps[f"feed_{corner}_{ma}" + ("_fine" if step == 50 else "")]
                self.assertEqual(p.step_us, step)
                with self.subTest(case=p.name):
                    r, _, logic = charge.solve(self.engine, exe, p)
                    self.assertEqual(r["fault_code"], fault)
                    self.assertEqual(logic["bus_ready"].any(), not fault)
                    self.assertEqual(r["trip_ms"], 576 if fault else None)
                    self.assertEqual(r["probes"], 1 if fault else 3)
                    if corner == -1:
                        self.assertEqual(r["proof_A"] < limit, bool(fault))

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_k2_proof_requires_both_poles_and_an_actual_burden(self):
        exe = charge.compile_replay(self.engine.folder)
        ps = {p.name: p for p in cases.charge_cases()}
        for name, code in [
            ("proof_k2_left_1", 16),
            ("proof_k2_right_1", 16),
            ("proof_rs2_open_0", 16),
            ("proof_rs2_short_0", 16),
            ("proof_fb_high_0", 16),
            ("proof_fb_open_0", 16),
            ("test_load_open_4", 17),
            ("test_load_short_4", 17),
            ("test_leg_open_4", 17),
            ("probe_adc_32_-2", 17),
        ]:
            with self.subTest(name=name):
                r, _, logic = charge.solve(self.engine, exe, ps[name])
                self.assertEqual(r["fault_code"], code)
                self.assertEqual(r["status"], "TRIP")
                self.assertFalse(logic["bus_ready"].any())
                if name == "proof_fb_high_0":
                    self.assertIsNone(r["k2_ms"])
                if name == "test_load_open_4":
                    self.assertGreater(r["proof_V"], 3)
                    self.assertEqual(r["load_min_counts"], 0)
        for name in (
            "proof_-1_32_0",
            "return_55_healthy",
            "test_leg_short_4",
            "standby_32_20_0",
        ):
            r, _, logic = charge.solve(self.engine, exe, ps[name])
            self.assertEqual(r["status"], "MODEL_ONLY", name)
            self.assertEqual(r["probes"], 3)
            self.assertGreater(r["proof_A"], 0.1)
            self.assertGreaterEqual(r["load_min_counts"], 2)
            self.assertLess(r["r99_W"], 1.3)
            self.assertEqual(np.sum(logic["probe"]), 50)
            self.assertEqual(np.sum(logic["recheck"]), 29)
            self.assertEqual(np.sum(logic["probe"] & logic["rdy"]), 10)
            self.assertFalse((logic["probe"] & logic["bus_ready"]).any())
            self.assertEqual(r["pi_ms"] - r["probe_end_ms"], 24)

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_open_during_ready_pulses_and_sampling_limit(self):
        exe = charge.compile_replay(self.engine.folder)
        ps = {p.name: p for p in cases.charge_cases()}
        for name, status in [
            ("late_1119", "TRIP"),
            ("late_1121", "TRIP"),
            ("late_1159", "TRIP"),
            ("late_1161", "TRIP"),
            ("late_1321", "TRIP"),
            ("mid_left_1161", "TRIP"),
            ("mid_left_1321", "TRIP"),
            ("mid_right_1321", "TRIP"),
            ("mid_left_1335", "TRIP"),
            ("mid_right_1335", "TRIP"),
            ("mid_left_1337", "FALSE_READY"),
            ("mid_right_1337", "FALSE_READY"),
            ("mid_left_edge_5", "TRIP"),
            ("mid_right_edge_5", "TRIP"),
            ("mid_left_edge_2", "FALSE_READY"),
            ("mid_right_edge_2", "FALSE_READY"),
            ("late_1337", "TRIP"),
            ("mid_leak_39_300", "TRIP"),
            ("mid_leak_39_330", "FALSE_READY"),
            ("mid_leak_100_150", "FALSE_READY"),
            ("mid_after_1373", "LOST_AFTER_READY"),
            ("late_1329", "TRIP"),
            ("edge_100_80", "TRIP"),
            ("edge_10_80", "TRIP"),
            ("edge_2.2_300", "TRIP"),
            ("edge_2.2_2", "TRIP"),
            ("edge_2.2_5", "TRIP"),
            ("load_edge_670_2.31_10", "TRIP"),
            ("load_edge_670_2.31_5", "TRIP"),
            ("load_edge_216_10_20", "TRIP"),
            ("edge_10_5", "TRIP"),
            ("edge_10_10", "TRIP"),
            ("short_edge_2", "TRIP"),
            ("end_edge_2", "TRIP"),
            ("bypass_end_edge_2", "FALSE_READY"),
            ("end_edge_5", "TRIP"),
            ("end_load_216_5", "TRIP"),
            ("end_load_670_5", "TRIP"),
            ("wait_load_670_5", "TRIP"),
            ("pi_load_670_5", "FALSE_READY"),
        ]:
            r, _, logic = charge.solve(self.engine, exe, ps[name])
            self.assertEqual(r["status"], status, name)
            self.assertTrue(logic["rdy"].any())
            self.assertEqual(logic["bus_ready"].any(), status != "TRIP")
            if r["fault_code"] == 6:
                self.assertIsNotNone(r["u17_ms"])
                self.assertLess(r["u17_ms"], r["trip_ms"])
                self.assertLess(
                    r["u17_delay_us"], 75 if name == "mid_leak_39_300" else 13
                )
            elif status == "TRIP":
                self.assertEqual(r["fault_code"], 16)
                self.assertLessEqual(r["trip_ms"] - r["release_ms"], charge.END_MS)
            if name in ("end_edge_2", "end_load_216_5", "end_load_670_5", "late_1337"):
                self.assertEqual(r["fault_code"], 6)
                self.assertGreater(r["trip_ms"], r["probe_end_ms"])
            if name == "pi_load_670_5":
                self.assertEqual(r["pi_drop_ms"], r["trip_ms"])
            if name == "mid_after_1373":
                self.assertEqual(r["pi_drop_ms"] - r["release_ms"], 1376)
            if name in ("end_edge_5", "mid_left_edge_5", "mid_right_edge_5"):
                self.assertEqual((r["rechecks"], r["vetoes"]), (29, 1))
            if name in (
                "mid_left_1321",
                "mid_right_1321",
                "mid_left_1335",
                "mid_right_1335",
            ):
                self.assertIsNone(r["u17_ms"])
                self.assertEqual(r["fault_code"], 16)
                self.assertEqual(r["trip_ms"], 1836 if name.endswith("1321") else 1848)
            if name in {
                "mid_left_1321",
                "mid_right_1321",
                "mid_left_1337",
                "mid_right_1337",
                "edge_2.2_2",
                "short_edge_2",
                "end_load_216_5",
                "end_edge_2",
                "bypass_end_edge_2",
                "mid_after_1373",
                "pi_load_670_5",
            }:
                polls = list(charge.polling(ps[name], r, logic["ms"], logic["rdy"]))
                self.assertEqual(len(polls), 36)
                self.assertEqual(
                    sum(x["false_ready"] for x in polls),
                    36
                    if name.endswith("_1337") or name == "bypass_end_edge_2"
                    else 4
                    if name == "pi_load_670_5"
                    else 0,
                )
                self.assertEqual(
                    sum(x["censored"] for x in polls),
                    36 if name.endswith("_1337") or name == "bypass_end_edge_2" else 0,
                )
                if name == "mid_after_1373":
                    self.assertEqual(max(x["exposed_ms"] for x in polls), 42)
            if name in ("edge_2.2_300", "edge_2.2_5", "load_edge_670_2.31_10"):
                self.assertEqual(r["vetoes"], 1)
                self.assertEqual(r["rechecks"], 15)
                i = r["trip_ms"] // charge.TICK - 1
                self.assertEqual(logic["k2_current"][i], 1)
                self.assertEqual(logic["recheck"][i], 1)
                self.assertEqual(logic["k2_final"][i], 0)

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_u17_masks_overlap_and_retains_brief_fault(self):
        exe = charge.compile_replay(self.engine.folder)
        ps = {p.name: p for p in cases.charge_cases()}
        for name, trip in (
            ("mid_ok_32_1", False),
            ("mid_open_32_-1", True),
            ("mid_bounce_2.2_5", False),
            ("mid_bounce_2.2_10", True),
        ):
            row, w, logic = charge.solve(self.engine, exe, ps[name])
            self.assertGreater(row["mask_margin_V"], 0.1)
            self.assertEqual(row["u17_ms"] is not None, trip, name)
            self.assertEqual(row["fault_code"], 6 if trip else 0)
            self.assertEqual(logic["bus_ready"].any(), not trip)
            if trip:
                self.assertLess(row["u17_ms"], row["trip_ms"])
                self.assertLess(w["v(clr)"].min(), 1)
                self.assertGreater(w["v(clr)"][-1], 4)
                self.assertFalse(logic["relays"][-1])
                self.assertFalse(logic["clear"][-1])

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_current_sense_noise_can_veto_a_conducting_contact(self):
        exe = charge.compile_replay(self.engine.folder)
        ps = {p.name: p for p in cases.charge_cases()}
        for name, stop in (
            ("notch_1_1", True),
            ("notch_2.09_1", False),
            ("notch_2.09_2", True),
            ("notch_4.7_2", False),
        ):
            p = ps[name]
            row, w, logic = charge.solve(self.engine, exe, p)
            self.assertEqual(row["fault_code"], 16 if stop else 0, name)
            self.assertEqual(row["vetoes"], int(stop), name)
            self.assertGreater(row["proof_A"], 0.14)
            self.assertEqual(logic["bus_ready"].any(), not stop)
            trace = run.traces(p, w, logic)
            self.assertEqual(max(trace["v(notch)"]), 0.001)
            self.assertEqual(len(trace["ms"]), len(trace["v(notch)"]))

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_standby_capacitance_and_contact_gap(self):
        exe = charge.compile_replay(self.engine.folder)
        ps = {p.name: p for p in cases.charge_cases()}
        # Pickup voltage with the existing PWR1/PDB1 capacitance and motor loads.
        for name, expected_gap in (
            ("standby_32_32_0", 0.2064),
            ("standby_w_32_0", 0.2423),
        ):
            p = ps[name]
            row, w, logic = charge.solve(self.engine, exe, p)
            self.assertEqual(row["fault_code"], 0)
            self.assertEqual(row["total_mf"], p.mf)
            self.assertTrue(logic["bus_ready"].any())
            t = (row["k2_ms"] + p.pickup) * 1e-3
            gap = np.interp(t, w["time"], w["v(mid)"] - w["v(bus)"])
            self.assertAlmostEqual(row["k2_gap_V"], abs(gap), delta=1e-5)
            self.assertAlmostEqual(row["k2_gap_V"], expected_gap, delta=0.01, msg=name)

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_precharge_with_production_logic(self):
        exe = charge.compile_replay(self.engine.folder)
        for p, expected in [
            (charge.Charge("charged"), "MODEL_ONLY"),
            (charge.Charge("k2", volts=32, mf=32, fault="k2_open"), "TRIP"),
            (
                charge.Charge(
                    "balanced", volts=32, mf=32, fault="k2_open", backfeed_ma=55
                ),
                "TRIP",
            ),
            (
                charge.Charge(
                    "rising", volts=32, mf=32, fault="k2_open", backfeed_ma=70
                ),
                "TRIP",
            ),
            (
                charge.Charge("double", volts=32, mf=32, fault="k2_open_k3_stuck"),
                "TRIP",
            ),
            (
                charge.Charge(
                    "blind", volts=32, mf=7.2, connected=0, fault="k2_open_k3_stuck"
                ),
                "TRIP",
            ),
        ]:
            d, _, logic = charge.solve(self.engine, exe, p)
            self.assertEqual(d["status"], expected)
            self.assertEqual(logic["bus_ready"].any(), expected != "TRIP")
            if expected == "TRIP":
                self.assertIsNone(d["rdy_ms"])
                self.assertIsNone(d["pi_ms"])
            else:
                self.assertEqual(d["rdy_ms"] - d["release_ms"], 800)
                self.assertEqual(d["pi_ms"] - d["rdy_ms"], 560)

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
    engine,
    midpoint,
    pack,
    regen,
    run,
    timing,
)
from tools.spice.__main__ import QUICK, report


class Contracts(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is optional")
    def test_inline_scripts_parse_before_running_transients(self):
        for name in ("tools/spice/report.html", "tools/review_power.html"):
            page = (engine.ROOT / name).read_text()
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

    def test_contact_test_load_and_split_wiring_follow_the_board(self):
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
            {"local_mf": 0.4},
            {"extra_feed": 0},
            {"extra_feed": 2600},
            {"local": 2},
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
        split = next(t for t in cases.regen_cases() if t.name == "split_all_W2_42")
        text = regen.deck(split).text()
        self.assertIn("Rstub kfe stub_extra", text)
        self.assertIn("Rstub2 hfe stub_spare", text)
        self.assertEqual(text.count("Bcurrent"), 3)
        pair = next(t for t in cases.regen_cases() if t.name == "split_pair_470")
        two = regen.deck(pair).text()
        self.assertIn("Lcap el store 6n", two)
        self.assertIn("Lcap el store 12n", two)
        self.assertIn("C106 store 0 0.564m", two)
        for changes in (
            {"injection": "lumped"},
            {"cut": "W4"},
            {"stub_mm": 0},
            {"extra_esr": -0.001},
            {"extra_parallel": 6},
            {"parallel_rd": 0, "rd_count": 4},
            {"parallel_rd": 10},
            {"rd_count": 2},
            {"fault": "leg_open"},
            {"fault": "hfe_open"},
            {"haa_nh": 0},
            {"haa_esr": 0},
            {"haa_uf": -1},
            {"extra_feed": -1},
            {"bias_uf": 0},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                regen.deck(replace(split, **changes))

    def test_parallel_elements_and_open_resistor_are_local(self):
        ps = {x.name: x for x in cases.regen_cases()}
        p = ps["split_220_fault_700"]
        text = regen.deck(p).text()
        self.assertIn("Lrd bus lead 0.18u", text)
        self.assertIn("Rdump lug sw 4.935", text)
        self.assertIn("Rdump lug sw 2.4675", text)
        self.assertIn("Lcap el store 3n", text)
        self.assertEqual(p.parallel_count("extra"), 1)
        self.assertEqual(p.parallel_count("spare"), 2)
        self.assertEqual(p.dump_ohm("4"), 2.2)
        self.assertEqual(
            regen.deck(ps["split_quad_standard_feed"]).body.count(
                "R101 bus b_mid 1500"
            ),
            3,
        )
        fast = regen.deck(ps["split_quad_all_W1_0"]).body
        self.assertEqual(fast.count("R101 bus b_mid 1313"), 2)
        self.assertEqual(fast.count("R101 bus b_mid 1500"), 1)
        for label, counts in (("hfe", (4, 3)), ("kfe", (3, 4))):
            p = ps[f"split_mpt_lost_{label}_all_W1_42"]
            text = regen.deck(p).text()
            self.assertEqual(text.count("Lcap el store 2.4n"), 2)
            self.assertEqual(text.count("Lcap el store 12n"), 1)
            self.assertIn("Rdump lug sw 2.2", text)
            for node, n in zip(("extra", "spare"), counts, strict=True):
                section = text.split(f".subckt added_{node} ")[1].split(".ends")[0]
                self.assertIn(f"Rdump lug sw {8.5 / n}", section)
                self.assertAlmostEqual(p.dump_ohm(node), 8.5 / n)
                self.assertIn("C106 store 0 0.66m", section)
        pad = regen.deck(ps["split_pad_hfe_0_10"])
        self.assertIn("Rpad haa pad 0.02", pad.body)
        self.assertIn("Lpad pad endpad 10n", pad.body)
        self.assertIn("Cpad endpad 0 1.98u", pad.body)
        self.assertIn("i(lpad)", pad.probes.split())
        self.assertNotIn(
            "i(lpad)", regen.deck(ps["split_mpt_esr_hfe_0"]).probes.split()
        )
        with self.assertRaises(ValueError):
            regen.deck(regen.Regen("lumped", haa_uf=2.2))
        charges = {p.name: p for p in cases.charge_cases()}
        fast = charges["cap_quad_42_25"]
        self.assertIn(
            f"Bbias bus 0 i={4 / 3000 + 8 / 2574}*",
            charge.deck(fast, charge.Schedule()).body,
        )
        self.assertAlmostEqual(charges["cap_pad_42_23"].mf, 23 + 4 * 2.42e-3)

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
                sum(isinstance(p, regen.Regen) and p.vendor for p in ps), 6 if ti else 0
            )
            for p in ps:
                if isinstance(p, regen.Regen):
                    d = regen.deck(p)
                elif isinstance(p, charge.Charge):
                    d = charge.deck(p, charge.Schedule())
                elif isinstance(p, pack.Loss):
                    d = pack.loss(p)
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
                dict(a, pad_over_mks2_slope=True),
            ):
                with self.assertRaises(ValueError):
                    run.compare({"demo": a, "demo_fine": b})

    def test_two_routes_refine_together_without_changing_decisions(self):
        after = "split_route_hfe_1_6.5_hfe_W2_0"
        before = cases.ROUTES[after]
        pair = {p.name: p for p in cases.regen_cases() if p.name in {after, before}}
        self.assertTrue(set(pair) <= cases.CHECKS)
        calls = []

        def result(p):
            return {
                "case": p.name,
                "status": "MODEL_ONLY",
                "step_us": p.step_us,
                "max_V": 47.2 if p.name == before and p.step_us == 0.4 else 47,
            }

        def start():
            return {
                q.name: result(q) for p in pair.values() for q in (p, cases.finer(p))
            }

        def solve(records):
            calls.extend(records)
            return map(result, records)

        rows = start()
        retries = run.refine_routes(rows, pair, solve)
        self.assertEqual(len(retries), 1)
        self.assertIn("max_V", retries[0]["reason"])
        self.assertEqual(len(calls), 4)
        self.assertEqual(set(rows), {p.name for p in calls})
        self.assertEqual(rows[after]["step_us"], 0.2)
        self.assertEqual(rows[before + "_fine"]["step_us"], 0.1)
        self.assertFalse(run.refine_routes(rows, pair, solve))
        self.assertEqual(len(calls), 4)

        for invalid in (
            {"max_V": np.nan},
            {"status": "STOP_60V"},
            {"pad_over_b32522_k0": True},
            {"step_us": 0.1},
        ):
            rows = start()
            rows[after + "_fine"].update(invalid)
            with self.assertRaises(ValueError):
                run.refine_routes(rows, pair, self.fail)
        with self.assertRaisesRegex(ValueError, "inconsistent retry"):
            run.refine_routes(
                start(),
                pair,
                lambda records: [dict(result(x), status="STOP_60V") for x in records],
            )
        with self.assertRaises(run.NotConverged):
            run.refine_routes(
                start(),
                pair,
                lambda records: [
                    dict(result(x), max_V=47 if x.name.endswith("_fine") else 48)
                    for x in records
                ],
            )

    def test_pad_slope_and_pulse_integral_have_independent_limits(self):
        # A 2 A rectangular current in 2 uF changes the voltage by
        # 1 V/us. Integrate in seconds on an irregular time grid.
        t = np.array([0, 0.25, 2, 3]) * 1e-6
        metrics = regen.pad_metrics(t, np.full_like(t, -2), 2)
        self.assertAlmostEqual(metrics["pad_k0_V2_us"], 6)
        self.assertAlmostEqual(metrics["pad_V_us"], 1)
        self.assertEqual(metrics["pad_over_mks2_slope"], False)
        for amps, mks, tdk, pulse in (
            (20, False, False, False),
            (24, True, False, False),
            (90, True, False, True),
            (101, True, True, True),
        ):
            r = regen.pad_metrics(t, np.full_like(t, amps), 2)
            self.assertEqual(r["pad_over_mks2_slope"], mks)
            self.assertEqual(r["pad_over_b32522_slope"], tdk)
            self.assertEqual(r["pad_over_b32522_k0"], pulse)
        self.assertTrue(all(x is None for x in regen.pad_metrics(t, None, 0).values()))
        for current, uf in ((None, 2), (t, 0), (t[:-1], 2), (t * np.nan, 2)):
            with self.assertRaises(ValueError):
                regen.pad_metrics(t, current, uf)

    def test_padded_wiring_and_fast_edges(self):
        rows = list(cases.regen_cases())
        routes = [
            p
            for p in rows
            if p.extra == "split"
            and p.edge_us == 1
            and p.haa_uf == 1.98
            and p.haa_nh == 10
            and p.haa_esr == 0.02
        ]
        self.assertEqual(len(routes), 192)
        for p in routes:
            self.assertAlmostEqual(p.joules / len(p.sources) * 1000 / p.ms, 700)
            self.assertEqual(p.branches, 0)
        self.assertEqual(
            len(
                {
                    (p.injection, p.cut, p.initial, p.fault, p.motor_uf, p.extra_esr)
                    for p in routes
                }
            ),
            192,
        )
        edges = [p for p in rows if p.name.startswith("split_edge_")]
        self.assertEqual(len(edges), 21)
        for p in edges:
            self.assertIn(p.name, cases.CHECKS)
            self.assertLessEqual(p.step_us, p.edge_us)
            self.assertEqual((p.fault, p.injection, p.cut), ("hfe_open", "all", "W1"))

    def test_each_twin_has_a_separate_controller_capacitor_and_stub(self):
        ps = {x.name: x for x in cases.regen_cases()}
        routes = [
            x
            for x in ps.values()
            if x.name.startswith(("twin_ok_", "twin_hfe_", "twin_kfe_"))
        ]
        self.assertEqual(len(routes), 192)
        for x in routes:
            self.assertIn(x.name, cases.CHECKS)
            self.assertAlmostEqual(x.joules * 1000 / x.ms / len(x.sources), 700)
            self.assertEqual(len(x.stubs), 3 if x.fault else 4)
        p = ps["twin_ok_1_32.5_kfe_W3_42"]
        d = regen.deck(p)
        for node, tap, suffix in zip(
            p.stubs, ("kfe", "hfe", "kfe", "hfe"), ("", "2", "3", "4"), strict=True
        ):
            self.assertIn(f"Rstub{suffix} {tap} stub_{node} ", d.body)
            self.assertIn(f"X{node} {node} high added_{node}", d.body)
            self.assertIn(f"i(lstub{suffix})", d.probes)
            self.assertIn(f"i(l.x{node}.lrd)", d.probes)
        self.assertEqual(d.body.count("C106 store 0 0.396m"), 4)
        self.assertEqual(d.body.count("Rdump lug sw 3.5"), 4)
        self.assertEqual(d.body.count("Lcap el store 4n"), 4)
        cut = regen.deck(replace(p, fault="kfe_lost"))
        self.assertNotIn("stub3", cut.text())
        self.assertNotIn("Xkfe2", cut.body)
        self.assertIn("i(lstub4)", cut.probes)
        self.assertIn("Xhfe2", cut.body)
        for changes in (
            {"fault": "stub_open"},
            {"extra": "split", "fault": "hfe_lost"},
            {"extra": "split", "secondary_low": True},
            {"secondary_low": True, "corner": "low"},
            {"parallel_rd": None, "rd_count": 0},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                regen.deck(replace(p, **changes))

    def test_twin_retry_must_preserve_fault_decisions(self):
        p = next(p for p in cases.regen_cases() if p.name == "twin_ok_1_32.5_kfe_W3_42")

        def result(q):
            return {
                "case": q.name,
                "status": "MODEL_ONLY",
                "step_us": q.step_us,
                "kfe2_J": 6.1 if q.step_us == p.step_us else 6.0,
            }

        def inputs():
            return {q.name: result(q) for q in (p, cases.finer(p))}

        a = inputs()
        with patch("builtins.print"):
            log = run.refine(
                a, {p.name: p}, lambda records: map(result, records), [(p.name,)]
            )
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]["case"], p.name)
        self.assertIn("kfe2_J", log[0]["reason"])
        self.assertEqual(a[p.name + "_fine"]["step_us"], p.step_us / 4)
        a = inputs()
        a[p.name]["status"] = "OVER_55V"
        with self.assertRaisesRegex(ValueError, "changes status"):
            run.refine(a, {p.name: p}, self.fail, [(p.name,)])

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
        self.assertAlmostEqual(burst.spectrum(np.full(64, 3.0), 0.1, 820)["equiv_A"], 0)
        with self.assertRaises(ValueError):
            burst.spectrum([1, np.nan], 1, 1200)

    def test_ripple_with_linear_segments_and_irregular_sampling(self):
        t = np.array([0, 0.0001, 0.0004, 0.0005, 0.001])
        current = np.array([0, 0.2, 0.8, 1.0, 0])
        ans = burst.ripple(t, current, 470)
        self.assertAlmostEqual(ans["mean_A"], 0.5)
        self.assertAlmostEqual(ans["rms_A"], np.sqrt(1 / 3))
        self.assertAlmostEqual(ans["rms_A"], ans["fft_A"], places=6)
        self.assertGreaterEqual(ans["lower_step_A"], ans["equiv_A"])
        self.assertEqual(ans["rated_A"], 2.82)
        with self.assertRaises(ValueError):
            burst.ripple(t[::-1], current, 470)

    def test_independent_parallel_elements_and_cut(self):
        trials = {t.circuit.name: t for t in burst.comparisons()}
        self.assertEqual(len(trials), len(list(burst.comparisons())))
        for four, five in [
            ("kfe_mpt_4_60", "kfe_mpt_5_60_2626"),
            ("kfe_mpt_4_60_3000", "kfe_mpt_5_60"),
        ]:
            a, b = trials[four], trials[five]
            self.assertEqual(replace(a.circuit, name=five), b.circuit)
            self.assertEqual(a.bank, b.bank[:-1])
            self.assertEqual(a.hz, b.hz)
        t = trials["two_60_skew"]
        self.assertEqual(t.others, ((0.376, 0.037),))
        d = burst.deck(t)
        self.assertAlmostEqual(d.stop, 0.6)
        self.assertIn("Rcap bus el 0.0185", d.body)
        self.assertIn("Rcapb bus elb 0.037", d.body)
        self.assertIn("i(l.x4.lcapb)", d.probes)
        self.assertEqual(d.body.count("Venable"), 1)
        local = burst.deck(trials["split_kfe_W3_42"])
        self.assertIn("Rstub kfe stub_extra", local.body)
        self.assertNotIn("Lmotor", local.body)
        self.assertIn("C106 store 0 0.492m", local.body)
        pair = trials["kfe_700_equal"]
        double = burst.deck(pair)
        self.assertIn("Rstub kfe stub_extra", double.body)
        self.assertNotIn("Lmotor", double.body)
        self.assertIn("C106 store 0 0.282m", double.body)
        self.assertIn("C106b storeb 0 0.282m", double.body)
        self.assertIn("i(l.x4.lcapb)", double.probes)
        self.assertEqual(double.body.count("12n"), local.body.count("12n") + 1)
        self.assertEqual(trials["kfe_60_skew_2"].hz, 2)
        selected = trials["kfe_twin_6r8_60_offset"]
        two = burst.deck(selected)
        self.assertEqual(two.body.count("Vregen "), 1)
        self.assertEqual(two.body.count("Bcurrent "), 1)
        self.assertEqual(two.body.count("Rdump lug sw 3.3"), 2)
        self.assertEqual(two.body.count("Lcap"), 6)
        self.assertIn("Rstub2 kfe stub_kfe2", two.body)
        self.assertIn("i(l.x5.lcapc)", two.probes)
        self.assertEqual((selected.circuit.corner, selected.second), ("low", "high"))
        self.assertEqual(trials["kfe_twin_6r8_700_offset"].second, "low")
        self.assertEqual(trials["kfe_twin_6r8_700_matched"].second, "high")
        for n in (4, 5):
            trial = trials[f"kfe_mpt_{n}_fault"]
            net = burst.deck(trial)
            self.assertEqual(net.probes.count("i(l.x4.lcap"), n)
            self.assertEqual(len(trial.bank), n)
            self.assertIn(f"Rdump lug sw {8.0 / 3}", net.body)
            self.assertEqual(net.body.count("Lcap"), n)
            for suffix in trial.suffixes:
                self.assertIn(f"i(l.x4.lcap{suffix})", net.probes.split())
                self.assertIn(f"v(x4.store{suffix})", net.probes.split())
            self.assertEqual(net.body.count("12n"), local.body.count("12n") + n - 1)
        for invalid in (
            replace(selected, second="bad"),
            replace(selected, circuit=replace(selected.circuit, fault="leg_open")),
            replace(pair, second="low"),
            replace(pair, others=()),
            replace(pair, others=(), uf=1200),
            replace(pair, circuit=replace(pair.circuit, extra_parallel=2)),
            replace(t, others=((-0.1, 0.01),)),
            replace(t, others=()),
            replace(t, hz=100),
            replace(t, circuit=replace(t.circuit, haa_uf=1)),
            replace(pair, circuit=replace(pair.circuit, fault="leg_open")),
            replace(pair, circuit=replace(pair.circuit, rd_count=4)),
            replace(pair, circuit=replace(pair.circuit, extra_feed=0)),
            replace(t, uf=1200),
            replace(t, circuit=replace(t.circuit, initial=0)),
        ):
            with self.assertRaises(ValueError):
                burst.deck(invalid)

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
        trial = next(
            t for t in burst.comparisons() if t.circuit.name == "kfe_mpt_5_fault"
        )
        five = {**w, "v(extra)": v}
        for x in trial.suffixes[1:]:
            five[f"v(x4.store{x})"] = v
            five[f"i(l.x4.lcap{x})"] = ts * 0
        selected, group, _ = burst.analyze(trial, five)
        self.assertEqual([c["side"] for c in group], list("abcde"))
        self.assertEqual(selected["active_rd_count"], 3)
        self.assertAlmostEqual(selected["each_parallel_W"], 8 * (curr[0] / 3) ** 2)
        self.assertAlmostEqual(selected["rd_W"], 3 * selected["each_parallel_W"])
        self.assertAlmostEqual(
            selected["each_parallel_peak_W"], selected["each_parallel_W"]
        )
        self.assertAlmostEqual(
            selected["each_parallel_max_J"], selected["max_rd_J"] / 3
        )
        self.assertIsNone(row["each_parallel_W"])
        self.assertIsNone(row["each_parallel_peak_W"])
        twin = next(
            t for t in burst.comparisons() if t.circuit.name == "kfe_twin_6r8_60_offset"
        )
        both = {**five, "v(kfe2)": v}
        both.update({k.replace("x4.", "x5."): x for k, x in five.items() if "x4." in k})
        both["i(l.x5.lrd)"] = curr * 2
        combined = burst.analyze(twin, both)
        total, six, pair_energy = combined
        self.assertEqual([x["side"] for x in six], ["a", "b", "c", "2a", "2b", "2c"])
        self.assertEqual(total["branch_count"], 2)
        self.assertEqual(total["active_rd_count"], 4)
        self.assertAlmostEqual(total["second_rd_W"], 4 * total["first_rd_W"])
        self.assertAlmostEqual(total["rd_W"], 5 * total["first_rd_W"])
        self.assertAlmostEqual(total["each_parallel_W"], total["second_rd_W"] / 2)
        self.assertAlmostEqual(
            total["each_parallel_max_J"], pair_energy[0]["second_rd_J"] / 2
        )
        self.assertAlmostEqual(pair_energy[0]["input_J"], twin.circuit.joules)
        self.assertAlmostEqual(pair_energy[0]["rd_J"], 5 * pair_energy[0]["first_rd_J"])
        coarse_pair = dict(
            total, case=total["case"] + "_coarse", step_us=total["step_us"] * 2
        )
        self.assertTrue(burst.compare((coarse_pair, six, pair_energy), combined))
        with self.assertRaisesRegex(ValueError, "second_rd_W"):
            burst.compare(
                ({**coarse_pair, "second_rd_W": 77}, six, pair_energy), combined
            )
        with self.assertRaisesRegex(ValueError, "60 V"):
            burst.analyze(twin, {**both, "v(kfe2)": np.where(ts > 0.2, 61, v)})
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
        self.assertEqual((info["cases"], info["half_step_repeats"]), (6, 2))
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
            if int(row["ms"]) > 1736:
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
        self.assertAlmostEqual(wave["ms"][-1], 0.774, delta=0.005)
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

    def test_extra_channel_and_open_resistor(self):
        by_name = {p.name: p for p in cases.regen_cases()}
        for name, status in [
            ("compare_bus_4.7", "STOP_60V"),
            ("compare_kfe_20", "MODEL_ONLY"),
            ("compare_kfe_425", "OVER_55V"),
            ("compare_rd_open", "STOP_60V"),
            ("compare_extra_open", "STOP_60V"),
        ]:
            p = by_name[name]
            r, w = regen.analyze(p, self.engine.run(regen.deck(p)))
            self.assertEqual(r["status"], status)
            self.assertEqual(r["all_rd_J"], r["rd_J"] + r["extra_J"])
            if p.fault:
                self.assertEqual(r["rd_J" if p.fault == "rd_open" else "extra_J"], 0)
                self.assertGreater(r["all_rd_J"], 1)
            if p.stub_mm:
                self.assertIn("i(lstub)", run.traces(p, w, None))
            if name == "compare_kfe_20":
                self.assertLess(r["line_A"], 30)
                self.assertGreater(r["all_rd_J"], 11)

    def test_lost_feed_and_location_of_dump_paths(self):
        ps = {p.name: p for p in cases.regen_cases()}
        rows = {}
        for name, status in [
            ("pair_fast", "MODEL_ONLY"),
            ("shared_fast", "MODEL_ONLY"),
            ("pair_w3_open_rd", "STOP_60V"),
            ("axis_upstream_cut", "STOP_60V"),
            ("spread_hfe_W2", "MODEL_ONLY"),
            ("spread_uf_2.2", "OVER_55V"),
            ("split_all_W1_0", "MODEL_ONLY"),
            ("split_stress", "STOP_60V"),
            ("split_bias_492_737", "MODEL_ONLY"),
            ("split_bias_408_737", "OVER_55V"),
            ("split_bias_492_1200", "STOP_60V"),
        ]:
            p = ps[name]
            raw = self.engine.run(regen.deck(p))
            r, w = regen.analyze(p, raw)
            rows[name] = r
            self.assertEqual(r["status"], status, name)
            if p.cut:
                self.assertLess(max(abs(w[p.cut_current])), 1e-6)
            if name == "split_all_W1_0":
                self.assertGreater(r["stub_A"], 40)
                self.assertAlmostEqual(r["tap_A"], r["stub_A"])
                self.assertIn("i(lstub2)", run.traces(p, w, None))
                self.assertLess(r["input_J"], p.joules)
                raw[p.cut_current] = raw[p.cut_current].copy()
                raw[p.cut_current][0] = 0.1
                with self.assertRaisesRegex(ValueError, "current across open"):
                    regen.analyze(p, raw)
        self.assertLess(
            rows["split_all_W1_0"]["max_V"], rows["split_bias_492_737"]["max_V"]
        )
        self.assertGreater(rows["split_bias_492_737"]["max_V"], 54.5)
        self.assertLess(rows["pair_fast"]["stub_A"], 30)
        self.assertGreater(rows["shared_fast"]["stub_A"], 50)
        self.assertGreater(rows["spread_hfe_W2"]["harness_A"], 70)
        self.assertEqual(rows["pair_w3_open_rd"]["extra_J"], 0)

    def test_haa_overshoot_and_local_resistor_power(self):
        ps = {p.name: p for p in cases.regen_cases()}
        results = {}
        for name, status in [
            ("split_220_fault_700", "OVER_55V"),
            ("split_quad_fault_kfe_W3_42", "MODEL_ONLY"),
            ("split_quad_fault_all_W1_0", "OVER_55V"),
            ("split_mpt_esr_hfe_0", "OVER_55V"),
            ("split_pad_hfe_0_10", "MODEL_ONLY"),
            ("split_edge_1.98_5_40_0", "MODEL_ONLY"),
            ("split_mpt_open", "STOP_60V"),
        ]:
            p = ps[name]
            r, w = regen.analyze(p, self.engine.run(regen.deck(p)))
            results[name] = r
            self.assertEqual(r["status"], status, name)
            if p.haa_uf:
                plots = run.traces(p, w, None)
                self.assertIn("i(lpad)", plots)
                for edge in (0, p.ms):
                    times = (w["time"] - regen.START) * 1000
                    inside = (times >= edge - 0.001) & (times <= edge + 0.004)
                    self.assertTrue(
                        set(np.round(times[inside], 9)).issubset(plots["ms"])
                    )
                self.assertAlmostEqual(r["pad_A"] / p.haa_uf, r["pad_V_us"])
                self.assertGreater(r["pad_A"], 14)
                if p.edge_us < 1:
                    self.assertGreater(r["pad_V_us"], 14)
                    self.assertTrue(r["pad_over_mks2_slope"])
                    self.assertGreater(r["pad_k0_V2_us"], 1000)
                else:
                    self.assertLess(r["pad_V_us"], 8)
                self.assertFalse(r["pad_over_b32522_slope"])
                self.assertFalse(r["pad_over_b32522_k0"])
                self.assertGreater(r["pad_A2s"], 0)
                self.assertEqual(r["peak_node"], "v(haa)")
            else:
                self.assertIsNone(r["pad_A"])
            for key in ("extra", "spare"):
                n = p.parallel_count(key)
                if n:
                    self.assertAlmostEqual(r[key + "_each_J"] * n, r[key + "_J"])
                    i = w[f"i(l.x{key}.lrd)"] / n
                    self.assertAlmostEqual(
                        r[key + "_each_peak_W"], max(i**2) * p.parallel_rd
                    )
                else:
                    self.assertIsNone(r[key + "_each_J"])
                    self.assertIsNone(r[key + "_each_peak_W"])
        self.assertGreater(results["split_220_fault_700"]["extra_each_J"], 12)
        self.assertLess(results["split_quad_fault_kfe_W3_42"]["extra_each_J"], 4.1)
        self.assertEqual(results["split_mpt_open"]["extra_J"], 0)

    def test_loss_of_a_whole_bank_and_biased_energy(self):
        ps = {p.name: p for p in cases.regen_cases()}

        def solve(key):
            p = ps[key]
            r, w = regen.analyze(p, self.engine.run(regen.deck(p)))
            return r, run.traces(p, w, None)

        skew, trace = solve("twin_skew_kfe_ok_42")
        self.assertEqual(skew["status"], "MODEL_ONLY")
        self.assertGreater(skew["kfe2_J"], 5 * skew["extra_J"])
        self.assertAlmostEqual(skew["kfe2_each_J"], skew["kfe2_J"] / 2)
        self.assertAlmostEqual(
            skew["all_rd_J"], skew["extra_J"] + skew["kfe2_J"], delta=0.001
        )
        self.assertIn("i(lstub3)", trace)
        one, remaining = solve("twin_kfe_4.7_195_kfe_W3_42")
        self.assertIsNone(one["kfe2_J"])
        self.assertIn("i(lstub4)", remaining)
        self.assertNotIn("i(lstub3)", remaining)
        self.assertAlmostEqual(one["max_V"], 49.76, delta=0.1)
        self.assertGreater(one["extra_J"], 12)
        empty, _ = solve("twin_two_0")
        self.assertEqual(empty["status"], "STOP_60V")
        for key, time in [
            ("twin_stress_ok_42", 0.839),
            ("twin_stress_kfe_lost_42", 0.195),
            ("pair_mpt_stub_open_42", 0.485),
        ]:
            r, _ = solve(key)
            self.assertEqual(r["status"], "STOP_60V")
            self.assertAlmostEqual(r["limit_ms"], time, delta=0.005)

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
                    self.assertEqual(r["trip_ms"], 560 if fault else None)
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
            ("standby_32_32_984", 12),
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
            "standby_32_20_984",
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
                self.assertEqual(r["trip_ms"], 1820 if name.endswith("1321") else 1832)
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
    def test_twin_charge_time_and_w11_current(self):
        exe = charge.compile_replay(self.engine.folder)
        ps = {p.name: p for p in cases.redundant_startup()}
        for name, code, k2, peak in (
            ("cap_twin_42_19", 0, 588, 9.15),
            ("cap_twin_42_20", 10, None, 9.15),
            ("cap_twin_32_23", 12, None, 7.50),
            ("cap_twin_slow_4.3_22", 0, 584, 9.88),
            ("cap_twin_peak_4.3_22", 0, 520, 11.01),
            ("cap_twin_slow_3.9_23", 13, None, 10.76),
            ("cap_twin_load_32_4.3_0.3_20_0", 2, None, 7.86),
            ("cap_twin_load_42_4.3_0.15_20_24", 10, None, 9.88),
            ("cap_twin_load_42_4.3_0.3_22_0", 13, None, 9.61),
            ("cap_twin_load_42_4.3_0.15_20_10.368", 0, 576, 9.88),
        ):
            p = ps[name]
            r, _, logic = charge.solve(self.engine, exe, p)
            self.assertEqual(r["fault_code"], code, name)
            self.assertEqual(r["k2_ms"], k2, name)
            self.assertEqual(logic["bus_ready"].any(), not code, name)
            self.assertAlmostEqual(r["peak_A"], peak, delta=0.02)
            self.assertAlmostEqual(r["total_mf"], p.mf + 12.672)

    @unittest.skipUnless(shutil.which("cc"), "host compiler is optional")
    def test_extra_capacitance_and_contact_gap_at_start_of_closure(self):
        exe = charge.compile_replay(self.engine.folder)
        ps = {p.name: p for p in cases.charge_cases()}
        for name, code in (
            ("bound_42_26", 0),
            ("bound_42_27", 10),
            ("cap330_42_24", 0),
            ("cap330_42_25", 10),
            ("cap220_42_25", 0),
            ("cap220_42_26", 10),
            ("cap_pad_42_23", 0),
            ("cap_pad_42_24", 10),
            ("cap470_42_25", 0),
            ("cap470_42_26", 10),
            ("cap470_42_32", 12),
            ("bound_32_28", 12),
            ("bound_w11_42_3.6", 0),
            ("standby_w_32_984", 0),
        ):
            p = ps[name]
            row, w, logic = charge.solve(self.engine, exe, p)
            self.assertEqual(row["fault_code"], code, name)
            added = {
                "cap470": 9.024,
                "cap330": 9.504,
                "cap220": 8.448,
                "cap": 10.56,
            }.get(name.split("_")[0], 7.872)
            self.assertAlmostEqual(row["total_mf"], p.mf + added)
            self.assertEqual(logic["bus_ready"].any(), not code)
            if code:
                self.assertIsNone(row["k2_gap_V"])
                self.assertEqual(row["trip_ms"], 600 if code == 10 else 160)
            else:
                # Contact control is still at zero at the start of its
                # 1 µs transition. Don't sample an already moving pole.
                t = (row["k2_ms"] + p.pickup) * 1e-3
                gap = np.interp(t, w["time"], w["v(mid)"] - w["v(bus)"])
                self.assertAlmostEqual(row["k2_gap_V"], abs(gap), delta=1e-5)
                self.assertGreater(row["k2_gap_V"], 0.25)
                if name == "standby_w_32_984":
                    self.assertAlmostEqual(row["k2_gap_V"], 0.306, delta=0.01)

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

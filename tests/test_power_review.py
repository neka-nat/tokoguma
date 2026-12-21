"""Offline review must use the same models, cases and verified exports."""

import json
import math
import shutil
import tempfile
import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import numpy as np

from tokoguma.onboard import battery
from tools import contact_load, pack_decay, pulse_compare
from tools import review_power as review
from tools.spice import burst, cases, charge, engine, pack, regen


class PackDecay(unittest.TestCase):
    def test_discharge_with_and_without_a_crossing(self):
        d = pack_decay.divider(battery.BLEED)
        self.assertAlmostEqual(d.trip_v, 29.0063343)
        self.assertAlmostEqual(d.hold_ma, 3.13406538)
        self.assertAlmostEqual(d.crossing_ms(10, 0), 34.249694, places=5)
        self.assertAlmostEqual(d.crossing_ms(10, 3), 225.595980, places=5)
        self.assertIsNone(d.crossing_ms(10, d.hold_ma))
        self.assertIsNone(d.crossing_ms(10, 4))
        for args in ((0, 0), (0.1, -1), (1, math.nan), (math.inf, 3), (10, 3, 24)):
            with self.assertRaises(ValueError):
                d.crossing_ms(*args)

    def test_component_sensitivities(self):
        sweeps = pack_decay.sensitivity()["bleeds"]
        self.assertEqual(sweeps[0]["ohm"], battery.BLEED)
        points = sweeps[0]["corners"]
        self.assertEqual(len(set(points)), 384)
        self.assertAlmostEqual(min(d.hold_ma for d in points), 2.955188, places=6)
        self.assertAlmostEqual(max(d.hold_ma for d in points), 3.283210, places=6)
        for current, expected, held in (
            (2, 384, 0),
            (2.5, 72, 0),
            (3, 0, 32),
            (4, 0, 384),
        ):
            times = [d.crossing_ms(10, current) for d in points]
            self.assertEqual(sum(t is not None and t < 100 for t in times), expected)
            self.assertEqual(times.count(None), held)
        for row in sweeps[1:]:
            self.assertGreater(row["peak_w"], sweeps[0]["peak_w"])
            self.assertTrue(all(d.crossing_ms(10, 3) < 100 for d in row["corners"]))

    @unittest.skipUnless(shutil.which("ngspice"), "ngspice is optional")
    def test_switched_supply_and_loaded_divider(self):
        with tempfile.TemporaryDirectory() as tmp:
            sim = engine.Engine(tmp)
            rows = {}
            for leak in (0, 2.5, 3, 4):
                p = pack.Loss(f"bms_{leak}", total_uf=10, leak_ma=leak, open_ms=100)
                rows[p.name] = {
                    "leak_ma": leak,
                    "total_uf": p.total_uf,
                    "open_ms": p.open_ms,
                    "vf": p.vf,
                    "bleed": p.bleed,
                    **pack.loss_metrics(p, sim.run(pack.loss(p))),
                }
            pack_decay.compare_loss(rows)
            for field, value in (
                ("bleed", 0),
                ("leak_ma", None),
                ("uv_ms", float("nan")),
            ):
                with (
                    self.subTest(field=field),
                    self.assertRaisesRegex(ValueError, "U13"),
                ):
                    pack_decay.compare_loss({"broken": {**rows["bms_0"], field: value}})
            rows["bms_0"]["uv_ms"] += 0.01
            with self.assertRaisesRegex(ValueError, "U13"):
                pack_decay.compare_loss(rows)

            # Solve the individual resistors and the two input currents,
            # measuring the actual sense node without an equivalent divider.
            for n, sign in enumerate((-1, 1)):
                x = 1 + sign * battery.R_SPREAD
                y = 1 - sign * battery.R_SPREAD
                vf = 0.6 + sign * 0.3
                threshold = 0.3945 + sign * 0.005
                bleed = battery.BLEED * (1 + sign * pack_decay.SPREAD)
                d = pack_decay.divider(
                    bleed, threshold, vf, x, y, x, 25e-9 * sign, -15e-9 * sign
                )
                circuit = engine.Deck(
                    f"loaded_{n}",
                    f"""
.ic v(pack)=42
C1 pack 0 10u
Iback 0 pack 2m
R84 pack 0 {bleed}
Vd10 pack div {vf}
R81 div uv {battery.TOP * x}
R82 uv ov {battery.MID * y}
R83 ov 0 {battery.LOW * x}
Ia uv 0 {25 * sign}n
Ib ov 0 {-15 * sign}n
""",
                    "v(uv)",
                    0.1,
                    10e-6,
                )
                w = sim.run(circuit)
                (t,) = engine.edges(w["time"], w["v(uv)"], threshold, rising=False)
                self.assertAlmostEqual(t * 1e3, d.crossing_ms(10, 2), delta=0.001)


class PulseComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = {p.name: p for p in pulse_compare.pulses()}

    def test_same_energy_different_sources_and_duration(self):
        self.assertEqual(len(self.models), 410)
        self.assertEqual(len({replace(p, name="") for p in self.models.values()}), 410)
        self.assertIn("tools/pulse_compare.py", pulse_compare.inputs())
        for label in ("pdb", "both", "lost", "5r6"):
            for source, count in (("kfe", 1), ("all", 3)):
                short, same, full = (
                    self.models[f"work_{label}_{source}_{mode}"]
                    for mode in ("short", "same", "full")
                )
                self.assertEqual(short.ms, full.ms)
                self.assertEqual(same.joules, full.joules)
                self.assertEqual(full.joules, regen.PULSE_J)
                self.assertEqual(len(full.sources), count)
                self.assertEqual(full.cut, "W3")
                self.assertEqual(full.branches, 0)
                for p in (short, same):
                    self.assertAlmostEqual(p.joules / p.ms, 0.7 * count)
                    self.assertEqual(
                        replace(p, name=full.name, ms=full.ms, joules=full.joules), full
                    )

    def test_w1_loses_one_resistor_or_one_complete_group(self):
        for axis, name, missing in (("kfe", "extra", "kfe2"), ("hfe", "spare", "hfe2")):

            def model(label, axis=axis):
                return self.models[f"work_W1_{label}_{axis}_4.7_32.5_0"]

            split, twin, feed = map(model, ("split", "twin", "feed"))
            self.assertEqual(split.parallel_count(name), 3)
            self.assertEqual(sum(map(split.parallel_count, split.added)), 7)
            self.assertEqual(twin.parallel_count(name), 2)
            self.assertNotIn(missing, twin.added)
            self.assertEqual(sum(map(twin.parallel_count, twin.added)), 6)
            self.assertEqual(feed, replace(twin, name=feed.name, extra_feed=2626))
            self.assertEqual(
                model("pad"), replace(feed, name=model("pad").name, haa_uf=5.94)
            )
            self.assertEqual(
                model("5r8"), replace(feed, name=model("5r8").name, parallel_rd=5.8)
            )
            self.assertEqual(
                model("rd"), replace(twin, name=model("rd").name, parallel_rd=5.8)
            )
            for p in (split, twin, feed):
                self.assertAlmostEqual(p.extra_esr * p.extra_parallel, 0.0325)
                self.assertEqual(p.sources, ("haa", "hfe", "kfe"))
                self.assertEqual(p.cut, "W1")
        self.assertEqual(sum(p.edge_us == 0.1 for p in self.models.values()), 192)

    def test_harness_bypass_and_bias_are_independent_variables(self):
        for key, p in self.models.items():
            if not key.startswith("work_W1_short_"):
                continue
            self.assertEqual((p.ms, p.cut, p.injection), (5, "W1", "all"))
            self.assertEqual((p.parallel_rd, p.extra_feed), (7, 2424))
            self.assertEqual((p.bias_uf, p.stub_mm, p.haa_esr), (0.9, 10, 0.12))
            for label, changed in (
                ("long", {"stub_mm": 20}),
                ("plain", {"haa_esr": 0.02}),
                ("slow", {"extra_feed": 2626}),
                ("bias", {"bias_uf": 1}),
            ):
                other = key.replace("_short_", f"_{label}_")
                self.assertEqual(self.models[other], replace(p, name=other, **changed))
        fast = self.models["work_W1_short_kfe_1_32.5_0_edge"]
        text = regen.deck(fast).body
        self.assertIn("Rpad haa pad 0.12", text)
        self.assertIn("Cpad endpad 0 3.96u", text)
        self.assertIn("Lpad pad endpad 10n", text)
        self.assertIn("R101 bus b_mid 1212", text)
        self.assertIn("Cbias bias 0 0.9u", text)
        leads = [line for line in text.splitlines() if line.startswith("Lstub")]
        self.assertEqual([line.split()[-1] for line in leads], ["0.02u"] * 3)
        for cut in ("intact", "W2", "W3"):
            key = f"work_route_{cut}_kfe_1_32.5_0"
            self.assertEqual(
                self.models[key],
                replace(fast, name=key, cut="" if cut == "intact" else cut),
            )
        corners = [p for k, p in self.models.items() if k.startswith("work_rc_")]
        self.assertEqual(len(corners), 32)
        self.assertEqual({p.haa_uf for p in corners}, {3.96, 4.84})
        self.assertEqual({p.haa_esr for p in corners}, {0.095, 0.15})
        self.assertEqual({p.haa_nh for p in corners}, {10, 40})
        for label, watts in (("full", regen.PULSE_J / 0.005), ("700", 700)):
            p = self.models[f"work_knee_{label}_kfe_1_32.5_0"]
            self.assertEqual((p.sources, p.cut), (("kfe",), "W3"))
            self.assertAlmostEqual(1000 * p.joules / p.ms, watts)

    def test_feed_tolerance_and_w3_bank_comparisons(self):
        starts = list(pulse_compare.starts())
        self.assertEqual(len(starts), 10)
        for p in starts:
            if p.name.startswith("cap_short_"):
                self.assertEqual(p.extra_feed, 2376)
                self.assertAlmostEqual(p.mf - int(p.name.split("_")[-1]), 0.01936)
            else:
                self.assertEqual(p.extra_feed, 2574)
            self.assertAlmostEqual(p.local * p.connected * p.local_mf, 12.672)
        trains = list(pulse_compare.repeated())
        self.assertEqual(len(trains), 24)
        baseline = {t.circuit.name: t for t in burst.comparisons()}
        for t in trains:
            c = t.circuit
            if "_short_" in c.name:
                old = baseline[c.name.replace("short", "6r8")]
                model = replace(old.circuit, name=c.name, stub_mm=10, extra_feed=2424)
                self.assertEqual(t, replace(old, circuit=model))
            else:
                self.assertEqual(c.extra_feed, 2626)
                self.assertEqual(c.parallel_rd, 5.8 if c.corner == "high" else 5.4)
            self.assertEqual(len(t.bank), 3)
            self.assertEqual(t.hz, 5)

    @unittest.skipUnless(shutil.which("ngspice"), "ngspice is optional")
    def test_crossing_truncates_energy_and_distinguishes_both_peaks(self):
        with tempfile.TemporaryDirectory() as tmp:
            solver = engine.Engine(tmp)

            def solve(key):
                p = self.models[key]
                return pulse_compare.analyze(p, solver.run(regen.deck(p)))

            row = solve("work_pdb_kfe_short")
            self.assertEqual(row["status"], "STOP_60V")
            self.assertAlmostEqual(row["peak_us"], 6.61, delta=0.1)
            self.assertLess(row["input_J"], 0.005)
            self.assertIsNone(row["gate_us"])
            self.assertIsNone(row["haa_fall_V"])
            original = solve("work_W1_twin_kfe_4.7_32.5_0")
            lower = solve("work_W1_feed_kfe_4.7_32.5_0")
            self.assertLess(lower["gate_us"], original["gate_us"])
            self.assertGreater(original["haa_before_V"], regen.V_TARGET)
            self.assertAlmostEqual(original["peak_us"], original["gate_us"], delta=1)
            self.assertLess(lower["haa_before_V"], regen.V_TARGET)
            self.assertGreater(lower["peak_us"], 5000)
            self.assertAlmostEqual(lower["haa_fall_V"], lower["max_V"])
            self.assertLess(lower["input_J"], lower["joules"])


class ContactResistance(unittest.TestCase):
    def test_probe_release_cases_keep_failures_and_load_changes_separate(self):
        parts = {p.name: p for p in contact_load.turnoff_cases()}
        self.assertEqual(len(parts), 91)
        base = parts["tailK2_ref_add0"]
        deck = charge.deck(base, charge.Schedule())
        for ma in (0, 5, 20, 55, 80):
            p = parts[f"tailK2_ref_add{ma}"]
            self.assertEqual(replace(p, name=base.name, return_step_ma=0), base)
            circuit = contact_load.loaded(deck, p)
            self.assertIn(f"1450m 0 1451m {ma}m", circuit.body)
            self.assertNotIn("Vrequest_load", circuit.body)
        for pole in ("left", "right"):
            for ms in (1, 6, 14, 23):
                other = parts[f"tailK2_ref_{pole}{ms}"]
                self.assertEqual(
                    other,
                    replace(
                        base,
                        name=other.name,
                        late_pole=pole,
                        late_open_ms=charge.END_MS + ms,
                    ),
                )
        with self.assertRaises(ValueError):
            contact_load.loaded(deck, replace(base, step_a=1))

    def test_release_comparison_uses_distinct_samples_before_ready(self):
        t = np.arange(4, 1400, 4)
        active = (
            ((t >= 32) & (t < 80))
            | ((t >= 752) & (t < 800))
            | ((t >= 1232) & (t < 1336))
        )
        adc = np.full(t.shape, 36)
        adc[t == 84] = 35
        adc[t == 804] = 34
        adc[t == 1340] = 32
        logic = {
            "ms": t,
            "probe": active,
            "current": adc,
            "k2_current": t < 1340,
            "bus_ready": t >= 1360,
            "relays": np.full(t.shape, 3),
            "indeterminate": np.zeros_like(t),
        }
        measures = contact_load.turnoff(logic)
        self.assertEqual(
            measures,
            {
                "check_ms": 1340,
                "pb3_code": 6,
                "drop1": 1,
                "drop2": 2,
                "drop3": 4,
                "excess": 2,
            },
        )
        self.assertEqual(contact_load.turnoff(dict(logic, current=adc + 2)), measures)
        for invalid in (
            {"ms": t + (t == 804)},
            {"probe": active & (t < 1200)},
            {"bus_ready": t >= 1340},
            {"indeterminate": t == 84},
            {"relays": np.where(t == 1340, 0, 3)},
        ):
            with self.assertRaises(ValueError):
                contact_load.turnoff({**logic, **invalid})

    def test_add_resistance_to_one_pole_only(self):
        models = {p.name: p for p in contact_load.loads()}
        self.assertEqual(len(models), 30)
        ref = models["k2R_12_42_8_0"]
        high = models["k2R_100_42_8_0"]
        self.assertEqual(replace(ref, name=high.name, k2_mohm=100), high)
        deck = charge.deck(ref, charge.Schedule())
        source = contact_load.loaded(deck, ref)
        self.assertNotIn("Rwear", source.body)
        self.assertIn("2020m 0 2021m 8 2061m 8 2062m 0", source.body)
        aged = contact_load.loaded(deck, high)
        self.assertEqual(
            aged.body.replace("Rwear k2tail aged 0.088\nVk2 aged", "Vk2 k2tail"),
            source.body,
        )
        with self.assertRaisesRegex(ValueError, "K2"):
            contact_load.loaded(aged, high)
        with self.assertRaisesRegex(ValueError, "K2"):
            contact_load.loaded(deck, replace(high, k2_mohm=5))

    def test_only_estimate_after_a_complete_load_change(self):
        ticks = np.arange(4, 2204, 4)
        high = (ticks > 2020) & (ticks <= 2060)
        logic = {
            "ms": ticks,
            "mid": 600 - high * 10,
            "bus": 598 - high * 23,
            "current": 40 + high * 200,
            "bus_ready": ticks > 1800,
        }
        expected = (65 * 13) / (5 * 200 / 0.125) * 1000 - 4
        self.assertAlmostEqual(contact_load.estimate(logic), expected)
        self.assertAlmostEqual(
            contact_load.estimate({**logic, "bus": logic["bus"] + 2}), expected
        )
        self.assertIsNone(contact_load.estimate({**logic, "current": high * 10}))
        with self.assertRaises(ValueError):
            contact_load.estimate({"ms": ticks[:100]})

        p = contact_load.TestLoad("example", k2_mohm=100, step_a=8)
        row = {"pi_ms": 1780, "trip_ms": None}
        # Linear interpolation at the pulse boundaries, include release
        # loss even after the firmware has tripped.
        w = {"time": np.array([2.0, 2.04, 2.07]), "i(vk2)": np.full(3, 8.0)}
        measured = contact_load.measure(p, row, w, logic)
        self.assertAlmostEqual(measured["right_W"], 8**2 * 0.094)
        self.assertAlmostEqual(measured["right_J"], 0.042 * 8**2 * 0.094)
        self.assertAlmostEqual(measured["estimate_mohm"], expected)
        interrupted = contact_load.measure(p, dict(row, trip_ms=2032), w, logic)
        self.assertIsNone(interrupted["estimate_mohm"])
        self.assertEqual(interrupted["right_J"], measured["right_J"])
        before = contact_load.measure(p, {"pi_ms": None, "trip_ms": 1220}, w, logic)
        self.assertTrue(all(v is None for v in before.values()))


class PowerReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.spice = self.root / "単発 #1"
        self.braking = self.root / "braking"
        self.out = self.root / "power-review.html"
        self.spice.mkdir()

    def sample(self, data, **kwargs):
        info = {"hardware": "UNTESTED", "inputs": {"example": "digest"}}
        info.update(kwargs)
        files = {"run.json": json.dumps(info), "test.csv": "case,v\n" + data}
        lines = []
        for name, content in files.items():
            raw = content.encode()
            (self.spice / name).write_bytes(raw)
            lines.append(f"{sha256(raw).hexdigest()}  {name}\n")
        (self.spice / "SHA256SUMS").write_text("".join(lines))
        return review.Results(self.spice, {"example": "digest"})

    def test_separate_repeats_and_reject_wrong_rows(self):
        for suffix in ("_fine", "_coarse"):
            name = "one" + suffix
            keys = {"one", name}
            data = f"one,2.4\n{name},2.3\n"
            r = self.sample(data)
            self.assertEqual(
                r.rows("test.csv", keys, suffix), {"one": {"case": "one", "v": 2.4}}
            )
            for bad in (
                data + data,
                data + "x,3\n",
                "one,2.4\n",
                data.replace("2.3", "NaN"),
                data.replace("2.3", "2,3"),
                data.replace(",2.3", ""),
            ):
                with self.assertRaises(ValueError):
                    self.sample(bad).rows("test.csv", keys, suffix)

    def test_reject_stale_inputs_and_damaged_results(self):
        for kwargs in ({"inputs": {}}, {"hardware": "TESTED"}):
            with self.assertRaises(ValueError):
                self.sample("", **kwargs)
        r = self.sample("one,1\n")
        (self.spice / "test.csv").write_text("case,v\none,42\n")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            r.rows("test.csv", {"one"}, "_fine")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            r.read("test.csv", check_only=True)

    def test_complete_routes_and_matched_pairs(self):
        transient = {p.name: p for p in cases.regen_cases()}
        links = cases.ROUTES
        self.assertEqual(len(links), 192)
        self.assertEqual(len(set(links.values())), 192)
        self.assertEqual(
            sum(key.startswith("split_plain_") for key in links.values()), 132
        )
        self.assertEqual(links["split_pad_hfe_0_10"], "split_mpt_esr_hfe_0")
        for key, base in links.items():
            a, b = transient[key], transient[base]
            self.assertEqual(a.haa_uf, 1.98)
            self.assertEqual(replace(a, name=base, haa_uf=0), b)

    def test_refinement_history_and_numeric_columns(self):
        circuits = {p.name: p for p in cases.regen_cases()}
        key, control = next(iter(cases.ROUTES.items()))
        paired = {key: control}
        rows = {name: {"step_us": 0.1} for name in (key, control)}
        history = [
            {"with_pad": key, "without_pad": control, "base_us": s, "fine_us": s / 2}
            for s in (0.4, 0.2)
        ]
        info = {"route_refinements": history}
        self.assertEqual(review.route_steps(info, rows, circuits, paired), 1)
        rows[key]["step_us"] = 0.2
        with self.assertRaisesRegex(ValueError, "unmatched timestep"):
            review.route_steps(info, rows, circuits, paired)
        history.reverse()
        with self.assertRaisesRegex(ValueError, "inconsistent refinement"):
            review.route_steps(info, rows, circuits, paired)
        rows[key]["step_us"] = "<b>0.2</b>"
        with self.assertRaisesRegex(ValueError, "invalid measurement"):
            review.subset(rows, paired, "step_us")
        rows[key]["step_us"] = None
        with self.assertRaisesRegex(ValueError, "invalid measurement"):
            review.subset(rows, paired, "step_us")
        numeric = {key: {"limit_ms": None, "max_V": 49.0}}
        self.assertEqual(
            review.subset(numeric, [key], "limit_ms max_V", optional=("limit_ms",)),
            numeric,
        )

    def test_twin_evidence_keeps_steps_counts_and_per_bank_heat(self):
        key = "twin_skew_kfe_ok_42"
        circuit = next(p for p in cases.regen_cases() if p.name == key)
        inputs = {key: circuit}
        rows = {key: {"step_us": circuit.step_us / 2}}
        info = {
            "twin_refinements": [
                {
                    "case": key,
                    "base_us": circuit.step_us,
                    "fine_us": circuit.step_us / 2,
                }
            ]
        }
        self.assertEqual(review.twin_steps(info, rows, inputs), 1)
        with self.assertRaisesRegex(ValueError, "unmatched timestep"):
            review.twin_steps({"twin_refinements": []}, rows, inputs)
        info["twin_refinements"] *= 2
        with self.assertRaisesRegex(ValueError, "inconsistent refinement"):
            review.twin_steps(info, rows, inputs)
        trial = next(
            t for t in burst.comparisons() if t.circuit.name == "kfe_twin_6r8_60_offset"
        )
        data = {
            "branch_count": 2,
            "secondary_corner": "high",
            "cap_count": 6,
            "first_rd_W": 59.0,
            "second_rd_W": 0.0,
            "rd_W": 59.0,
            "each_parallel_W": 29.5,
        }
        review.verify_banks(trial, data)
        for change in (
            {"second_rd_W": None},
            {"cap_count": 3},
            {"branch_count": 1},
            {"secondary_corner": "low"},
            {"each_parallel_W": 14.75},
            {"first_rd_W": 30},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review.verify_banks(trial, {**data, **change})

    def test_safe_offline_destination(self):
        with patch.object(review, "collect", return_value={"version": "</script>"}):
            for path in (
                self.spice / "a.html",
                self.braking / "b.html",
                self.root / "other.csv",
            ):
                with self.assertRaises(ValueError):
                    review.write_report(self.spice, self.braking, path)
            review.write_report(self.spice, self.braking, self.out)
            text = self.out.read_text()
            self.assertIn("実機未検証", text)
            self.assertNotIn("PAYLOAD", text)
            self.assertIn(r"\u003c/script>", text)
            self.assertIn("%20%231", text)
            self.assertNotIn(str(self.root), text)
            with self.assertRaises(FileExistsError):
                review.write_report(self.spice, self.braking, self.out)
            with self.assertRaises(ValueError):
                review.write_report(
                    self.spice, self.braking, self.root / "broken.html", self.root
                )
            extra = self.root / "pulses"
            combined = self.root / "with-pulses.html"
            with (
                patch.object(
                    review,
                    "collect",
                    return_value={"version": "ngspice-42", "pulses": 3},
                ),
                patch.object(
                    review, "pulse_results", return_value={"count": 170}
                ) as read,
            ):
                review.write_report(self.spice, self.braking, combined, extra)
            read.assert_called_once_with(extra, "ngspice-42")
            output = combined.read_text()
            self.assertIn('"pulses":3', output)
            self.assertIn('"pulse_dir":"pulses"', output)

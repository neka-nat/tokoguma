"""PWR1 integration checks without instruments, GPIO or a connected motor."""

import re
import shutil
import subprocess
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from electronics.PWR1.firmware import host
from tokoguma.onboard import battery, contact, power, protection, pwr1, shunt, wiring
from tools import export_pwr1 as fab


class BoardTests(unittest.TestCase):
    def test_native_stack_bom_and_pins(self):
        fab.check_board(fab.SOURCE)
        parts = fab.read_bom(fab.SOURCE / "bom.csv")
        fab.check_pins(pwr1.LAYOUT)
        self.assertEqual(Counter(p["type"] for p in parts.values()),
                         {"SMD": 190, "THT": 18, "WIRE": 6, "NPTH": 6})
        for ref, mpn in [
            ("F1 F2 F3 F4", "0885005.DR"), ("F7", "0885002.DR"), ("F5", "08853.15DR"), ("F6", "0885001.DR"),
            ("C11 C12 C13 C14", "EKZN800ELL152MMP1S"), ("RT1", "NT08104F3435B1F"),
            ("K1 K2 K3", "AHEV2291"), ("U6", "STWD100NXWY3F"), ("U9", "ATMEGA328P-AU"),
            ("U10 U12", "LTV-817-C"), ("U11", "TLV1701AIDBVR"),
            ("C50 C51", "CL21C222JBFNNNE"), ("RS2", "WSLP39214L000FEA"), ("U14", "INA240A4DR"), ("U15", "TLV9022DR"),
            ("R85 R110", "0805W8F3902T5E"), ("U7", "SN74HCS74DR"), ("R6 R32", "0805W8F4701T5E"),
            ("U17", "TLV9021DBVR"), ("U16", "SN74LVC1G125DBVR"),
            ("R98 R99 R100 R101 R102 R103 R104 R105", "352230RFT"),
            ("RS1", "WSLP39212L500FEA"), ("R30", "RT0805BRD0717K8L"),
            ("J9", "B7B-XH-A(LF)(SN)"), ("Q9", "2N7002,215"), ("R64 R67", "RT0805BRD07100KL"),
            ("D8", "1SMB5944BT3G"), ("R76", "35221K5FT"), ("Q1", "IPB048N15N5LFATMA1"),
            ("D10", "BAS21,215"), ("U13", "TPS3700DDCR"), ("R84", "CRCW201010K0FKEFHP"),
            ("D1", "XFD11K45CA-M3/I"), ("D2", "TPSMB64A-L"), ("U5", "MCP6549-I/SL"),
            ("R53 R54 R55 R56", "CRCW25121R50FKEGHP"), ("Q6 Q10", "IRF5210STRLPBF"),
        ]:
            self.assertEqual({parts[r]["mpn"] for r in ref.split()}, {mpn})
        self.assertEqual(parts["C11"]["value"], f"{1000 * shunt.PWR_MF:g}u 80V")
        self.assertEqual((power.MIN_MF, power.MAX_MF), (2.16, 3.24))
        self.assertEqual(parts["RT1"]["value"], "10k B3435")
        # W18 switches use the local 5 V rail and pull-ups. Each NO contact also discharges a capacitor.
        self.assertEqual(parts["U4"]["value"], "LM78M05")
        self.assertEqual(pwr1.LAYOUT["U4"].pins()[3], "VCC")
        self.assertEqual(pwr1.LAYOUT["J9"].pins()[1], "GND")
        for pin, net, resistor, cap in ((2, "ARM_N", "R44", "C38"), (3, "START_N", "R45", "C39")):
            self.assertEqual(pwr1.LAYOUT["J9"].pins()[pin], net)
            self.assertEqual(set(pwr1.LAYOUT[resistor].nets), {"VCC", net})
            self.assertEqual(set(pwr1.LAYOUT[cap].nets), {net, "GND"})
            self.assertEqual(parts[resistor]["value"], "10k")
            self.assertEqual(parts[cap]["value"], "100n 100V")
        holes = list(pwr1.bores())
        self.assertEqual(len(holes), len({(x, y) for _, _, x, y, _ in holes}))
        self.assertEqual(sum(pin == 0 for _, pin, *_ in holes), 7)
        self.assertEqual(sum(ref == "J10" for ref, *_ in holes), 6)
        for n in (1, 2, 3):
            k = pwr1.LAYOUT[f"K{n}"]
            # Reflect the HE-V bottom-view drawing, independent of board orientation.
            ends = {pin: [] for pin in range(1, 7)}
            for ref, pin, x, y, d in holes:
                if ref == k.ref:
                    self.assertEqual(d, 2.1)
                    ends[pin].append((x, y))
            for i, x in enumerate((-18.8, -6.6, 6.6, 18.8), 1):
                self.assertEqual(sorted(ends[i]), sorted(k.point(x+dx, -11.15) for dx in (-2.2, 2.2)))
            self.assertEqual(ends[5], [k.point(20, 14.25)])
            self.assertEqual(ends[6], [k.point(-20, 14.25)])
            self.assertEqual(k.pins()[5], f"COIL{n}")
            self.assertEqual(k.pins()[6], "NC_A" if n == 1 else "NC_B")

    def test_corrupted_bom_and_pin_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "bom.csv"
            data = (fab.SOURCE / "bom.csv").read_text()
            for before, after in (("K1 K2 K3,3", "K1 K2 K3,2"), ("U10 U12", "U10 U10"),
                                  ("4m 5W", "2m 5W"), ("352230RFT", "3522047RFT"),
                                  ("SN74HCS74DR", "SN74HC74DR"), ("TLV9021DBVR", "TLV9031DBVR"),
                                  ("INA240A4DR", "INA240A2DR"), ("TLV9022DR", "TLV9032DR"),
                                  ("2.5m 5W", "2m 5W"), ("08853.15DR", "0885002.DR"),
                                  ("B7B-XH-A(LF)", "B5B-XH-A(LF)"), ("17.8k", "17.5k"),
                                  ("TPS3700DDCR", "TPS3700DSER"), ("1.13k", "1.1k"), ("560R", "510R"),
                                  ("TPSMB64A-L", "TPSMB64A-VR"), ("MCP6549-I/SL", "MCP6549T-I/SL"),
                                  ("C640923", "C626822")):
                self.assertIn(before, data)
                target.write_text(data.replace(before, after))
                with self.assertRaises(ValueError):
                    fab.read_bom(target)
        for ref in (
            "J9", "Q9", "R74", "R5", "R6", "U7", "R32", "C44", "U1", "R76", "D8", "U5", "U8", "U11", "U12", "Q6", "Q10", "Q11",
            "R77", "D9", "C45", "F4", "K3", "J10", "R24", "C31", "RT1", "U13", "D10", "C46",
            "R81", "R82", "R83", "R84", "K2", "RS2", "U14", "U15", "U16", "U17", "Q12", "C50", "C51", "C52",
            *(f"R{n}" for n in range(85, 114)),
        ):
            p = pwr1.LAYOUT[ref]
            broken = replace(p, nets=("short", *p.nets[1:]))
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                fab.check_pins(dict(pwr1.LAYOUT, **{ref: broken}))

    def test_markings_follow_bom_on_both_faces(self):
        original = (fab.SOURCE / fab.PCB).read_text()
        parts = fab.read_bom(fab.SOURCE / "bom.csv")
        for ref, old, new in (
            ("revision", 'gr_text "r0.5  /  10S"', 'gr_text "r0.3  /  10S"'),
            ("revision", 'gr_text "10S    42V MAX     0.5"', 'gr_text "10S    43V MAX     0.5"'),
            ("C11", 'gr_text "80V"', 'gr_text "100V"'),
            ("F2", 'gr_text "F2  5A"', 'gr_text "F2  7A"'),
            ("F7", 'gr_text "F7 2A"', 'gr_text "F7 1A"'),
            ("U17", 'gr_text "U17"', 'gr_text "U19"'),
            ("RS2", 'gr_text "RS2   4m"', 'gr_text "RS2   2m"'),
            ("RS1", 'gr_text "RS1  2m5"', 'gr_text "RS1  2m0"'),
            ("J9", 'gr_text "0   R   S   T   0   H   0"', 'gr_text "0   R   S   T   0"'),
        ):
            with self.subTest(ref=ref), self.assertRaisesRegex(ValueError, "silkscreen " + ref):
                fab.check_markings(original.replace(old, new, 1), parts)

    def test_every_terminal_used_exactly_once(self):
        terms = list(wiring.terminations())
        self.assertEqual(len(terms), 134)
        seen = Counter(t[k] for t in terms for k in ("source", "dest"))
        self.assertEqual(
            Counter({k: v for k, v in seen.items() if k.startswith("J")}),
            Counter(f"J{n}.{i}" for n in range(1, 11)
                    for i, net in pwr1.LAYOUT[f"J{n}"].pins().items() if net != "NC")
        )
        self.assertEqual({k: v for k, v in seen.items() if k.startswith("Pi.") and v > 1}, {})
        self.assertFalse(set(seen).intersection({"Pi.2", "Pi.4", "Pi.6", "Pi.9"}))
        self.assertEqual({k: v for k, v in seen.items() if k.startswith("PD1.")}, {"PD1.+": 1, "PD1.-": 1})
        links = {t["source"]: t["dest"] for t in terms if t["route"] == "W19"}
        self.assertEqual(links, {"Pi.16": "J10.1", "Pi.14": "J10.2", "Pi.17": "J10.5", "Pi.18": "J10.6"})
        for n in range(1, 5):
            wires = [t for t in terms if t["route"] == f"feed_M{n}"]
            self.assertEqual([w["source"] for w in wires], [f"J{n+2}.1", f"J{n+2}.2"])
            self.assertEqual([w["dest"] for w in wires], [f"XT{n}_F.+", f"XT{n}_F.-"])
            upper = [t for t in terms if t["route"] == f"feed_M{n}_top"]
            self.assertEqual([w["source"] for w in upper], [f"XT{n}_M.+", f"XT{n}_M.-"])
            self.assertEqual([w["signal"] for w in upper], [w["signal"] for w in wires])
            self.assertEqual([w["dest"] for w in upper], [f"PDB1.J{n}01.1", f"PDB1.J{n}01.2"])
        bad = replace(pwr1.LAYOUT["J8"], nets=("AUX12", "NC_B", "AUX12", "NC_A"))
        with patch.dict(pwr1.LAYOUT, {"J8": bad}), self.assertRaisesRegex(ValueError, "J8.2"):
            list(wiring.terminations())

    def test_thermal_path_and_voltage_stress(self):
        cables = {r["source"]: r["dest"] for r in wiring.terminations()}
        self.assertEqual(cables["J9.6"], "splice.T")
        self.assertEqual(cables["J9.7"], "splice.0")
        src = "splice.T"
        for n in (1, 2, 5, 3, 4):
            self.assertEqual(cables[src], f"TS{n}.A")
            src = f"TS{n}.B"
        self.assertEqual(cables[src], "splice.0")
        for r in protection.thermal_loop():
            if not r["closed"]:
                self.assertLess(r["open_to_3V_us"], 400)
            if r["loop_ohm"] == 0.25:
                self.assertTrue(2 < r["loop_mA"] < 2.5)
                self.assertLess(r["gate_V"], 0.001)
        ntc = {r["limit"]: r["nominal_C"] for r in protection.ntc() if r["beta_K"] == 3435}
        self.assertLess(ntc["board_reset"], ntc["board_trip"])
        self.assertLess(ntc["plate_reset"], ntc["plate_trip"])
        risk = {r["case"]: r for r in protection.input_stress()}
        self.assertLess(risk["residual_reverse"]["D8_open_U1_margin_V"], 0)
        self.assertEqual(risk["residual_reverse"]["ideal_U1_differential_V"], 62)
        self.assertAlmostEqual(risk["residual_reverse"]["ideal_D8_mA"], 22 / 1.5)
        self.assertTrue(all(r["Q1_VDS_margin_V"] > 0 for r in risk.values()))
        self.assertEqual(risk["D1_negative"]["status"], "REVIEW_ONLY")
        self.assertAlmostEqual(risk["D1_negative"]["ideal_absolute_margin_V"], 9.7)
        self.assertEqual(risk["D1_negative_held"]["status"], "VERIFY_CLAMP")
        self.assertEqual(risk["D1_fast_negative"]["status"], "LIMIT_REACHED")
        self.assertEqual(risk["D1_fast_positive"]["status"], "LIMIT_REACHED")
        self.assertEqual(risk["D1_fast_positive"]["pulse_us"], "8/20")
        self.assertEqual(risk["D2_source_present"]["status"], "OUTSIDE_OPERATION")
        self.assertEqual(risk["D2_source_open"]["status"], "VERIFY_CLAMP")
        self.assertEqual(risk["full"]["status"], "REVIEW_ONLY")
        typical = [r for r in protection.sense_clamp() if r["cathode_uA"] == 3.5 and r["R76_ohm"] == 1500]
        self.assertEqual({r["KS_error_mV"] for r in typical}, {5.25})
        short = list(protection.assist_short())
        singles = [r for r in short if r["case"] in ("Q6_short", "Q10_short")]
        self.assertEqual(len(singles), 72)
        self.assertTrue(all(r["assist_initial_A"] == 0 and r["K3_initial_A"] < 10 for r in singles))
        self.assertTrue(all(r["over_K3_inrush"] for r in short if r["case"] == "both_short"))
        self.assertTrue(any(r["over_F7_nominal_melt"] for r in short))
        self.assertTrue(all(4.2 < r["EN2_V"] < 5 for r in protection.assist_gates()))
        self.assertTrue(any(r["below_40A"] is False for r in power.contact_step()))

    def test_fuse_stress_and_published_dc_test_points(self):
        parts = fab.read_bom(fab.SOURCE / "bom.csv")
        rows = {r["ref"]: r for r in protection.fuse_loads()}
        self.assertEqual(rows.keys(), protection.FUSES.keys())
        for ref, r in rows.items():
            if ref != "FMAIN":
                for part in ("F1 F2 F3 F4".split() if ref == "F1..4" else (ref,)):
                    self.assertEqual(r["part"], parts[part]["mpn"])
            voltage, current = (
                (48, 1400) if ref == "FMAIN" else (350, 1500) if ref in ("F6", "F7") else (125, 1500)
            )
            self.assertEqual((r["interrupt_test_VDC"], r["interrupt_A"]), (voltage, current))
            self.assertGreater(voltage, power.FULL_V)
        self.assertAlmostEqual(rows["F7"]["pulse_fraction"], rows["F7"]["pulse_A2s"] / 4.7)

    def test_coils_dividers_and_closing_step(self):
        coils = list(power.auxiliary())
        self.assertEqual(len(coils), 36)
        worst = max(coils, key=lambda r: r["aux_A"])
        self.assertEqual((worst["coils"], worst["initial_C"], worst["rail_V"]), (3, 0, 12.6))
        self.assertGreater(worst["margin_to_833mA"], 120)
        self.assertGreater(worst["margin_to_10W"], 1)
        sense = list(power.sense())
        self.assertEqual(len(sense), 27)
        for r in sense:
            self.assertLess(abs(r["input_V"] - r["scaled_V"]), 0.16)
            self.assertAlmostEqual(r["U5_over_A"], r["VCC_V"] / 2.78 / 0.125)
            self.assertAlmostEqual(r["U11_veto_delta_V"], r["VCC_V"] * 1.2)
        steps = list(power.contact_step())
        self.assertEqual(len(steps), 36)
        for r in steps:
            ohm = r["loop_mohm"] / 1000
            self.assertAlmostEqual(r["loss_J"], r["I2t_A2s"] * ohm)
            self.assertAlmostEqual(r["peak_A"] * ohm, r["delta_V"])
        nominal = next(r for r in steps if r["delta_V"] == power.CLOSE_DELTA
                       and r["loop_mohm"] == 20 and r["total_mf"] == 4 * power.MAX_MF)
        self.assertGreater(nominal["peak_A"], 25)

    def test_k2_dc_window_at_independent_endpoints(self):
        limits = contact.window()
        self.assertEqual(limits["corners"], 32768)
        self.assertGreater(limits["hysteresis_min_V"], 0.0035)
        self.assertGreater(limits["low_margin_V"], 1.24)
        self.assertGreater(limits["high_margin_V"], 0.83)
        self.assertGreater(limits["zero_margin_V"], 0.021)
        # The low comparator can switch below the specified gain range.
        # A successful burden test must clear it even in that corner.
        self.assertLess(limits["rise_min_V"], 0.050)
        self.assertAlmostEqual(limits["rise_max_V"], 0.06264, places=5)
        self.assertAlmostEqual(limits["rise_max_A"], 0.11084, places=5)
        self.assertGreater(limits["upper_min_A"], 2)
        self.assertGreater(limits["margin_30_V"], 0.0087)
        self.assertAlmostEqual(limits["load_32_min_A"], 32 / (8 * 30 * 1.02 + 1))
        self.assertGreater(limits["margin_32_A"], 0.019)
        self.assertLess(limits["margin_32_A"], 0.020)
        self.assertGreater(limits["margin_42_A"], 0.060)

    def test_supervisor_and_model_limits_agree(self):
        header = (fab.SOURCE / "firmware/supervisor.h").read_text()
        values = {name: int(n) for name, n in re.findall(r"\b([A-Z_]+)\s*=\s*(\d+)", header)}
        for name, model in {
            "VB_START_MIN": battery.START_V * 1024 / 65, "VB_DRIVE_MIN": battery.DRIVE_V * 1024 / 65,
            "READY_WAIT_MS": 800, "QUALIFY_ON_MS": 36, "QUALIFY_PERIOD_MS": 160,
            "RUN_GAP_MS": 16, "RUN_ACTIVE_MS": 40,
            "PROBE_MS": 48, "PROBE_DELAY_MS": 32, "PROOF_HOLD_MS": 56,
            "TICK_MS": 4, "CHARGE_LIMIT_MS": power.CLOSE_TIMEOUT_MS,
            "FIRST_RISE_MS": power.FIRST_RISE_MS, "HALF_RISE_MS": power.HALF_RISE_MS,
            "ASSIST_LIMIT_MS": power.ASSIST_LIMIT_MS,
            "CLOSE_BAND": power.CLOSE_DELTA * 1024 / 65,
            "SECOND_STAGE_BAND": power.SECOND_DELTA * 1024 / 65,
            "CURRENT_TRIP": round(power.TRIP_A * power.SENSE_V_PER_A * 1024 / 5),
            "PLATE_TRIP": protection.PLATE_TRIP, "PLATE_REARM": protection.PLATE_REARM,
            "BOARD_TRIP": protection.BOARD_TRIP, "BOARD_REARM": protection.BOARD_REARM,
        }.items():
            self.assertEqual(values[name], model, name)

    def test_voltage_and_time_windows(self):
        rows = list(power.precharge())
        self.assertEqual(len(rows), 1134)
        self.assertEqual({r["assist_extra_ohm"] for r in rows}, {0.11, 0.30, None})
        for row in rows:
            if row["K2_request_ms"] is None:
                self.assertIn(row["status"], ("TIMEOUT", "ASSIST_TIMEOUT", "SLOW_RISE"))
            else:
                self.assertLess(row["K2_request_ms"], power.CLOSE_TIMEOUT_MS)
                self.assertLessEqual(row["delta_at_end_V"], power.CLOSE_DELTA)
                self.assertEqual(row["K3_release_ms"] - row["K2_request_ms"], 60)
            if not row["assist_fitted"]:
                self.assertEqual(row["F7_A2s"], 0)
        high = {(r["idle_A"], r["assist_fitted"]): r["K2_request_ms"] for r in rows
                if r["source_V"] == 42 and r["total_mf"] == 4 * power.MAX_MF and r["W11_ohm"] > 4.7
                and r["assist_extra_ohm"] in (None, 0.30)}
        self.assertLess(high[0.5, True], 300)
        self.assertIsNone(high[0.5, False])
        self.assertEqual(high[0.75, True], 400)
        self.assertIsNone(high[1, True])
        self.assertEqual(power.charge_case(20, 5, 0.75, True)["K2_request_ms"], 576)
        self.assertEqual(power.charge_case(32, 5, 1.25, True)["status"], "SLOW_RISE")
        self.assertGreater(min(r["precharge_margin_A"] for r in rows), 1)
        # Repeat the first instant with +6 counts of underestimated voltage
        # difference, no line impedance, and the full overhead at 30 V.
        limit = (power.SECOND_DELTA + 6 * 65 / 1024) * (
            1 / (power.PRECHARGE_R * 0.95) + 1 / (power.ASSIST_CHIP_R * 0.99 / 4 + 0.11)
        )
        self.assertLess(limit + (power.CTRL_IN_W + power.AUX_W + power.battery.IDLE_W) / 30, power.PLAN_A)
        self.assertLess(max(r["peak_with_aux_A"] for r in rows),
                        min(r["min_A"] for r in protection.current_limits()))
        self.assertLess(max(r["max_A"] for r in protection.current_limits()), power.CONTINUOUS_A)
        self.assertTrue(all(r["offset_budget_V"] > 0 for r in protection.u11_limits()))
        self.assertLess(max(r["F7_A2s"] for r in rows), protection.FUSES["F7"].melt_a2s)
        self.assertTrue(all(r["to_5V_s"] is None for r in power.residual() if r["bleeders"] == 0))
        slow = max((r for r in power.residual() if r["bleeders"]), key=lambda r: r["to_reset_s"])
        self.assertGreater(slow["to_5V_s"], 120)
        self.assertGreater(slow["to_reset_s"], slow["to_5V_s"])

    @unittest.skipUnless(shutil.which("cc") and shutil.which("make"), "needs a host C compiler")
    def test_supervisor(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(["make", "test", f"BUILD={folder}"], cwd=fab.SOURCE / "firmware",
                           check=True, capture_output=True)

    @unittest.skipUnless(shutil.which("cc") and shutil.which("make"), "needs a host C compiler")
    def test_host_and_supervisor_in_the_same_loop(self):
        # Never connect to GPIO. Use the actual C state machine, synthetic
        # divider readings, a 4 ms clock and one sample of transport delay.
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(["make", "test", f"BUILD={folder}"], cwd=fab.SOURCE / "firmware",
                           check=True, capture_output=True)
            for failure in ("stop", "heartbeat", "return", "authority", "stuck_and_open", "stuck_last_gap", "stuck_fifth"):
                with self.subTest(failure=failure), subprocess.Popen(
                    [str(Path(folder) / "test"), "--exchange"],
                    text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=1,
                ) as sim:
                    self.run_exchange(sim, failure)
                    sim.stdin.close()
                    self.assertEqual(sim.wait(timeout=3), 0)

    def run_exchange(self, sim, failure):
        link = host.Link()
        ready_n, relays, boost, probe = True, 0, 0, 0
        sequence = [0]
        overlap = []
        # A held begin signal must never be interpreted as a fresh request.
        fault_at = 14000
        drop_ms = {"stop": 0, "heartbeat": 60, "authority": 60, "return": 280, "stuck_and_open": 0, "stuck_last_gap": 0, "stuck_fifth": 0}[failure]
        for ms in range(0, 24500, 4):
            fault = failure if ms >= fault_at else ""
            # Force the Pi input low and remove PB3 feedback together
            # during either of the last two test pulses or the gap between them.
            stuck = fault in ("stuck_and_open", "stuck_last_gap", "stuck_fifth")
            reported = False if stuck else ready_n or fault == "return"
            status = link.update(ms, begin=ms >= 300, healthy=ms != fault_at or fault != "authority",
                                 ready_n=reported)
            hb = status.heartbeat and fault != "heartbeat"
            reset, start = 11000 <= ms < 11120, 11500 <= ms < 11620
            # U9: VB 567 codes. K3 first raises the bus to within 60 codes,
            # then Q6 brings it to within 8. Only K2 can sustain that bus.
            mid = 567 if relays & 1 else 80
            bus = 0
            if relays & 2:
                bus = 567
            elif relays & 4:
                bus = 564 if boost else 520
            closed = not (fault == "stop" and ms == fault_at)
            sensed = int(bool(relays & 2) and probe and not stuck)
            sim.stdin.write(f"{int(hb)} {int(reset)} {int(start)} {int(closed)} {mid} {bus} {sensed}\n")
            relays, boost, high, probe = map(int, sim.stdout.readline().split())
            if probe:
                self.assertEqual((relays, boost), (3, 0))
                self.assertFalse(status.bus_ready)
                if not high:
                    overlap.append(ms)
                    if failure == "stuck_and_open":
                        fault_at = ms + 4
                    elif failure == "stuck_last_gap" and len(overlap) == 1:
                        # 24 ms low plus 4 ms transport; receive one high.
                        fault_at = ms + 32
                    elif failure == "stuck_fifth" and len(overlap) == 7:
                        # Lose PB3 at the very last check, with the fifth low active.
                        fault_at = ms + 16
            ready_n = bool(high)
            if sequence[-1] != relays:
                sequence.append(relays)
            if ms < 12900 or failure in ("stuck_and_open", "stuck_last_gap", "stuck_fifth"):
                self.assertFalse(status.bus_ready)
            if 13300 <= ms < fault_at:
                self.assertTrue(status.bus_ready)
                self.assertEqual(relays, 3)
            if ms >= fault_at + drop_ms:
                self.assertEqual((relays, boost, ready_n), (0, 0, True))
            if ms >= fault_at + 300:
                self.assertEqual(status, host.Status())
        self.assertEqual(sequence, [0, 1, 5, 7, 3, 0])
        self.assertTrue(overlap)
        duration = 4 if failure == "stuck_and_open" else 24
        expected = list(range(overlap[0], overlap[0] + duration, 4))
        if failure not in ("stuck_and_open", "stuck_last_gap"):
            expected.extend(range(overlap[0] + 40, overlap[0] + 56, 4))
        self.assertEqual(overlap, expected)


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.link = host.Link()
        self.t = -4

    def sample(self, high=True, begin=False, healthy=True, dt=4):
        self.t += dt
        return self.link.update(self.t, healthy=healthy, begin=begin, ready_n=high)

    def begin(self):
        for _ in range(70):
            self.assertEqual(self.sample(), host.Status())
        self.assertEqual(self.sample(begin=True), host.Status(True, False))
        for t in range(1, 250):
            self.assertEqual(self.sample(), host.Status(t // 5 % 2 == 0, False))

    def first_ten(self):
        self.begin()
        for edge, ticks in enumerate((9, 31, 9, 31, 9, 31, 6, 4, 4, 4)):
            for _ in range(ticks):
                self.assertFalse(self.sample(high=edge % 2 == 1).bus_ready)

    def ready(self):
        self.first_ten()
        for t in range(3):
            self.assertEqual(self.sample(high=False).bus_ready, t == 2)

    def test_r04_never_qualifies(self):
        self.begin()
        # r0.4 sent 80 ms in each state. Check every reply, including
        # the brief interval a later rejection could otherwise hide.
        for tick in range(300):
            self.assertFalse(self.sample(high=tick // 20 % 2 == 1, begin=True).bus_ready)
            if tick >= 14:
                self.assertEqual(self.link.phase, host.Phase.OFF)

    def test_wrong_pulse_at_each_qualification_edge(self):
        for edge, limits in enumerate(host.QUALIFY_LIMITS):
            for dt in (limits[0] - 1, limits[1] + 1):
                self.setUp()
                self.begin()
                for n in range(edge + 1):
                    high = n % 2 == 1
                    duration = dt if n == edge else (36, 124, 36, 124, 36, 124, 24, 16, 16, 16)[n]
                    for _ in range(duration):
                        self.assertFalse(self.sample(high=high, dt=1).bus_ready)
                    if n < edge:
                        self.assertEqual(self.link.phase, host.Phase.QUALIFY)
                self.assertEqual(self.sample(high=not high, dt=1), host.Status())
                self.assertEqual(self.link.phase, host.Phase.OFF)

    def test_active_and_inactive_return_after_qualification(self):
        self.ready()
        # Already 8 ms into the sixth low (40 ms).
        for _ in range(7):
            self.assertTrue(self.sample(high=False).bus_ready)
        for _ in range(30):
            for _ in range(4):
                self.assertTrue(self.sample(high=True).bus_ready)
            for _ in range(10):
                self.assertTrue(self.sample(high=False).bus_ready)
        # After qualification, a long inactive interval must time out.
        for _ in range(7):
            self.assertTrue(self.sample(high=True).bus_ready)
        self.assertTrue(self.sample(high=True).bus_ready)
        self.assertEqual(self.sample(high=True), host.Status())
        for _ in range(100):
            self.assertEqual(self.sample(high=True, begin=True), host.Status())

    def test_reject_short_active_or_inactive_interval(self):
        for high, duration in ((True, 3), (False, 25)):
            self.setUp()
            self.ready()
            for _ in range(7):
                self.assertTrue(self.sample(high=False).bus_ready)
            if not high:
                for _ in range(4):
                    self.assertTrue(self.sample(high=True).bus_ready)
            self.assertTrue(self.sample(high=high).bus_ready)
            for _ in range(duration-1):
                self.assertTrue(self.sample(high=high, dt=1).bus_ready)
            self.assertEqual(self.sample(high=not high, dt=1), host.Status())
            self.assertEqual(self.link.phase, host.Phase.OFF)

    def test_active_stuck_after_last_gap_remains_ambiguous(self):
        self.first_ten()
        for ms in range(0, 60, 4):
            self.assertEqual(self.sample(high=False).bus_ready, ms >= 8)
        self.assertEqual(self.sample(high=False), host.Status())
        self.assertEqual(self.link.phase, host.Phase.OFF)

    def test_truncated_low_never_qualifies(self):
        for duration in range(1, host.CONFIRM_LOW_MS + 1):
            self.setUp()
            self.first_ten()
            self.assertFalse(self.sample(high=False).bus_ready)
            for _ in range(duration - 1):
                self.assertFalse(self.sample(high=False, dt=1).bus_ready)
            self.assertEqual(self.sample(high=True, dt=1), host.Status())
            self.assertEqual(self.link.phase, host.Phase.OFF)
            for _ in range(100):
                self.assertEqual(self.sample(high=False, begin=True), host.Status())

    def test_no_auto_restart(self):
        for _ in range(100):
            self.assertEqual(self.sample(begin=True), host.Status())
        self.ready()
        self.assertEqual(self.sample(False, healthy=False), host.Status())
        for _ in range(100):
            self.assertEqual(self.sample(begin=True), host.Status())
        self.ready()

    def test_bad_return_or_loop(self):
        for high, dt in ((True, 4), (False, 4), (False, 15), (False, 0), (None, 4)):
            with self.subTest(high=high, dt=dt):
                self.setUp()
                self.ready()
                for _ in range(32):
                    value = self.sample(high=high, dt=dt)
                self.assertEqual(value, host.Status())
                self.assertEqual(self.link.phase, host.Phase.OFF)
        self.begin()
        for i in range(40):
            self.assertFalse(self.sample(high=i // 5 % 2 == 1).bus_ready)  # HB on RDY
        self.assertEqual(self.link.phase, host.Phase.OFF)

    def test_low_on_entry_and_missing_return(self):
        for _ in range(80):
            self.sample(high=False)
        self.assertEqual(self.sample(high=False, begin=True), host.Status())
        self.begin()
        for _ in range(host.START_LIMIT_MS // 4):
            self.assertFalse(self.sample().bus_ready)
        self.assertEqual(self.link.phase, host.Phase.OFF)

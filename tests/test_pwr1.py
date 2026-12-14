"""PWR1 integration checks without instruments, GPIO or a connected motor."""

import shutil
import subprocess
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from electronics.PWR1.firmware import host
from tokoguma.onboard import power, pwr1, wiring
from tools import export_pwr1 as fab


class BoardTests(unittest.TestCase):
    def test_native_stack_bom_and_pins(self):
        fab.check_board(fab.SOURCE)
        parts = fab.read_bom(fab.SOURCE / "bom.csv")
        fab.check_pins(pwr1.LAYOUT)
        self.assertEqual(Counter(p["type"] for p in parts.values()),
                         {"SMD": 128, "THT": 18, "WIRE": 6, "NPTH": 6})
        for ref, mpn in [
            ("F1 F2 F3 F4", "0885005.DR"), ("F5 F7", "0885002.DR"), ("F6", "0885001.DR"),
            ("C11 C12 C13 C14", "EKZN800ELL152MMP1S"), ("RT1", "NT08104F3435B1F"),
            ("K1 K2 K3", "AHEV2291"), ("U6", "STWD100NXWY3F"), ("U9", "ATMEGA328P-AU"),
            ("U10 U12", "LTV-817-C"), ("U11", "TLV1701AIDBVR"),
            ("R53 R54 R55 R56", "CRCW25121R80FKEGHP"), ("Q6", "IRF5210STRLPBF"),
        ]:
            self.assertEqual({parts[r]["mpn"] for r in ref.split()}, {mpn})
        self.assertEqual(parts["C11"]["value"], f"{1000 * power.CAP_MF:g}u 80V")
        self.assertEqual((power.MIN_MF, power.MAX_MF), (1.2, 1.8))
        self.assertEqual(parts["RT1"]["value"], "10k B3435")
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
            for before, after in (("K1 K2 K3,3", "K1 K2 K3,2"), ("U10 U12", "U10 U10")):
                target.write_text(data.replace(before, after))
                with self.assertRaises(ValueError):
                    fab.read_bom(target)
        for ref in ("U1", "U5", "U8", "U11", "U12", "Q6", "F4", "K3", "J10", "R24", "C31", "RT1"):
            p = pwr1.LAYOUT[ref]
            broken = replace(p, nets=("short", *p.nets[1:]))
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                fab.check_pins(dict(pwr1.LAYOUT, **{ref: broken}))

    def test_markings_follow_bom_on_both_faces(self):
        original = (fab.SOURCE / fab.PCB).read_text()
        parts = fab.read_bom(fab.SOURCE / "bom.csv")
        for ref, old, new in (
            ("C11", 'gr_text "80V"', 'gr_text "100V"'),
            ("F2", 'gr_text "F2  5A"', 'gr_text "F2  7A"'),
            ("F7", 'gr_text "F7    /    2A"', 'gr_text "F7    /    1A"'),
        ):
            with self.subTest(ref=ref), self.assertRaisesRegex(ValueError, "silkscreen " + ref):
                fab.check_markings(original.replace(old, new, 1), parts)

    def test_every_terminal_used_exactly_once(self):
        terms = list(wiring.terminations())
        self.assertEqual(len(terms), 128)
        seen = Counter(t[k] for t in terms for k in ("source", "dest"))
        self.assertEqual(
            Counter({k: v for k, v in seen.items() if k.startswith("J")}),
            Counter(f"J{n}.{i}" for n in range(1, 11)
                    for i, net in pwr1.LAYOUT[f"J{n}"].pins().items() if net != "NC")
        )
        self.assertEqual({k: v for k, v in seen.items() if k.startswith("Pi.") and v > 1}, {})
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
            self.assertAlmostEqual(r["U5_over_A"], 10 * r["VCC_V"] / 2.74)
            self.assertEqual(r["U11_veto_delta_V"], r["VCC_V"])
        steps = list(power.contact_step())
        self.assertEqual(len(steps), 36)
        for r in steps:
            ohm = r["loop_mohm"] / 1000
            self.assertAlmostEqual(r["loss_J"], r["I2t_A2s"] * ohm)
            self.assertAlmostEqual(r["peak_A"] * ohm, r["delta_V"])
        nominal = next(r for r in steps if r["delta_V"] == power.CLOSE_DELTA
                       and r["loop_mohm"] == 20 and r["total_mf"] == 12)
        self.assertGreater(nominal["peak_A"], 25)

    def test_voltage_and_time_windows(self):
        rows = list(power.precharge())
        self.assertEqual(len(rows), 168)
        for row in rows:
            if row["K2_request_ms"] is None:
                self.assertIn(row["status"], ("TIMEOUT", "NO_CONVERGENCE"))
            else:
                self.assertLess(row["K2_request_ms"], power.CLOSE_TIMEOUT_MS)
                self.assertLessEqual(row["delta_at_end_V"], power.CLOSE_DELTA)
                self.assertEqual(row["K3_request_ms"] - row["K2_request_ms"], 60)
            if not row["assist_fitted"]:
                self.assertEqual(row["F7_A2s"], 0)
        high = {(r["idle_A"], r["assist_fitted"]): r["K2_request_ms"] for r in rows
                if r["total_mf"] == 12 and r["W11_ohm"] > 4.7}
        self.assertLess(high[0.5, True], 300)
        self.assertIsNone(high[0.5, False])
        self.assertIsNone(high[0.75, True])
        slow = max(power.residual(), key=lambda r: r["to_reset_s"])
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
            for failure in ("stop", "heartbeat", "return", "authority"):
                with self.subTest(failure=failure), subprocess.Popen(
                    [str(Path(folder) / "test"), "--exchange"],
                    text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=1,
                ) as sim:
                    self.run_exchange(sim, failure)
                    sim.stdin.close()
                    self.assertEqual(sim.wait(timeout=3), 0)

    def run_exchange(self, sim, failure):
        link = host.Link()
        ready_n, relays, boost = True, 0, 0
        sequence = [0]
        # A held begin signal must never be interpreted as a fresh request.
        fault_at = 13000
        drop_ms = {"stop": 0, "heartbeat": 60, "authority": 60, "return": 280}[failure]
        for ms in range(0, 24500, 4):
            fault = failure if ms >= fault_at else ""
            status = link.update(ms, begin=ms >= 300, healthy=ms != fault_at or fault != "authority",
                                 ready_n=ready_n or fault == "return")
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
            sim.stdin.write(f"{int(hb)} {int(reset)} {int(start)} {int(closed)} {mid} {bus}\n")
            relays, boost, high = map(int, sim.stdout.readline().split())
            ready_n = bool(high)
            if sequence[-1] != relays:
                sequence.append(relays)
            if ms < 12100:
                self.assertFalse(status.bus_ready)
            if 12700 <= ms < fault_at:
                self.assertTrue(status.bus_ready)
                self.assertEqual(relays, 3)
            if ms >= fault_at + drop_ms:
                self.assertEqual((relays, boost, ready_n), (0, 0, True))
            if ms >= fault_at + 300:
                self.assertEqual(status, host.Status())
        self.assertEqual(sequence, [0, 1, 5, 7, 3, 0])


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

    def ready(self):
        self.begin()
        for t in range(81):
            value = self.sample(high=t // 20 % 2 == 1)
            self.assertEqual(value.bus_ready, t == 80)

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

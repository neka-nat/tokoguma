"""Small regressions for the installed robot. Full sweeps are run by the CLI."""

import json
import math
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from build123d import Pos, import_step

from tokoguma import assembly as a
from tokoguma import build, cad_audit, clash, files, fixture, leg, motion
from tokoguma.geom import box, group
from tokoguma.params import P
from tokoguma.onboard import (
    assembly,
    battery,
    bill,
    cassette,
    chassis,
    clearance,
    loads,
    pd,
    pdb1,
    power,
    pwr1,
    radiator,
    verify,
    wiring,
)
from tokoguma.onboard import audit as installed_audit


class InstalledTests(unittest.TestCase):
    def test_assembly_export_does_not_multiply_shared_children(self):
        item = group("module", [box(0, 1, 0, 1, 0, 1), box(1, 2, 0, 1, 0, 1)])
        duplicate = group("four", [Pos(i * 10, 0, 0) * item for i in range(4)])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            files.save_assembly(path, "array", duplicate)
            model = import_step(path / "array.step")
            self.assertEqual(len(model.solids()), 8)
            data = cad_audit._glb(path / "array.glb")
            self.assertEqual(sum("mesh" in n for n in data["nodes"]), 8)

    def test_one_installed_robot(self):
        parts = {tag: n for tag, _, n, _ in bill.purchases()}
        self.assertEqual(parts["motor"], 12)
        self.assertEqual(parts["branch"], 4)
        self.assertEqual((parts["W11"], parts["RD"], parts["TS"]), (1, 4, 5))
        self.assertEqual(parts["PWR1"], 1)
        self.assertEqual(parts["pwr_post"], 6)
        self.assertFalse(set(parts) & {"PB", "AUX12", "FCTRL", "K1", "monitor", "W15"})
        self.assertEqual(parts["pack"], 1)
        self.assertEqual(parts["belt"], 2)
        self.assertEqual((parts["deck_fix"], parts["deck_fix_short"]), (3, 1))
        self.assertEqual((parts["imu_mount"], parts["pi_mount"], parts["PD1"]), (4, 4, 1))
        self.assertEqual(parts["PDB1"], 1)
        self.assertFalse(set(parts) & {"A01", "Dx", "dx_post", "ctrl_post", "tap"})
        self.assertEqual(len(parts), len(list(bill.purchases())))
        self.assertFalse(set(parts) & {"J01_fix", "tether", "Pi_supply", "base_rig", "cover"})
        self.assertEqual(len(radiator.CENTRES), 5)

    def test_published_lists_match_design(self):
        directory = Path(__file__).resolve().parents[1] / "docs/main"
        parts, ledger, wires = installed_audit.check_bom(directory)
        self.assertEqual((len(parts), len(ledger), len(wires)), (18, 74, 52))
        self.assertEqual({r["route"] for r in wires if r["route"].startswith("TS_")},
                         {"TS_A", "TS_B", "TS_C", "TS_D", "TS_E", "TS_F"})
        qty = Counter()
        for row in parts:
            qty[row["process"]] += int(row["qty"])
        self.assertEqual(qty, {"print": 20, "cut": 27})
        self.assertEqual(sum(int(r["qty"]) for r in parts if r["name"] in ("M01", "M02", "M03")), 16)
        self.assertEqual(next(r["from"] for r in wires if r["route"] == "W12"), "PWR1 J7")

    def test_missing_or_altered_wiring(self):
        stock = list(wiring.stock())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wire_stock.csv"
            for bad in (
                stock[:-1],
                stock[:-1] + stock[:1],
                [dict(stock[0], stock_mm=1), *stock[1:]],
                [dict(stock[0], min_mm=math.nan), *stock[1:]],
            ):
                files.write_csv(path, bad)
                with self.assertRaises(ValueError):
                    installed_audit.check_table(path, stock, "route")

    def test_rear_legs_use_opposite_yokes_but_same_side_shanks(self):
        for unit, yoke, shank in (("FL", "L", "L"), ("FR", "R", "R"), ("RL", "R", "L"), ("RR", "L", "R")):
            self.assertEqual(installed_audit.fabrication_id(unit, "yoke_in"), f"yoke_in_{yoke}")
            self.assertEqual(installed_audit.fabrication_id(unit, "shank"), f"shank_{shank}")
        self.assertEqual(installed_audit.fabrication_id("frame", "rear_1_HAA_shoe"), "M01")
        self.assertEqual(installed_audit.fabrication_id("RL", "HFE_shoe"), "M01")

    def test_incomplete_build_or_audit_never_reuses_a_previous_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            report = out / "audit.json"
            for task in (build, installed_audit.audit):
                with self.subTest(task=task.__name__):
                    report.write_text('{"status":"FILES_CHECKED"}')
                    # An older, complete-looking purchase ledger with one wrong quantity.
                    rows = list(bill.purchase_rows())
                    next(row for row in rows if row["id"] == "join_fix")["qty"] = 3
                    files.write_csv(out / "bom/purchases.csv", rows)
                    with (
                        patch("tokoguma.onboard.export.build_cad", side_effect=ValueError("interrupted")),
                        self.assertRaisesRegex(ValueError, "interrupted|join_fix"),
                    ):
                        task(out)
                    self.assertEqual(
                        json.loads(report.read_text()), {"status": "INCOMPLETE", "hardware": "UNTESTED"}
                    )

    def test_control_footprints_and_frame_match_pdb1(self):
        model = pdb1.model()
        board = model.location * model.children[0]
        self.assertAlmostEqual(board.bounding_box().min.Z, pdb1.BOTTOM)
        self.assertTrue(board.is_valid)
        self.assertEqual(pdb1.CTRL_BOSSES, ((3.1, 10.48),))
        self.assertEqual([p[1] for p in pdb1.CTRL_THT["J1"]], [8.98, 5.02])
        self.assertEqual(pdb1.CTRL_DRILL, {"U1": 1.3, "J1": 1.7})
        self.assertEqual(pdb1.PASSAGES, ((-21, -44), (10, -39)))
        self.assertEqual(pdb1.CTRL_SMD["J2"], (47, 21, 0, "WAGO2060"))
        for x, y in (*pdb1.PASSAGES, *(pdb1.control(*p) for p in pdb1.CTRL_THT["U1"])):
            self.assertFalse(board.is_inside((x, y, pdb1.BOTTOM + 0.8)))
        for x in (18, 22):
            for y in (-1.75, -11):
                self.assertTrue(board.is_inside((x, y, pdb1.BOTTOM + 0.8)))
        self.assertTrue(board.is_inside((10, -47, pdb1.BOTTOM + 0.8)))
        for point in pdb1.CTRL_BOSSES + pdb1.CTRL_TESTS:
            x, y = pdb1.control(*point)
            self.assertFalse(board.is_inside((x, y, pdb1.BOTTOM + 0.8)))
            self.assertTrue(board.is_inside((x + 1, y, pdb1.BOTTOM + 0.8)))
        self.assertEqual(pdb1.control(*pdb1.CTRL_THT["J1"][0]), (-20.5, 5.02))
        self.assertEqual(set(chassis.middle()), {"PDB1", "XT1_M", "XT2_M", "XT3_M", "XT4_M"})
        self.assertEqual(len(list(pdb1.bores())), 81)
        self.assertEqual(pdb1.CTRL_TESTS[4:], ((37.3, 35), (18.3, 22.5)))
        items = {child.label: model.location * child for child in model.children}
        j2 = items["J2"].bounding_box()
        self.assertEqual(tuple(round(n, 3) for n in j2.size), (8, 13.2, 4.5))
        self.assertAlmostEqual(j2.max.Z, 64.1)
        for n in range(1, 5):
            plus, minus, _ = pdb1.reservoir(n)
            self.assertEqual(abs(plus[0]) - abs(minus[0]), 7.5)
            for x, y in (plus, minus):
                self.assertFalse(board.is_inside((x, y, pdb1.BOTTOM + 0.8)))
            vent = items[f"C{n}06_vent"].bounding_box()
            self.assertAlmostEqual(radiator.SPREADER - vent.max.Z, 5)
        self.assertAlmostEqual(radiator.LID_Z, 140.6)
        self.assertAlmostEqual(radiator.LID_Z + 23 - cassette.RUNNER_Z, 279.6)
        hot = assembly.units()["radiator"]
        for i, load in enumerate(("RD1", "RD2", "RD3", "RD4", "W11"), 1):
            self.assertEqual(radiator.THERMAL[f"TS{i}"], radiator.CENTRES[load])
            self.assertAlmostEqual(hot[f"TS{i}"].bounding_box().max.Z, radiator.SPREADER)
        self.assertEqual(set(chassis.COVER), set(pdb1.MOUNTS))
        pads = [p for k, p in assembly.units()["frame"].items() if k.startswith("pdb_insert")]
        self.assertEqual(len(pads), 4)
        for x, y in chassis.COVER:
            self.assertFalse(any(p.is_inside((x + 1.15, y, 55)) for p in pads))
            self.assertEqual(sum(p.is_inside((x + 1.5, y, 55)) for p in pads), 1)

    def test_pwr1_relay_bores_and_retained_mounts(self):
        unit = assembly.units()["power"]
        pcb = unit["PWR1"]
        board = pcb.children[0].moved(pcb.location)
        self.assertEqual(board.label, "PWR1_FR4")
        self.assertAlmostEqual(board.bounding_box().min.Z, -40)
        self.assertAlmostEqual(board.bounding_box().max.Z, -38)
        holes = list(pwr1.bores())
        self.assertEqual(len(holes), 102)
        self.assertEqual([pin for ref, pin, *_ in holes if ref == "J9"], list(range(1, 8)))
        for ref in ("K1", "K2", "K3"):
            points = {(x, y) for key, _, x, y, d in holes if key == ref and d == 2.1}
            self.assertEqual(len(points), 10)
            for x, y in points:
                self.assertFalse(board.is_inside((x, y, -39)))
        for j, (x, y) in enumerate(pwr1.MOUNTS):
            self.assertIn(f"pwr_post{j}", unit)
            self.assertFalse(board.is_inside((x, y, -39)))
        self.assertAlmostEqual(pcb.bounding_box().min.Z + 46, 1, places=4)
        self.assertAlmostEqual(loads.component("PWR1", pcb)[0].kg, 0.567)

    def test_a1_mini_including_coupons_and_both_diagonals(self):
        prints = {p.name: p for p in assembly.parts() + fixture.parts() if p.bed is not None}
        self.assertEqual(len(prints), 13)
        self.assertEqual({k for k in prints if k.startswith("J")}, {"J03", "J04", "J05", "J06"})
        for name, part in prints.items():
            with self.subTest(name=name):
                shape = part.print_shape()
                bounds = shape.bounding_box()
                files.check_bed(name, bounds.size)
                self.assertAlmostEqual(bounds.min.Z, 0, places=5)
                self.assertLessEqual(max(bounds.size.X, bounds.size.Y), 172.00001)
                self.assertLessEqual(bounds.size.Z, 180)
                self.assertTrue(shape.is_valid)
                self.assertEqual(len(shape.solids()), 1)
                if name.startswith("shank_"):
                    self.assertAlmostEqual(bounds.size.X, 168.965, delta=0.01)
                    self.assertAlmostEqual(bounds.size.Y, 168.965, delta=0.01)
                    self.assertAlmostEqual(bounds.size.Z, 29)
        for size in ((179, 158, 29), (135, 219, 27), (100, 100, 181)):
            with self.assertRaises(ValueError):
                files.check_bed("too large", size)

    def test_shell_clears_folded_rear_shanks_and_board(self):
        frame = assembly.units()["frame"]
        shell = {k: v for k, v in frame.items() if k.endswith(("_body", "_rail"))}
        top = shell["front_body"].bounding_box().max.Z
        self.assertAlmostEqual(top, 86.0)
        self.assertAlmostEqual(radiator.SPREADER - top, 5.6)
        self.assertEqual(clash.clashes(clash.envelopes(shell), clash.envelopes(chassis.columns())), [])
        for dz in (0, 5, 27):
            pcb = Pos(0, 0, dz) * pdb1.model()
            self.assertEqual(clash.clashes(clash.envelopes(shell), clash.envelopes({"PDB1": pcb})), [])
        for name in ("RL", "RR"):
            for q, hit in (
                ((10, -50, 65), "rear_body"),
                ((10, -50, 80), "front_body"),
                ((-10, -25, 65), "rear_body"),
                ((-10, -26, 71), "rear_body"),
                ((-10, -30, 76), "rear_body"),
                ((-10, -45, 105), "front_body"),
                ((-10, -50, 113), "front_body"),
                ((-10, -50, 110), "front_body"),
            ):
                part = leg.placed(name, *q)["shank"]
                self.assertGreater(part.distance_to(shell[hit]), 2.4, (name, q))

    def test_lower_panel_clears_shank_over_roll_interval(self):
        shell = assembly.units()["frame"]["front_body"]
        panel = shell & box(0, 126, 48, 90, -46, -33)
        self.assertAlmostEqual(panel.bounding_box().min.Z, P.body.z_floor)
        limits = clearance.lower_panel_limits(panel)
        self.assertAlmostEqual(min(limits.values()), 2.505932, places=5)
        skirt = box(1, 117, 77.5, 80.5, P.body.z_bot, P.body.z_floor)
        self.assertLess(clearance.lower_panel_limits(panel + skirt)["inward_tip"], 2)

    def test_cassette_clearances_and_joint(self):
        pack = clash.envelopes(cassette.moving() | cassette.fixed())
        self.assertEqual(clash.clashes(pack), [])
        pan = cassette.battery_tray()
        self.assertEqual(tuple(round(d, 4) for d in pan.bounding_box().size), (166, 135, 50.25))
        self.assertAlmostEqual(pan.bounding_box().min.Z, -116)
        self.assertEqual(set(cassette.fixed()), {"dock"})
        self.assertAlmostEqual(pan.distance_to(pack["liner"].model), 0)
        self.assertAlmostEqual(loads.component("battery_tray", pan)[0].kg, 0.805 * pan.volume / 1e6)
        for j, x in enumerate(cassette.BELTS, 1):
            strap = pack[f"belt{j}"].model
            self.assertEqual(tuple(strap.bounding_box().size), (18, 125, 63))
            self.assertAlmostEqual(pan.distance_to(strap), 0)
            self.assertFalse(pan.is_inside((x, 0, -115)))
            self.assertTrue(pan.is_inside((x + 12, 0, -115)))
        # Check the axle and rear shank at high flexion.
        for name, theta, gamma in (("FL", 50, 65), ("RL", -25, 80), ("RL", 0, 65)):
            limb = clash.envelopes(leg.placed(name, -10, theta, gamma))
            self.assertEqual(clash.clashes(limb, pack), [])
        for x in cassette.BELTS:
            self.assertTrue(pan.is_inside((x, 0, -113.9)))
            self.assertFalse(pan.is_inside((x, 62, -112)))
        self.assertGreater(min(r["lower_mm"] for r in clearance.projection_limits()), 1.0)

    def test_harness_and_sweep(self):
        rows = list(wiring.stock())
        self.assertEqual(len(rows), 52)
        self.assertTrue(all(r["stock_mm"] >= r["max_mm"] + r["extra_mm"] for r in rows))
        self.assertNotIn("W13_PD", {r["route"] for r in rows})
        for name in a.LEGS:
            row = next(r for r in rows if r["route"] == "W1_" + name)
            self.assertGreater(row["max_mm"], row["min_mm"])
        self.assertEqual(len(list(loads.poses())), 29)
        for label, pose in list(loads.poses())[5:]:
            for name in a.LEGS:
                q = pose.leg(name)
                self.assertTrue(motion.GAMMA[0] <= q[2] <= motion.GAMMA[1])
                if name != label[:2]:
                    self.assertAlmostEqual(motion.foot(name, q)[2], -assembly.HEIGHT)

    def test_discharge_island_overload_and_units(self):
        rows = {row["case"]: row for row, _ in power.regen(12)}
        self.assertAlmostEqual(rows["PDB1_concentrated"]["return_j"], 11.772)
        self.assertEqual(rows["PDB1_400W_10ms"]["status"], "MODEL_ONLY")
        self.assertEqual(rows["PDB1_quarter"]["return_j"], rows["PDB1_concentrated"]["return_j"] / 4)
        self.assertEqual(rows["PDB1_concentrated"]["status"], "MODEL_ONLY")
        self.assertEqual(rows["PDB1_400W_250us"]["status"], "MODEL_ONLY")
        self.assertEqual(rows["open_no_shunt"]["status"], "STOP_60V")
        for key in ("local_cap_open", "PDB1_overload"):
            self.assertEqual(rows[key]["status"], "STOP_60V")
        self.assertEqual(rows["PDB1_lag"]["status"], "MODEL_ONLY")
        self.assertEqual(rows["PDB1_lag_derated"]["status"], "MODEL_ONLY")
        for invalid in (-1, 0, math.nan):
            with self.assertRaises(ValueError):
                power.pulse_j(invalid)

    def test_loaded_supply_and_drop(self):
        row = next(r for r in power.sag() if (r["ocv_V"], r["source_ohm"], r["drive_W"]) == (30, 0.2, 400))
        self.assertLess(row["loaded_V"], power.LOW_V)
        self.assertIn("OVER_16A", row["status"])
        self.assertAlmostEqual(row["loaded_V"] * row["input_A"], 400 + 34 / 0.88 + 0.5 + 10 / 0.82 + power.PDB_IDLE_W + power.BLEED_W + battery.IDLE_W)
        for r in power.supply():
            if not r["within_16A"]:
                self.assertIsNone(r["minutes_80pct_Wh"])
        for point in pd.input_path(300):
            self.assertLess(point["F5_A"], 0.75 * 3.15)
            self.assertGreater(point["U1_input_V"], 18)
            if point["U1_W"] == 34:
                self.assertLess(point["input_W"], power.CTRL_IN_W)

    def test_w13_to_pd_board(self):
        feed = next(r for r in wiring.fixed() if r.name == "W13")
        self.assertEqual(feed.points[5:7], [(10, -39, 60), (10, -39, 52)])
        stock = next(r for r in wiring.stock() if r["route"] == "W13")
        self.assertEqual((stock["stock_mm"], stock["extra_mm"]), (150, 45))
        pins = list(wiring.w13_lengths())
        self.assertEqual([p["PD1_KF301"] for p in pins], ["+", "-"])
        self.assertEqual([round(p["with_extra_mm"], 2) for p in pins], [138.61, 138.61])
        self.assertAlmostEqual(min(p["reference_margin_mm"] for p in pins), 6.3871602, places=6)
        with patch.object(pdb1, "PASSAGES", ((-21, -44), (21, -44))):
            with self.assertRaisesRegex(ValueError, "W13"):
                list(wiring.stock())
        pd_lines = [r for r in wiring.terminations() if r["route"] == "W13"]
        self.assertEqual([(r["source"], r["dest"]) for r in pd_lines],
                         [("PDB1.J2.1", "PD1.+"), ("PDB1.J2.2", "PD1.-")])
        gpio = [pin for row in wiring.terminations() for pin in (row["source"], row["dest"])
                if pin.startswith("Pi.") and pin != "Pi.A"]
        self.assertCountEqual(gpio, [f"Pi.{n}" for n in (1, 3, 5, 14, 16, 17, 18, 25)])

    def test_shared_pi_socket_and_bundle_clearance(self):
        parts = assembly.components()
        plug = parts["Pi_socket"]
        self.assertAlmostEqual(plug.bounding_box().max.Z, 50.98)
        self.assertAlmostEqual(plug.distance_to(parts["Pi"]), 0)
        for name, part in parts.items():
            if name.startswith("Pi_stand"):
                self.assertGreater(plug.distance_to(part), 1)
        bundles = [r for r in wiring.fixed() if r.name in {"W13", "W17_IMU", "W19", "TS_C"}]
        self.assertEqual(len(bundles), 4)
        obstacles = clash.envelopes({k: parts[k] for k in ("Pi_socket", "Pi", "PD1", "PDB1")})
        gap, first, second = verify.cable_gap(bundles, obstacles)
        self.assertGreaterEqual(gap, 1, (first, second))

    def test_main_datum_and_captive_screens(self):
        self.assertEqual(a.Pose.stand(), a.Pose.stand(assembly.HEIGHT))
        self.assertEqual(a.stand_pose(), a.stand_pose(assembly.HEIGHT))
        partial = a.Pose({"FL": (5, 25, 90)})
        self.assertEqual(partial.leg("FL"), (5, 25, 90))
        self.assertEqual(partial.leg("RR"), a.Pose.stand(assembly.HEIGHT).leg("RR"))
        self.assertEqual(partial.leg("RR", default_height=280.0), a.Pose.stand(280.0).leg("RR"))
        walls = dict(radiator.screens())
        self.assertEqual(len(walls), 4)
        surrounding = {"base": radiator.plate(), "cover": radiator.guard()}
        for shift in (0.0, 0.25, 0.5):
            moved = {k: Pos(0, 0, shift) * s for k, s in walls.items()}
            self.assertEqual(clash.clashes(clash.envelopes(moved | surrounding)), [])
        bad = Pos(0, 0, 0.7) * walls["screen_end0"]
        self.assertGreater(clash.common_volume(bad, surrounding["cover"]), 0)
        self.assertEqual(sum(p.qty for p in radiator.parts()), 6)

    def test_s4_panel_holes_stroke_and_w18(self):
        lid = radiator.guard()
        z = radiator.LID_Z
        self.assertAlmostEqual(lid.bounding_box().size.Z, 2)
        routes = {r.name: r for r in wiring.fixed()}
        ends = {(r["route"], r["wire"]): r for r in wiring.terminations()}
        for key, x, cap, pin, signal in (
            ("reset", -24, "AT407A", 2, "ARM_N"),
            ("start", 24, "AT407F", 3, "START_N"),
        ):
            self.assertEqual(radiator.BUTTONS[key], (x, 65))
            for y, radius in ((65, 3.25), (58.5, 1.1)):
                for sign in (-1, 1):
                    self.assertFalse(lid.is_inside((x, y + sign * (radius - 0.02), z + 1)))
                    self.assertTrue(lid.is_inside((x, y + sign * (radius + 0.02), z + 1)))
            switch = radiator.pushbutton(key)
            self.assertEqual(switch.label, "MBN15SS4G01")
            cap_box = next(c for c in switch.children if c.label == cap).bounding_box()
            self.assertAlmostEqual(cap_box.size.X, 10)
            self.assertAlmostEqual(cap_box.size.Z, 8)
            self.assertAlmostEqual(cap_box.min.Z - radiator.BUTTON_TRAVEL - (8.5 - 1.5 - 0.8), 0.5)
            self.assertAlmostEqual(clash.common_volume(lid, Pos(x, 65, z) * switch), 0)
            route = routes["W18_" + key]
            self.assertEqual(route.points[-1][:2], (x, 65))
            wire_top = max(p[2] for p in route.points) + route.diameter / 2
            self.assertGreater(z + switch.bounding_box().min.Z - wire_top, 3)
            self.assertEqual(ends["W18", pin]["dest"], f"SM3.{pin}")
            self.assertEqual(ends["W18", pin]["signal"], signal)
            self.assertEqual(ends[route.name, 1]["dest"], key.upper() + ".COM")
            self.assertEqual(ends[route.name, 1]["signal"], "GND")
            self.assertEqual(ends[route.name, 2]["source"], f"SM3.{pin}")
            self.assertEqual(ends[route.name, 2]["dest"], key.upper() + ".NO")
            self.assertEqual(ends[route.name, 2]["signal"], signal)

    def test_voltage_and_thermal_budgets(self):
        kg = loads.system(a.Pose.stand(assembly.HEIGHT)).kg
        cases = {(r["path"], r["cap_mf"], r["pulse_ms"]): r for r in power.discharge_budget(kg)}
        d = cases["PDB1", 1.2, 20]
        self.assertAlmostEqual(d["to_target_if_off_us"], 0.4896e6 / (kg * 9.81 * 0.1 / 0.020))
        self.assertEqual({k[0] for k in cases}, {"PDB1"})
        # The isolated 10 ms pulse has a smaller delay budget than the connected 20 ms case.
        self.assertAlmostEqual(d["power_margin_W"], 1375 - kg * 9.81 * 5, delta=0.02)
        self.assertLess(d["input_W"], d["max_input_at_250us_W"])
        pulses = {row["case"]: row for row, _ in power.regen(kg)}
        concentrated = pulses["PDB1_concentrated"]
        self.assertAlmostEqual(concentrated["input_w"], d["input_W"])
        self.assertAlmostEqual(concentrated["peak_v"], 47.30, delta=0.01)
        self.assertEqual(concentrated["status"], "MODEL_ONLY")
        self.assertEqual(pulses["XT_open_250us"]["status"], "MODEL_ONLY")
        self.assertEqual(pulses["XT_open_derated_250us"]["status"], "OVER_55V")
        self.assertEqual(pulses["PDB1_quarter"]["status"], "MODEL_ONLY")
        self.assertAlmostEqual(cases["PDB1", 1.2, 20]["trigger_to_target_J"], 0.4896)
        self.assertGreater(cases["PDB1", 1.2, 10]["power_margin_W"], 0)
        heat = list(power.thermal_budget(kg))
        for r in heat:
            self.assertAlmostEqual(
                r["average_W"] * r["case_to_air_max_K_per_W"] + r["local_air_C"], r["case_budget_C"]
            )
        self.assertEqual(len(heat), 15)

    def test_regen_table_rejects_stale_one_leg_result(self):
        kg = loads.system(a.Pose.stand(assembly.HEIGHT)).kg
        pulses = [r for r, _ in power.regen(kg)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "regen.csv"
            files.write_csv(path, pulses)
            installed_audit.check_table(path, pulses, "case")
            # The open-circuit row is unchanged. Only the concentrated
            # return has stale data, as after a mass update.
            stale = [dict(r, peak_v=54.65) if r["case"] == "PDB1_concentrated" else r for r in pulses]
            files.write_csv(path, stale)
            with self.assertRaisesRegex(ValueError, "PDB1_concentrated.*peak_v"):
                installed_audit.check_table(path, pulses, "case")

    def test_electrical_audit_detects_stale_precharge_and_thermal_data(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            plate = loads.component("spreader", radiator.plate())[0].kg
            kg = 12.47
            power.save(folder, kg)
            checks = installed_audit.check_calculations(folder, power.tables(kg, plate))
            self.assertEqual(set(checks), {p.name for p in folder.glob("*.csv")})
            self.assertTrue({"precharge.csv", "plate.csv", "drive.csv", "fuses.csv", "regen.csv"} <= checks.keys())
            with self.assertRaisesRegex(ValueError, "plate.csv"):
                installed_audit.check_calculations(folder, power.tables(kg, plate * 0.75))
            data = list(power.precharge())
            data[0]["K2_request_ms"] = 999
            files.write_csv(folder / "precharge.csv", data)
            with self.assertRaisesRegex(ValueError, "precharge.csv.*K2_request_ms"):
                installed_audit.check_calculations(folder, power.tables(kg, plate))

    def test_all_four_leg_mass_ledgers(self):
        from tokoguma.linkage import shank
        from tokoguma.statics import leg_budget, solid_volume

        # A nested compound after two mirrors used to read as zero on RL.
        nested = group("parent", [group("child", [box(0, 1, 0, 2, 0, 3)])])
        self.assertAlmostEqual(solid_volume(nested), 6)
        rows = leg_budget()[1]
        masses = {leg_id: {r["part"]: r["mass_g"] for r in rows if r["scope"] == leg_id} for leg_id in a.LEGS}
        for leg_id, parts in masses.items():
            self.assertEqual(parts.keys(), masses["FL"].keys())
            self.assertAlmostEqual(parts["shank"], shank().volume * 0.805 / 1000)
            for k, v in parts.items():
                self.assertGreater(v, 0)
                self.assertAlmostEqual(v, masses["FL"][k], msg=f"{leg_id} {k}")
            item = leg.placed(leg_id, *a.Pose.stand().leg(leg_id))["shank"]
            self.assertAlmostEqual(item.volume, shank().volume)

import math
import unittest

from build123d import Plane, Pos, mirror

from tokoguma import assembly as a
from tokoguma import body, clash, fixture, layout, leg, linkage, motion, statics
from tokoguma import interfaces as i
from tokoguma.geom import box, pol
from tokoguma.onboard import bill, loads, radiator
from tokoguma.params import P


class GeometryTests(unittest.TestCase):
    def test_guard_keyed_stop(self):
        guard = radiator.guard()
        x, y = radiator.STOP
        z = radiator.LID_Z + 1
        self.assertTrue(guard.is_valid)
        self.assertFalse(guard.is_inside((x, y, z)))
        self.assertFalse(guard.is_inside((x, y + 9.4, z)))
        self.assertTrue(guard.is_inside((x, y + 9.6, z)))
        self.assertTrue(guard.is_inside((x, y - 8.1, z)))

    def test_common_parts_can_be_turned_for_the_other_side(self):
        # Rotating by 180° around Z produces the Y mirror if X is symmetric.
        for part in (i.shoe(), i.crank(), i.thigh(), leg.yoke_out(), leg.spreader()):
            overlap = clash.common_volume(part, mirror(part, about=Plane.YZ))
            self.assertAlmostEqual(overlap / part.volume, 1, delta=1e-6)

    def test_clash_detector_and_bad_stack(self):
        cube = box(0, 1, 0, 1, 0, 1)
        for shift, expected in [(1, []), (0.98, [("a", "b", 0.02)])]:
            self.assertEqual(
                clash.clashes(clash.envelopes({"a": cube, "b": Pos(shift, 0, 0) * cube})), expected
            )
        with self.assertRaises(ValueError):
            body.mount(0, 0, 3, 10, 16, 3, 6, 6)

    def test_seat_alignment_and_key(self):
        for s in (1, -1):
            for points, reference in zip((i.SCREWS, i.PINS), layout.seat_pattern(), strict=True):
                for x, z in points:
                    centre = (i.haa_frame(s) * Pos(x, i.FACE, z)).position
                    self.assertLess(
                        min(math.dist(tuple(centre), (131, s * 48 + y, w)) for y, w in reference), 1e-6
                    )
        # Zero-friction, centred nominal fit. Flats should engage before the
        # retaining screw shanks contact the walls of their through holes.
        rotation = math.acos(20.5 / 23) - math.acos((20.5 + i.KEY_GAP) / 23)
        self.assertGreater(rotation, 0)
        self.assertLess(2 * 20 * math.sin(rotation / 2), (3.4 - 3) / 2)
        # The central void must remain enclosed between both printed skins.
        for y, solid in ((49, True), (57.5, False), (66, True)):
            self.assertEqual(i.thigh().is_inside((0, y, -95)), solid)

    def test_stack_and_fixture(self):
        lg = P.leg
        self.assertEqual(
            lg.y_cheek_out0 - (lg.y_cheek_in0 + lg.cheek_in_t),
            lg.fork_shim + 2 * lg.knee_bearing[2] + lg.knee_spacer + lg.fork_shim_out,
        )
        self.assertEqual([part.name for part in fixture.parts()], ["J02", "J03", "J04", "J05", "J06"])
        for x in (15, 195):
            self.assertFalse(fixture.rod_jig().is_inside((x, 16, 4)))
            self.assertTrue(fixture.rod_jig().is_inside((x + 3.1, 16, 4)))
        self.assertEqual(
            linkage.SEAT_Z - linkage.FOOT_SHIM - linkage.FOOT_HEIGHT + linkage.FOOT_RADIUS, -lg.l_shank
        )

    def test_thigh_coupon_and_internal_roof_match(self):
        coupon = next(p.model for p in fixture.parts() if p.name == "J04")
        for part in (i.thigh(), coupon):
            for y, half_width in [(52.6, 1.6), (54.5, 3.5), (56.5, 5.5), (62.4, 5.5)]:
                for s in (-1, 1):
                    self.assertFalse(part.is_inside((s * (half_width - 0.05), y, -95)))
                    self.assertTrue(part.is_inside((s * (half_width + 0.05), y, -95)))

    def test_flat_yoke_has_continuous_m04_shim_under_bridge(self):
        yoke, plate = leg.yoke_out(), leg.spreader()
        y = P.leg.y_mout_flange
        self.assertAlmostEqual(yoke.bounding_box().max.Y, y - 1)
        self.assertAlmostEqual(plate.bounding_box().min.Y, y - 1)
        self.assertAlmostEqual(plate.bounding_box().max.Y, y)
        self.assertEqual(clash.common_volume(plate, yoke), 0)
        for angle in P.leg.bridge_bolt_angles:
            x, z = pol(P.leg.bridge_bolt_r, angle)
            for part, layer in ((yoke, y - 1.1), (plate, y - 0.5)):
                self.assertFalse(part.is_inside((x, layer, z)))
                for dx, dz in ((0, 2.75), (0, -2.75), (2.75, 0), (-2.75, 0)):
                    self.assertTrue(part.is_inside((x + dx, layer, z + dz)))

    def test_pin_bottoms_and_counterbore_web(self):
        face = P.leg.y_mout_flange - P.m.out_h
        self.assertGreater(P.m.out_pin_depth, i.PIN_LENGTH - i.PIN_PROJECTION)
        self.assertGreater(i.PIN_DEPTH, i.PIN_PROJECTION)
        self.assertAlmostEqual(i.KFE_STACK - i.PIN_DEPTH, 2.8)
        operations = list(i.machining())
        self.assertEqual(len(operations), 32)
        for hole in operations:
            if hole["feature"] == "dowel":
                self.assertAlmostEqual(hole["depth_mm"], i.PIN_DEPTH)
            if hole["feature"] == "head":
                self.assertAlmostEqual(hole["to_y_mm"], face - i.KFE_STACK)
                self.assertAlmostEqual(hole["depth_mm"], 3.3)
        for x, z in i.PINS:
            # Along the ray to the nearest screw the Ø4 and Ø9 bore
            # projections overlap. Only the uncut axial web separates them.
            a, b = min(i.SCREWS, key=lambda pt: math.dist((x, z), pt))
            k = 1.85 / math.dist((x, z), (a, b))
            u, v = x + k * (a - x), z + k * (b - z)
            for t, inside in [(5.3, False), (5.5, True), (6.3, True), (8.1, True), (8.3, False)]:
                self.assertEqual(i.crank().is_inside((u, face - t, v)), inside)
            self.assertFalse(i.shoe().is_inside((x, i.FACE + 5.3, z)))
            self.assertTrue(i.shoe().is_inside((x, i.FACE + 5.5, z)))
        coupon = fixture.coupon()
        for x, bottom in [(40, 56.5), (55, 59)]:
            self.assertFalse(coupon.is_inside((x, bottom - 0.1, -15)))
            self.assertTrue(coupon.is_inside((x, bottom + 0.1, -15)))

    def test_kfe_head_clearance_and_engagement(self):
        self.assertEqual(i.KFE_HEAD, (7.5, 2.75))
        self.assertAlmostEqual(i.KFE_LENGTH - i.KFE_STACK - P.f.washer_m4[1], 5.0)
        # Both heads and the thigh rotate about Y. The axial projections bound
        # the separation even between poses, with nominal washer and seat.
        gap = i.output_set(True).bounding_box().min.Y - i.thigh().bounding_box().max.Y
        self.assertAlmostEqual(gap, 1.25, places=5)
        row = next(r for r in bill.purchases() if r[0] == "M4_14")
        self.assertIn(f"SSS ボタンM4×{i.KFE_LENGTH}", row[1])
        self.assertEqual(row[2], 24)

    def test_crank_pin_must_precede_bridge(self):
        from tokoguma.geom import cyl_y

        parts = leg.local(*a.stand_pose(300))
        c = parts["crank_pin"].bounding_box().center()
        approach = cyl_y(10, -65, P.leg.y_rod - 4.5, c.X, c.Z)
        for key in ("M_HFE", "yoke_in"):
            self.assertGreater(clash.common_volume(approach, parts[key]), 100)
        self.assertEqual(clash.common_volume(approach, parts["yoke_out"]), 0)

    def test_rod_end_negative_control(self):
        safe = leg.local(0, 125)
        self.assertGreater(safe["rod"].distance_to(safe["thigh"]), 2)
        unsafe = leg.local(0, 135)
        self.assertGreater(clash.common_volume(unsafe["rod"], unsafe["thigh"]), 20)

    def test_deck_mounts(self):
        mounts = list(body.board_mounts())
        self.assertEqual(len(mounts), 12)
        for name, x, y, d in mounts:
            if name.startswith("Pi_"):
                for z in (11, 13.5):
                    self.assertFalse(body.deck().is_inside((x + 1.4, y, z)))
                    self.assertTrue(body.deck().is_inside((x + 2.3, y, z)))
                self.assertFalse(body.deck().is_inside((x + 2.3, y, 17)))
                continue
            self.assertTrue(body.deck().is_inside((x, y, 11)))  # blind pilot
            self.assertFalse(body.deck().is_inside((x, y, 17)))
            self.assertTrue(body.deck().is_inside((x + 2.3, y, 17)))
            self.assertTrue(body.deck().is_inside((x + d / 2 + 0.4, y, 11)))


class MotionTests(unittest.TestCase):
    def test_no_silent_clipping(self):
        for ht in (-100, 0, 100, 325, 360, 400):
            with self.assertRaises(ValueError):
                motion.solve(0, P.leg.y_leg, ht)
        for name in a.LEGS:
            for height in (270, 300, 310):
                for x in (-20, 20):
                    foot = motion.foot(name, motion.solve(x, P.leg.y_leg, height))
                    sx, sy = motion.signs(name)
                    self.assertLess(math.dist(foot, (sx * P.hip_x + x, sy * P.foot_y, -height)), 1e-6)

    def test_signed_margin(self):
        fr = motion.foot("FR", (0, *a.stand_pose(300)))
        rr = motion.foot("RR", (0, *a.stand_pose(300)))
        rl = motion.foot("RL", (0, *a.stand_pose(300)))
        for vertices in ((fr, rr, rl), (fr, rl, rr)):
            weights, inside = motion.triangle(vertices, (0, -20))
            self.assertAlmostEqual(sum(weights), 1)
            self.assertAlmostEqual(inside, 18.010, places=3)
            self.assertLess(motion.triangle(vertices, (0, 20))[1], 0)
        with self.assertRaises(ValueError):
            motion.triangle((fr, fr, rr), (0, 0))

    def test_force_balance_and_virtual_work(self):
        pose = motion.sample("FL", shift=30)
        mass, margin, forces = statics.tripod("FL", pose, system=loads.system(pose))
        self.assertGreater(margin, 20)
        self.assertAlmostEqual(sum(forces.values()), mass.kg * statics.G)
        for axis in (0, 1):
            moment = sum(force * motion.foot(name, pose.leg(name))[axis] for name, force in forces.items())
            self.assertAlmostEqual(moment, mass.xyz[axis] * statics.G * mass.kg)
        # At zero roll and x=0 the two *absolute* pitch lever arms have
        # equal magnitudes and opposite signs. Internal gravity cancels here.
        for name in a.LEGS:
            q = a.Pose.stand(300).leg(name)
            load = statics.torque(name, q, 40)
            empty = statics.torque(name, q, 0)
            haa, hfe, kfe = [x - y for x, y in zip(load, empty, strict=True)]
            self.assertAlmostEqual(abs(haa), 40 * 0.0575, places=5)
            self.assertAlmostEqual(hfe, -kfe, places=5)
            self.assertAlmostEqual(abs(kfe), 40 * math.sqrt(180**2 - 150**2) / 1000, places=5)
        margins = []
        for name in a.LEGS:
            pose = motion.sample(name, shift=0)
            margins.append(statics.tripod(name, pose, system=loads.system(pose))[1])
        self.assertLess(min(margins), 0)

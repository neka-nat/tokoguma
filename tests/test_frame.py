"""Installed 20 mm profiles, their fasteners and interfaces."""

import unittest
from collections import Counter, defaultdict
from pathlib import Path

from build123d import Plane, Pos, Rot, section
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps

from tokoguma import assembly as robot
from tokoguma import body, clash, fixture, parts_body
from tokoguma.onboard import (
    assembly,
    audit,
    bill,
    export,
    loads,
    profiles,
    verify,
    wiring,
)
from tokoguma.params import P

B = P.body


class FrameTests(unittest.TestCase):
    def test_one_continuous_profile_per_corner(self):
        rails = dict(profiles.rail_set())
        self.assertEqual(len(rails), 12)
        self.assertEqual(B.rail_code, "HFS5-2020-236-TPW")
        self.assertAlmostEqual(2 * B.bulkhead_t + B.rail_length, 252)
        self.assertEqual(set(B.rail_axes), {(y, z) for y in (-67.5, 67.5) for z in (-36, 43)})
        self.assertFalse(clash.clashes(clash.envelopes(rails)))
        for key, rail in rails.items():
            if not key.endswith("_rail"):
                continue
            self.assertEqual(len(rail.solids()), 1)
            self.assertEqual(tuple(round(v, 5) for v in rail.bounding_box().size), (236, 20, 20))
            self.assertAlmostEqual(loads.component(key, rail)[0].kg, 0.118)
        profile = profiles.extrusion()
        # The simplified installation section must still contain slots,
        # bearing lips, diagonal webs, a through bore and both M5 gauges.
        # Mid-span avoids the tapped ends. Compare both axes to the
        # catalogue, allowing 1% for the radii omitted from the webs.
        mid = section(profile, Plane.YZ)
        properties = GProp_GProps()
        BRepGProp.SurfaceProperties_s(mid.wrapped, properties)
        self.assertAlmostEqual(mid.area, 183, delta=1.83)
        for i in (2, 3):
            self.assertAlmostEqual(properties.MatrixOfInertia().Value(i, i), 7420, delta=74.2)
        for s in body.SIGNS:
            self.assertFalse(profile.is_inside((117 * s, 0, 2.45)))
            self.assertTrue(profile.is_inside((102 * s, 0, 2.45)))
            self.assertFalse(profile.is_inside((0, s * 2, 0)))
            for y, z, solid in [(0, 6, False), (4, 7.5, False), (4, 9, True), (6, 6, True)]:
                self.assertEqual(profile.is_inside((0, s * y, s * z)), solid)
                self.assertEqual(profile.is_inside((0, s * z, s * y)), solid)

    def test_end_bearing_faces_and_screw_depths(self):
        self.assertAlmostEqual(B.end_engagement, 11.2)
        self.assertAlmostEqual(B.tap_depth - B.end_engagement, 3.8)
        self.assertEqual(B.end_washer, (5.5, 12, 0.8))
        bulk = parts_body.body_half()
        for y, z in B.rail_axes:
            for x, radius in [(120, 2.8), (125, 6.3)]:
                self.assertFalse(bulk.is_inside((x, y, z + radius - 0.05)))
                self.assertTrue(bulk.is_inside((x, y, z + radius + 0.05)))
        for key, item in profiles.rail_set():
            if key.endswith("_rail"):
                self.assertAlmostEqual(item.distance_to(bulk), 0)
                continue
            bb = item.bounding_box()
            self.assertAlmostEqual(B.length / 2 - max(abs(bb.min.X), abs(bb.max.X)), 0.45)
            self.assertAlmostEqual(min(abs(bb.min.X), abs(bb.max.X)), B.x_in - B.end_engagement)
            if key.startswith("front"):
                self.assertAlmostEqual(item.distance_to(bulk), 0)

    def test_common_body_uses_two_copies_in_opposite_directions(self):
        frame = assembly.units()["frame"]
        half = parts_body.body_half()
        self.assertEqual(len(half.solids()), 1)
        self.assertAlmostEqual(half.volume / 1000, 321.91622, places=4)
        self.assertEqual(tuple(round(t, 4) for t in half.bounding_box().size), (135, 170.8, 151))
        pair = [frame[name] for name in ("front_body", "rear_body")]
        for installed, turn in zip(pair, [0, 180], strict=True):
            self.assertAlmostEqual(installed.volume, half.volume)
            self.assertAlmostEqual(
                clash.common_volume(installed, Rot(0, 0, turn) * half), half.volume, places=5
            )
        self.assertAlmostEqual(clash.common_volume(*pair), 0)
        self.assertAlmostEqual(pair[0].distance_to(pair[1]), 0)
        for s in body.SIGNS:
            # The guide is 5.1 mm wide. Each lap has one near and one far tab.
            for z, dz in ((53, 1), (-46, -1)):
                self.assertTrue(half.is_inside((16, s * 70.0, z - dz)))
                self.assertFalse(half.is_inside((16, s * 70.1, z - dz)))
                self.assertEqual(half.is_inside((5, s * 67.5, z + 1.5 * dz)), s == 1)
                self.assertEqual(half.is_inside((5, s * 67.5, z + 4.5 * dz)), s == -1)
                self.assertFalse(half.is_inside((0, s * 67.5, z + 1.5 * dz)))
        self.assertFalse(half.is_inside((0.34, 0, -48)))
        self.assertTrue(half.is_inside((0.36, 0, -48)))

    def test_frame_coupons_reproduce_the_actual_joint(self):
        first, second = fixture.frame_coupons()
        parent = next(p for p in assembly.parts() if p.name == "body_half")
        for sample in (first, second):
            self.assertEqual(sample.bed, parent.bed)
            self.assertTrue(sample.model.is_valid)
            self.assertEqual(len(sample.model.solids()), 1)
            size = sample.print_shape().bounding_box().size
            self.assertEqual(tuple(round(v, 4) for v in size), (111, 22.75, 34))
            self.assertAlmostEqual(
                clash.common_volume(sample.model, parent.model), sample.model.volume, places=5
            )
        installed = assembly.units()["frame"]
        trial = {"J05": first.model, "J06": Rot(0, 0, 180) * second.model}
        for name in ("left_upper_rail", "left_lower_rail", "clamp_67.5_53", "clamp_67.5_-46"):
            trial[name] = installed[name]
        self.assertFalse(clash.clashes(clash.envelopes(trial)))
        self.assertAlmostEqual(trial["J05"].distance_to(trial["J06"]), 0)
        # A reversed height offset on the outer tab must fail the mating check.
        self.assertGreater(clash.common_volume(trial["J05"], Pos(0, 0, -0.5) * trial["J06"]), 1)
        detail = export.trial_exploded(installed)
        self.assertEqual(len(detail.solids()), 10)
        self.assertFalse(clash.clashes(clash.envelopes(dict(enumerate(detail.children)))))

    def test_slot_nuts_and_stack(self):
        qty = {key: n for key, _, n, _ in bill.purchases()}
        self.assertEqual([qty[k] for k in ("hfs", "end_fix", "slot5", "join_fix")], [4, 8, 4, 4])
        self.assertEqual(sum(qty[k] for k in ("hub_mount", "pi_mount", "imu_mount", "deck_fix", "deck_fix_short", "pdb_insert")), 20)
        self.assertFalse(
            qty.keys() & {"slot4", "skin_fix", "floor_fix", "pad_fix", "pillar", "pan_fix", "drop"}
        )
        nut, washer, screw = profiles.clamp().children
        depth = -screw.bounding_box().min.Z
        self.assertAlmostEqual(profiles.SLOT_DEPTH - depth, 1.0, places=5)
        self.assertAlmostEqual(depth + nut.bounding_box().max.Z, 3.8, places=5)
        self.assertAlmostEqual(washer.bounding_box().min.Z, 6)
        self.assertAlmostEqual(washer.bounding_box().max.Z, 7)
        self.assertAlmostEqual(screw.bounding_box().max.Z, 9.75)
        slots = defaultdict(list)
        for item in bill.slot_plan():
            slots[item["rail"], item["slot"]].append(item["from_front_mm"])
            self.assertEqual(item["nut"], "HNTJ5-5")
            self.assertEqual(item["x_mm"], 0)
        self.assertEqual(len(slots), 4)
        for hand in ("left", "right"):
            self.assertEqual(slots[f"{hand}_upper_rail", "上面"], [118])
            self.assertEqual(slots[f"{hand}_lower_rail", "下面"], [118])

    def test_assembly_order_and_exploded_view(self):
        frame = export.frame_parts(assembly.units()["frame"])
        phases = Counter()
        lift = defaultdict(list)

        def record(phase, checkpoint, hits):
            self.assertFalse(hits, (phase, checkpoint, hits))
            phases[phase] += 1

        def gap(phase, checkpoint, nearest, minimum):
            self.assertGreaterEqual(nearest[0], minimum - 1e-6, (phase, checkpoint, nearest))
            lift[nearest[1]].append(nearest[0])

        verify.frame_fit(clash.envelopes(assembly.components()), record, gap)
        self.assertEqual(
            phases,
            {
                "slot_path": 4,
                "slide": 28,
                "join_driver": 4,
                "end_screw": 20,
                "end_driver": 8,
                "post_driver": 6,
                "belt_slot": 2,
                "tie_passage": 4,
            },
        )
        for part, expected in (("deck", 0.7), ("PWR1", 1.5)):
            self.assertAlmostEqual(min(lift[part]), expected, places=5)
        bare = export.skeleton_parts(frame)
        self.assertEqual(sum(k.endswith("_nut") for k in bare), 4)
        self.assertEqual(sum(k.endswith("_rail") for k in bare), 4)
        self.assertEqual(sum(len(p.solids()) for p in bare.values()), 8)
        self.assertFalse(clash.clashes(clash.envelopes(bare)))
        exploded = export.exploded_parts(frame)
        self.assertEqual(set(exploded), set(frame))
        self.assertNotEqual(frame["left_upper_rail"].color, exploded["left_upper_rail"].color)
        self.assertFalse(clash.clashes(clash.envelopes(exploded)))
        access = list(verify.tools(verify.tool_frame()))
        self.assertEqual(len(access), 4 * (4 + 6))
        for name, j, hits in access:
            self.assertFalse(hits, (name, j, hits))

    def test_relocated_harness_avoids_profiles(self):
        rails = {k: p for k, p in profiles.rail_set() if k.endswith("_rail")}
        cables = {r.name: r for r in wiring.routes(robot.Pose.stand())}
        for name in ("W1C_FR", "W1C_FL", "W16", "W18"):
            route = cables[name]
            self.assertTrue(route.model().is_valid)
            for rail in rails.values():
                self.assertGreater(rail.distance_to(route.axis()) - route.diameter / 2, 1.0, name)
        _, gap = verify.cable_gaps(cables.values(), clash.envelopes(rails))
        self.assertEqual(gap[1:], ("right_upper_rail", "W1C_FR"))
        self.assertAlmostEqual(gap[0], 1.75, places=5)

    def test_published_slot_plan_and_body_parts(self):
        docs = Path(__file__).resolve().parents[1] / "docs/main"
        audit.check_table(docs / "frame_slots.csv", bill.slot_plan(), "rail")
        made = {r["name"]: int(r["qty"]) for r in audit.rows(docs / "parts.csv")}
        self.assertEqual(
            {k: made[k] for k in ("body_half", "deck", "battery_tray")},
            {"body_half": 2, "deck": 1, "battery_tray": 1},
        )
        self.assertFalse(set(made) & {"bulkhead", "panel", "adapter", "floor", "pan", "pan_end"})

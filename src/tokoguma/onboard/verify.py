"""Collision, clearance, tool access and service checks."""

import json
from itertools import combinations, product
from math import dist, inf, isfinite

from build123d import Pos, Rot, Wire

from .. import assembly as a
from .. import body, interfaces, layout, leg, motion, parts_leg
from ..clash import Envelope, clashes, envelopes
from ..files import write_csv
from ..geom import box, cyl_x, cyl_y, cyl_z, pol
from ..params import P
from . import assembly, cassette, clearance, pdb1, profiles, pwr1, radiator
from .assembly import HEIGHT, components
from .export import frame_parts, on_deck
from .loads import poses
from .wiring import routes


def tool_frame():
    return {k: q for k, q in assembly.units()["frame"].items() if not on_deck(k)}


def _move(parts, translation):
    return envelopes({k: translation * s.model for k, s in parts.items()})


def _closest(left, right, initial=(inf, "", "")):
    """Use the current best Euclidean distance to cull separated boxes."""
    best = initial
    for k, piece in left.items():
        for j, other in right.items():
            if not piece.apart(other, best[0]):
                d = piece.model.distance_to(other.model)
                if not isfinite(d):
                    raise ArithmeticError(f"distance {k} to {j}")
                best = min(best, (d, k, j))
    return best


def frame_fit(chassis, record, gap):
    """Physical insertion order for the four single slot nuts and the two identical ends."""
    b = P.body
    rails = {k: v for k, v in chassis.items() if k.endswith("_rail")}
    nuts = {}
    for name, part in chassis.items():
        if not name.startswith("clamp_"):
            continue
        p = part.model.children[0].moved(part.model.location)
        if p.label != "HNTJ5-5" or abs(p.bounding_box().size.X - profiles.NUT_LENGTH) > 1e-5:
            raise ValueError("Unexpected slot nut")
        nuts[name] = Envelope.of(p)
    if len(nuts) != 4 or len(rails) != 4:
        raise ValueError("Expected four profiles and four slot nuts")
    gauge = profiles.slot_blank(b.rail_length + 16)
    for key, val in rails.items():
        sg = 1 if key.startswith("left") else -1
        up = "upper" in key
        nut = (
            Pos(0, sg * b.rail_y, 53 if up else -46)
            * Rot(0 if up else 180, 0, 0)
            * gauge
        )
        record("slot_path", key, clashes({key: val}, envelopes({"nut": nut})))
    joined = rails | nuts
    for tag, s in (("front", 1), ("rear", -1)):
        half = {tag: chassis[tag + "_body"]}
        for dx in [120, 95, 65, 45, 25, 18.5, 14, 10, 8, 6, 3, 1, 0.5, 0]:
            record(
                "slide", f"{tag}_{dx}", clashes(_move(half, Pos(dx * s, 0, 0)), joined)
            )
        joined.update(half)
    for z, s in ((53, 1), (-46, -1)):
        for y in (-67.5, 67.5):
            record(
                "join_driver",
                f"{y}_{z}",
                clashes(
                    envelopes({"driver": cyl_z(11, z + 6 * s, z + 135 * s, 0, y)}),
                    joined,
                ),
            )
    for label, s in (("front", 1), ("rear", -1)):
        bolts = {
            k: q
            for k, q in chassis.items()
            if k.startswith(label) and k.endswith("_end")
        }
        if len(bolts) != 4:
            raise ValueError("Expected four end fasteners per half")
        for dx in (0, 1, 2, 3, 4, 8, 10, 12, 16, 20):
            record(
                "end_screw",
                f"{s}_{dx}",
                clashes(_move(bolts, Pos(s * dx, 0, 0)), joined),
            )
        for y, z in P.body.rail_axes:
            record(
                "end_driver",
                f"{s}_{y}_{z}",
                clashes(
                    envelopes({"driver": cyl_x(10, 122 * s, 205 * s, y, z)}), joined
                ),
            )
    for j, (x, y) in enumerate(pwr1.MOUNTS):
        record(
            "post_driver",
            j,
            clashes(envelopes({"access": cyl_z(8, -88, -50.03, x, y)}), joined),
        )
    for x in cassette.BELTS:
        strap = box(x - 9, x + 9, -125, 125, -53.6, -52.1)
        record("belt_slot", x, clashes(envelopes({"webbing": strap}), joined))
    for x, s in body.DECK_PORTS:
        shape = cyl_y(3.05, 0, s * 17, 116.5 * (1 if x > 0 else -1), 20.5)
        record("tie_passage", f"{x}_{s}", clashes(envelopes({"gauge": shape}), joined))
    # The removable plates pass through the rail gap on the way out.
    for name, limit in (("deck", 0.6), ("PWR1", 1)):
        for dz in range(0, 141, 5):
            gap(
                "lift_" + name + "_rail",
                dz,
                _closest(_move({name: chassis[name]}, Pos(0, 0, dz)), rails),
                limit,
            )


def service(chassis, record, gap):
    """Disconnected harness, supported at the nominal height. No powered motion."""
    rest = chassis.copy()
    pose = a.Pose.stand(HEIGHT)
    for name in a.LEGS:
        rest.update(
            envelopes(
                {
                    name + "_" + k: v
                    for k, v in leg.placed(name, *pose.leg(name)).items()
                }
            )
        )

    def remove(keys):
        return {k: rest.pop(k) for k in list(keys)}

    # Finger/tool approach to the recessed output inhibit on the -Y side.
    x, y, z = cassette.CONTROL
    reach = envelopes({"approach": cyl_y(24, -165, y - 0.1, x, z)})
    record("pack_control", "stand", clashes(reach, rest))
    dock = remove(["dock"])
    for travel in range(0, 21, 2):
        record("disconnect", travel, clashes(_move(dock, Pos(0, travel, 0)), rest))
    rest.update(_move(dock, Pos(0, 20, 0)))
    # Support the pack before releasing the two straps. Feed loose ends out.
    remove(k for k in rest if k.startswith(("belt", "lock")))
    pack = remove(
        k for k in assembly.units()["cassette"] if not k.startswith(("belt", "lock"))
    )
    for drop in range(0, 121, 4):
        record("drop_cassette", drop, clashes(_move(pack, Pos(0, 0, -drop)), rest))

    # Release top screws, then lift the cover with its operator. Side panels
    # are captive while assembled; they release upwards through the slots.
    def retained(prefix, highest):
        names = [key for key in rest if key.startswith(prefix)]
        for key, piece in remove(names).items():
            low = [
                s
                for s in piece.model.solids()
                if s.bounding_box().max.Z <= highest + 0.001
            ]
            if not low:
                raise ValueError(f"Missing lower post {key}")
            rest.update(envelopes({key + "_" + str(i): s for i, s in enumerate(low)}))

    def lift(label, keys, heights):
        parts = remove(keys)
        if not parts:
            raise ValueError(label)
        for dz in heights:
            record(label, dz, clashes(_move(parts, Pos(0, 0, dz)), rest))

    steps = (0, 1, 2, 3, 4, *range(5, 56, 5))
    retained("guard_post", radiator.LID_Z)
    lift("lift_guard", ["guard", "estop", "reset", "start"], steps)
    lift("lift_screens", (k for k in rest if k.startswith("screen_")), steps)
    # Leave all four spacers in place while lifting the hot assembly.
    retained("stack", radiator.SPREADER)
    for j, (x, y) in enumerate(radiator.COVER):
        driver = cyl_z(7, radiator.HOT_Z + 0.05, 230, x, y)
        record("spreader_tool", j, clashes(envelopes({"driver": driver}), rest))
    lift(
        "lift_spreader",
        list(assembly.units()["radiator"])
        + [k for k in rest if k.startswith("guard_post")],
        steps,
    )
    # Remove one MF32 at a time from above, socket OD 10. Other
    # posts and insulating washers remain in place for the tool check.
    for j, (x, y) in enumerate(radiator.COVER):
        post = [
            k for k in rest if k.startswith(f"stack{j}_") and rest[k].high[2] > pdb1.TOP
        ]
        if len(post) != 1:
            raise ValueError(f"post {j}")
        remove(post)
        socket = cyl_z(10, pdb1.TOP + 0.1, 180, x, y)
        record("pdb_tool", j, clashes(envelopes({"socket": socket}), rest))
    # Mated XT30U gauges touch at Z=25. After releasing the retention bands,
    # each half must clear the frame in a straight upwards service corridor.
    for n, (x, y) in body.FEEDS.items():
        fixed = {k: v for k, v in rest.items() if k not in (f"XT{n}_M", f"XT{n}_F")}
        dx, dy = body.FEED_HALF_X, body.FEED_HALF_Y
        corridor = envelopes(
            {"plug": box(x - dx, x + dx, y - dy, y + dy, body.FEED_Z[0], 150)}
        )
        record("feed_slot", n, clashes(corridor, fixed))
        gap("feed_clearance", n, _closest(corridor, fixed), 1.0)
    lift("lift_pdb", assembly.units()["electronics"], steps)
    remove(k for k in rest if k.startswith("deck_fix_"))
    for x, s in body.DECK_PORTS:
        tool = cyl_y(6.0, s * 75.6, s * 140, x, body.DECK_Z)
        record("edge_bit", f"{x}_{s}", clashes(envelopes({"driver": tool}), rest))
    lift("lift_deck", (k for k in rest if on_deck(k)), range(0, 141, 5))
    retained("pwr_post", pwr1.BOTTOM)
    for j, (x, y) in enumerate(pwr1.MOUNTS):
        driver = cyl_z(7, pwr1.TOP + 0.05, 150, x, y)
        record("pwr_tool", j, clashes(envelopes({"driver": driver}), rest))
    lift("lift_lower", ["PWR1", *(f"XT{n}_F" for n in body.FEEDS)], range(0, 141, 5))
    frame_fit(chassis, record, gap)
    print("checked service paths", flush=True)

    belly = Envelope.of(clearance.enclosure())
    checks = {
        **pack,
        **dock,
    }
    for key, shape in checks.items():
        outside = shape.model - belly.model
        if not isfinite(outside.volume) or outside.volume > 1e-4:
            raise ValueError(f"{key} not contained by cassette gauge")
    lower = box(-150, 150, -150, 150, -240, -50)
    loom = clearance.enclosure(include_wires=True)
    for q in routes(pose):
        if q.name in ("W10_pack", "W10_in"):
            piece = q.model() & lower
            outside = piece - loom
            if not isfinite(outside.volume) or outside.volume > 1e-4:
                raise ValueError(f"{q.name} not contained by cable gauge")
    for row in clearance.projection_limits():
        gap(
            "cassette_bound",
            row["leg"],
            (row["lower_mm"], row["part"], row["zone"]),
            1.0,
        )
    # Evaluate the new end tapers, walls and clips piece by piece.
    for tag in ("front_body", "rear_body"):
        part = chassis[tag].model
        lower_part = part & box(-140, 140, -100, 100, -145, -50)
        if abs((lower_part - belly.model).volume) > 1e-4:
            raise ValueError("lower shell coverage")
        for j, (lo, hi, y) in enumerate(
            [
                (-50, -46, 79.1),
                (-46, -33, 80.5),
                (-33, -27, 81.85),
                (-27, -21, 83.2),
                (-21, 0, 84),
            ]
        ):
            segment = part & box(-140, 140, -100, 100, lo, hi)
            bb = segment.bounding_box()
            if max(abs(bb.min.Y), abs(bb.max.Y)) > y + 0.0001:
                raise ValueError((tag, lo, hi, bb, y))
            gauge = box(0, 126, 48, y, lo, hi)
            for zone, bound in clearance.lower_panel_limits(gauge).items():
                gap(
                    "lower_skin_bound",
                    tag + str(j) + "_" + zone,
                    (bound, "shank", "panel"),
                    2.0,
                )
    print("checked covers and intervals", flush=True)
    # Include the PDB ears and standoffs exposed by the top cutouts.
    shell = {k: chassis[k] for k in frame_parts(assembly.units()["frame"])}
    shell.update(
        {
            k: p
            for k, p in chassis.items()
            if k.startswith(("screen_", "stack")) or k in ("spreader", "guard", "PDB1")
        }
    )
    for name in a.LEGS:
        fixed = set(leg.groups(*_hand(name))[0])
        at_roll = {}
        for haa, t, g in product(
            (*motion.HAA, 0), (-50, -25, 0, 25, 50), (65, 80, 95, 110, 125)
        ):
            limb = envelopes(leg.placed(name, haa, t, g))
            label = f"{name}_{haa}_{t}_{g}"
            record("belly", label, clashes(limb, {"cassette_box": belly}))
            gap("belly", label, _closest(limb, {"cassette_box": belly}), 1.0)
            # The yokes and motor cases only move with HAA. Reuse their
            # measurements within each group of 25 hip/knee combinations.
            if haa not in at_roll:
                hips = {k: limb[k] for k in fixed}
                at_roll[haa] = (clashes(hips, shell), _closest(hips, shell))
                gap(
                    "rail_hip",
                    f"{name}_{haa}",
                    _closest(
                        hips,
                        {
                            k: v
                            for k, v in shell.items()
                            if k.endswith(("_rail", "_end"))
                        },
                    ),
                    1,
                )
            issues, nearest = at_roll[haa]
            moving = {k: v for k, v in limb.items() if k not in fixed}
            record("shell", label, issues + clashes(moving, shell))
            gap("shell", label, _closest(moving, shell, nearest), 2.0)
        if name in ("RL", "RR"):
            # The foot seat passes first one, then the other panel lip
            # between points of the general 25 x 15 degree pose grid.
            for t, g in ((-26, 71), (-30, 76), (-45, 105), (-50, 113)):
                label = f"{name}_-10_{t}_{g}"
                shank = envelopes({"shank": leg.placed(name, -10, t, g)["shank"]})
                record("skin_edge", label, clashes(shank, shell))
                gap("skin_edge", label, _closest(shank, shell), 2.0)
        print("checked cassette and shell", name, flush=True)


def tools(frame):
    """Attach M01, then HAA, before the electronics deck."""
    targets = envelopes({k: v for k, v in frame.items() if not k.endswith("HAA_M4")})
    retained = {k: v for k, v in targets.items() if not k.endswith("HAA_M3")}
    for name in a.LEGS:
        side, yaw = a.LEG_CFG[name]
        at = Rot(0, 0, yaw) * interfaces.haa_frame(side)
        for j, (x, z) in enumerate(interfaces.RETAIN, 1):
            # Reach the M3 washer from the midplane, with the four rails in place.
            tool = at * cyl_y(
                7, interfaces.BACK + 10.8, interfaces.FACE + interfaces.HAA_FACE, x, z
            )
            yield name + "_M3_", j, clashes(envelopes({"tool": tool}), retained)
        for j, (dy, z) in enumerate(layout.seat_pattern()[0], 1):
            # Washer under head ends on the machined surface at x=120.8.
            tool = Rot(0, 0, yaw) * cyl_x(8, 0, 120.8, side * P.body.hip_y + dy, z)
            yield name, j, clashes(envelopes({"tool": tool}), targets)


def leg_tools():
    """Axial hardware/tool envelopes, in assembly order on FL, before wiring."""
    lg, m = P.leg, P.m
    angles = a.stand_pose(300)  # Tool access pose, distinct from the standing height.
    parts = leg.local(*angles)
    installed = envelopes(parts)

    def test(label, tool, keys):
        targets = {k: installed[k] for k in keys}
        return label, clashes(envelopes({"tool": tool}), targets)

    inner = {"yoke_in", "M_HAA", "HAA_case_M3", "M_HFE"}
    outer = {"yoke_out", "KFE_fin", "M_KFE"}
    for index in range(m.mount_n):
        x, z = parts_leg._mount_xy(index)
        # Ø5.9 includes a Ø5.7 button head inside a Ø6.2 counterbore.
        axis = cyl_x(5.9, -190, lg.x_haa_flange(m) - 3.1, x, z)
        yield test(f"HAA_case_{index}", axis, {"yoke_in", "M_HAA"})
        axis = cyl_y(5.9, lg.y_min_flange + 3.1, 180, x, z)
        yield test(f"HFE_case_{index}", axis, inner)
        axis = cyl_y(5.9, -55, lg.y_mout_flange - 3.1, -x, z)
        yield test(f"KFE_case_{index}", axis, outer)

    inner.update(("HFE_case_M3", "thigh", "HFE_shoe", "HFE_M3"))
    outer.update(("KFE_case_M3", "crank"))
    frames = leg.frames(*angles)
    for index, (x, z) in enumerate(interfaces.SCREWS):
        axis = frames[1][0] * cyl_y(8, interfaces.BACK, 180, x, z)
        yield test(f"HFE_M4_{index}", axis, inner)
        seat = lg.y_mout_flange - m.out_h - interfaces.KFE_STACK
        axis = frames[2][0] * cyl_y(8, -55, seat, x, z)
        yield test(f"KFE_M4_{index}", axis, outer)

    # The crank screw cannot pass through the HFE case once the yokes close.
    def pin_axis(key):
        c = parts[key + "_pin"].bounding_box().center()
        return cyl_y(10, -65, lg.y_rod - 4.5, c.X, c.Z)

    outer.update(("KFE_M4", "rod", "crank_spacer"))
    yield test("crank_pin_before_bridge", pin_axis("crank"), outer)
    for index, angle in enumerate(lg.bridge_bolt_angles):
        x, z = pol(lg.bridge_bolt_r, angle)
        axis = cyl_y(6, lg.y_mout_flange, 180, x, z)
        yield test(
            f"bridge_bolt_{index}", axis, inner | outer | {"HFE_M4", "crank_pin"}
        )
        if angle not in lg.bridge_insert_angles:
            axis = cyl_y(9, -25, lg.y_min_flange - 0.5, x, z)
            yield test(
                f"bridge_nut_{index}", axis, inner | outer | {"HFE_M4", "crank_pin"}
            )
    yield test("lever_pin", pin_axis("lever"), installed.keys() - {"lever_pin"})


def _branches(r, other):
    if not (
        r.name.startswith("W1")
        and other.name.startswith("W1")
        and r.name[-2:] == other.name[-2:]
        and r.name[-2:] in a.LEGS
    ):
        return None

    # At one Y split the three tubes intentionally meet. Exclude 8 mm
    # of the common termination from each, retain the rest of all limbs.
    def trimmed(route):
        pts = list(route.points)
        if route.name.startswith("W1_"):
            pts.reverse()
        length = dist(pts[0], pts[1])
        if length <= 8:
            raise ValueError("termination longer than first segment")
        pts[0] = tuple(x + 8 * (y - x) / length for x, y in zip(pts[0], pts[1]))
        return Wire.make_polygon(pts, close=False)

    return trimmed(r), trimmed(other)


def cable_gap(routes, solids):
    """Return the smallest clearance between cables or between a cable and a solid."""
    return cable_gaps(routes, solids)[0]


def cable_gaps(routes, solids):
    """Subtract radii from centreline distances. Track a separate minimum for the structural profiles."""
    paths = [(r, Envelope.of(r.axis())) for r in routes]
    narrowest = rail_gap = (inf, "", "")
    for r, bb in paths:
        radius = r.diameter / 2
        for name, shape in solids.items():
            rail = name.endswith("_rail")
            limit = rail_gap[0] if rail else narrowest[0]
            if bb.apart(shape, radius + limit):
                continue
            gap = bb.model.distance_to(shape.model) - radius
            if not isfinite(gap):
                raise ArithmeticError(f"distance {r.name} to {name}")
            narrowest = min(narrowest, (gap, r.name, name))
            if rail:
                rail_gap = min(rail_gap, (gap, name, r.name))
    for (r, line), (s, other) in combinations(paths, 2):
        radii = (r.diameter + s.diameter) / 2
        if line.apart(other, radii + narrowest[0]):
            continue
        left, right = _branches(r, s) or (line.model, other.model)
        gap = left.distance_to(right) - radii
        if not isfinite(gap):
            raise ArithmeticError(f"distance {r.name} to {s.name}")
        narrowest = min(narrowest, (gap, r.name, s.name))
    return narrowest, rail_gap


def _hand(name):
    side, yaw = a.LEG_CFG[name]
    return side, -1 if yaw else 1


def _leg_frames(name):
    groups = leg.groups(*_hand(name))
    tags = {k: n for n, group in enumerate(groups) for k in group}
    tags.update(rod=6, crank_pin=2, crank_spacer=2, lever_pin=3, lever_spacer=3)
    return tags


def _placed(name, q):
    return {name + "_" + k: v for k, v in leg.placed(name, *q).items()}


def check(directory):
    directory.mkdir(parents=True, exist_ok=True)
    summary = directory / "geometry.json"
    summary.write_text('{"cad":"INCOMPLETE","hardware":"UNTESTED"}\n', encoding="utf-8")
    failures, checks, gaps = [], [], []

    def record(phase, pose, issues):
        checks.append({"phase": phase, "pose": pose, "overlaps": len(issues)})
        for first, second, volume in issues:
            failures.append(f"{phase}/{pose}: {first} x {second} {volume} mm3")

    def gap(phase, pose, result, minimum=0):
        distance, first, second = result
        if not isfinite(distance):
            raise ArithmeticError(phase)
        gaps.append(
            {
                "phase": phase,
                "pose": pose,
                "first": first,
                "second": second,
                "gap_mm": distance,
            }
        )
        if distance < minimum - 1e-6:
            failures.append(f"{phase}/{pose}: {first} x {second} gap {distance:.3f} mm")

    def static(title, parts):
        for name, part in parts.items():
            if not part.is_valid:
                raise ValueError(f"invalid {title}/{name}")
        shapes = envelopes(parts)
        record(title, "static", clashes(shapes))
        return shapes

    chassis = static("chassis", components())
    board = chassis["PWR1"].model
    # Include the board itself, duplicate relay tabs and both component faces.
    # Split the compound for accurate part names and tighter cable culling.
    board_parts = static(
        "PWR1", {f"PWR1.{q.label}": q.moved(board.location) for q in board.children}
    )
    if len(board_parts) != len(board.children):
        raise ValueError("duplicate PWR1 component or terminal id")

    # Reserve a straight 5 mm escape volume above each electrolytic vent.
    # This is a CAD exclusion only. Hot gas discharge is not simulated.
    keepouts = {}
    for ref in ("C11", "C12", "C13", "C14"):
        vent = board_parts[f"PWR1.{ref}_vent"]
        x, y = pwr1.LAYOUT[ref].point(3.75, 0)
        z = vent.high[2]
        keepouts[f"{ref}_escape"] = Envelope.of(cyl_z(18, z, z + 5, x, y))
        fixed = {k: v for k, v in chassis.items() if k != "PWR1"}
        gap("vent_space", ref, _closest({ref: vent}, fixed), 5)
        record(
            "vent_path",
            ref,
            clashes({ref: keepouts[f"{ref}_escape"]}, fixed | board_parts),
        )
    # PDB1 carries a second, independent set of reservoirs downstream of XT.
    # Check their vents against the switches, plate, cables and the adjacent parts.
    pdb = chassis["PDB1"].model
    upper_parts = {q.label: Envelope.of(q.moved(pdb.location)) for q in pdb.children}
    record("PDB1", "static", clashes(upper_parts))
    # Include internal connector and fastener envelopes, even when the
    # assembly is a single selectable part. Gauge the W14 backs to the rail.
    for tag in ("PD1", "Pi", "Pi_W14"):
        model = chassis[tag].model
        record(tag, "static", clashes(envelopes({q.label: q.moved(model.location) for q in model.children})))
    gap("usb_elbow", "W14", _closest({"Pi_W14": chassis["Pi_W14"]}, {"rail": chassis["left_upper_rail"]}), 1)
    upper_fixed = {k: v for k, v in chassis.items() if k != "PDB1"}
    ledges = {k: chassis[k] for k in ("front_body", "rear_body")}
    for n in range(1, 5):
        ref = f"C{n}06"
        vent = upper_parts[f"{ref}_vent"]
        x, y, z = vent.model.center().X, vent.model.center().Y, vent.high[2]
        keepouts[f"{ref}_escape"] = Envelope.of(cyl_z(18.5, z, z + 5, x, y))
        gap("vent_space", ref, _closest({ref: vent}, upper_fixed), 5)
        record("vent_path", ref, clashes({ref: keepouts[f"{ref}_escape"]}, upper_fixed | upper_parts))
        can = upper_parts[ref]
        neighbours = {k: v for k, v in upper_parts.items() if k != "PDB1_FR4" and not k.startswith(ref)}
        gap("can_clearance", ref, _closest({ref: can}, neighbours), 0.5)
        # A can can clear the angled PCB edge while a trimmed lead below it
        # lands on the printed support. Check both pins of every reservoir.
        tails = {k: upper_parts[k] for k in (f"{ref}_1", f"{ref}_2")}
        gap("lead_to_ledge", ref, _closest(tails, ledges), 1.0)
    # Exclude PWR1 mounting hardware, which intentionally touches the PCB.
    base = {
        k: v for k, v in chassis.items() if k in frame_parts(assembly.units()["frame"])
    }
    gap("pcb_to_frame", "static", _closest(board_parts, base), 0.75)

    def check_cables(phase, label, pose, parts):
        fixed = {k: v for k, v in parts.items() if k != "PWR1"}
        overall, rails = cable_gaps(routes(pose), fixed | board_parts | keepouts)
        gap(phase, label, overall, 1.0)
        gap("rail_" + phase, label, rails, 1.0)

    print("checked static, vents and boards", failures, flush=True)
    service(chassis, record, gap)
    for name, j, issues in tools(tool_frame()):
        record("body_tool", name + str(j), issues)
    for label, issues in leg_tools():
        record("FL_tool", label, issues)
    print("checked stationary parts and tool access", failures, flush=True)

    # A rigid frame's internal pairs cannot change with pose. Check them
    # once per orientation. All inter-frame pairs are checked at every pose.
    for name in a.LEGS:
        tags = _leg_frames(name)
        for n, (theta, gamma) in enumerate(
            product((-50, -25, 0, 25, 50), (65, 80, 95, 110, 125))
        ):
            raw = leg.placed(name, 0, theta, gamma)
            if not n and any(not s.is_valid for s in raw.values()):
                raise ValueError(f"invalid {name}")
            issues = clashes(
                envelopes(raw),
                skip=lambda x, y, n=n, tags=tags: n and tags[x] == tags[y],
            )
            label = f"{name}_{theta}_{gamma}"
            record("leg", label, issues)
            gap(
                "kfe_head",
                label,
                (raw["KFE_M4"].distance_to(raw["thigh"]), "KFE_M4", "thigh"),
                1.0,
            )
            for other in ("thigh", "yoke_out"):
                gap(
                    "rod",
                    label,
                    (raw["rod"].distance_to(raw[other]), "rod", other),
                    1.0,
                )
        print("checked", name, flush=True)

    internal = set()
    for label, pose in poses():
        limbs = {}
        all_parts = chassis.copy()
        for name in a.LEGS:
            q = pose.leg(name)
            local = envelopes(leg.placed(name, *q))
            single_leg = {name + "_" + k: v for k, v in local.items()}
            limbs[name] = single_leg
            all_parts.update(single_leg)
            record("chassis_" + name, label, clashes(single_leg, chassis))
            # Mixed supports are not necessarily points in the leg grid.
            # HAA applies the same rigid rotation to the entire leg.
            if (name, q[1:]) not in internal:
                tags = _leg_frames(name)
                record(
                    "intra_" + name,
                    label,
                    clashes(local, skip=lambda x, y, tags=tags: tags[x] == tags[y]),
                )
                internal.add((name, q[1:]))
        for left, right in combinations(a.LEGS, 2):
            record("pair_" + left + right, label, clashes(limbs[left], limbs[right]))
        check_cables("wires", label, pose, all_parts)
        print("checked", label, flush=True)

    print("checking roll wires", failures, flush=True)
    for angle in range(motion.HAA[0], motion.HAA[1] + 1):
        # The three local harness routes are fixed to the hip, except for
        # W1's segment across the HAA hinge. Sample the sweep separately.
        pose = a.Pose.stand(HEIGHT, angle)
        parts = chassis.copy()
        for name in a.LEGS:
            parts.update(envelopes(_placed(name, pose.leg(name))))
        check_cables("roll_wires", angle, pose, parts)

    write_csv(directory / "clashes.csv", checks)
    write_csv(directory / "gaps.csv", gaps)
    report = {
        "hardware": "UNTESTED",
        "cad": "FAILED" if failures else "SAMPLES_ONLY",
        "cad_cases": len(checks),
        "distances": len(gaps),
        "failures": failures,
    }
    summary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if failures:
        raise ValueError(f"{len(failures)} checks failed: {failures[:4]}")
    print("geometry samples passed; hardware UNTESTED", flush=True)

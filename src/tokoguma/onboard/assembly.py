"""Installed equipment grouped by service unit."""

from functools import cache

from build123d import Pos

from .. import assembly as a
from .. import body, leg
from ..geom import group, named
from ..params import STAND_HEIGHT
from . import cassette, chassis, pwr1, radiator, wiring
from .placements import Place, board

HEIGHT = STAND_HEIGHT


@cache
def units():
    groups = {
        "frame": chassis.frame(),
        "power": chassis.power(),
        "battery_mounts": cassette.fixed(),
        "cassette": cassette.moving(),
        "columns": chassis.columns(),
        "electronics": chassis.middle(),
        "radiator": radiator.hot(),
        "cover": radiator.cover(),
    }
    if len(set().union(*groups.values())) != sum(len(s) for s in groups.values()):
        raise ValueError("duplicate component id")
    return groups


def components():
    return {k: part for unit in units().values() for k, part in unit.items()}


def parts():
    return leg.parts() + chassis.parts() + cassette.parts() + radiator.parts()


def placements():
    """Join shop parts to installed service units independently of export order."""
    from .bill import slot_plan

    for name in a.LEGS:
        yield from leg.placements(name)
    for end in ("front", "rear"):
        yield Place("frame", end + "_body", "body_half", "spine")
    for slot in slot_plan():
        rail, key = slot["rail"], slot["fastener"]
        position = rail.removesuffix("_rail")
        yield Place("frame", rail, "hfs", "spine")
        for end in ("front", "rear"):
            yield Place("frame", f"{end}_{position}_end", "end_fix", "spine")
        clamp = "clamp_" + position
        yield Place("frame", clamp + "/nut", "slot5", "spine", (key + "/" + slot["nut"],))
        yield Place("frame", clamp + "/bolt", "join_fix", "spine", (key + "/M5x12", key + "/washer_t1"))
    for x, side in body.DECK_PORTS:
        key = f"deck_fix_{'front' if x > 0 else 'rear'}_{'left' if side > 0 else 'right'}"
        mount = "deck_fix_short" if (x, side) == body.SHORT_PORT else "deck_fix"
        yield Place("frame", key, mount, "deck", (f"deck_fix_{x}_{side}",))
    yield Place("frame", "deck", "deck", "deck")
    for name in body.BOARDS:
        yield Place("frame", name, name, "deck wire")
    yield Place("frame", "Pi_socket", "W19", "deck wire")
    yield Place("frame", "Pi_W14", "W14", "deck wire")
    yield Place("frame", "PD1", "PD1", "deck wire")
    for name, *_ in body.board_mounts():
        kind = {"Hub": "hub_mount", "Pi": "pi_mount", "IMU": "imu_mount"}[name.split("_")[0]]
        yield Place("frame", name, kind, "deck")
    for j in range(len(body.COVER)):
        yield Place("frame", f"pdb_insert{j}", "pdb_insert", "pdb")
        yield Place("columns", f"stack{j}", "stack", "pdb cover")

    yield from board("power", "PWR1", "pwr")
    yield from board("electronics", "PDB1", "pdb")
    for j in range(len(pwr1.MOUNTS)):
        yield Place("power", f"pwr_post{j}", {"pwr_post": 1, "pwr_floor": 1}, "pwr")
    for n in body.FEEDS:
        # The two halves are purchased as a pair. Count once on the lower board.
        yield Place("power", f"XT{n}_F", "feed_link", "pwr pdb wire")
        yield Place("electronics", f"XT{n}_M", "feed_link", "pdb pwr wire", paired_with=f"power/XT{n}_F")

    yield Place("battery_mounts", "dock", "W10", "tray wire")
    yield Place("cassette", "pack_plug", "W10", "tray wire")
    for key in ("battery_tray", "liner"):
        yield Place("cassette", key, key, "tray")
    yield Place("cassette", "pack", "pack", "tray", ("pack/P45B_10S1P_20A_envelope",))
    for key in ("pack_limit", "output_control_area"):
        yield Place("cassette", "pack/" + key, "pack", "tray", kind="datum")
    for j in range(1, len(cassette.BELTS) + 1):
        yield Place("cassette", f"belt{j}", "belt", "tray", (f"belt{j}", f"lock{j}"))
        yield Place("cassette", f"pads{j}", {"edge": 2}, "tray")

    for key in ("spreader", "hot_ntc", *radiator.COUPLERS):
        yield Place("radiator", key, key, "cover")
    for key in radiator.CENTRES:
        yield Place("radiator", key, "W11" if key == "W11" else "RD", "cover wire")
    for key in radiator.THERMAL:
        yield Place("radiator", key, "TS", "cover wire")
    for j, _ in enumerate(radiator.bolts()):
        yield Place("radiator", f"hot_bolt{j}", "hot_fix", "cover")
    yield Place("cover", "guard", "guard", "cover")
    for key in radiator.BUTTONS:
        yield Place("cover", key, {key: 1, "button": 1, "ring": 1}, "cover wire")
    for side in ("screen_side", "screen_end"):
        for j in range(len(body.SIGNS)):
            yield Place("cover", side + str(j), side, "cover")
    for j in range(len(radiator.PANEL)):
        yield Place("cover", f"guard_post{j}", "top", "cover")
    yield Place("cover", "estop", "stop", "cover wire", ("estop/A16Z_5070", "estop/red_operator"))
    yield Place("cover", "estop/space", "stop", "cover", ("estop/lock_envelope", "estop/contact_keepout"), "datum")
    for route in wiring.routes(a.Pose.stand(HEIGHT)):
        yield Place("routing_datums", route.name, "wire/" + route.name, "wire", kind="route")


def subassembly(tag, pieces, loc=None):
    if loc is None:
        loc = Pos()
    return group(tag, [named(loc * shape, key) for key, shape in pieces.items()])


@cache
def lines(haa):
    # Only HAA affects these routes. Reuse the neutral pose for all heights.
    bundles = {}
    for route in wiring.routes(a.Pose.stand(HEIGHT, haa)):
        wire = route.model()
        if not wire.is_valid or len(wire.solids()) != 1 or route.name in bundles:
            raise ValueError(route.name)
        bundles[route.name] = wire
    return bundles


def robot(pose=None, *, with_body=True, with_electronics=True, with_lids=True, wired=True):
    """Full assembly. 'Open' means hot assembly and PDB1 removed."""
    if pose is None:
        pose = a.Pose.stand(HEIGHT)
    children = []
    if with_body:
        for n, items in units().items():
            if not with_lids and n not in ("frame", "power", "battery_mounts", "cassette"):
                continue
            if not with_electronics:
                if n not in ("frame", "battery_mounts", "columns"):
                    continue
                items = {
                    k: v
                    for k, v in items.items()
                    if not k.startswith(("Pi", "PD1", "IMU", "Hub", "dock", "release"))
                }
            children.append(subassembly(n, items))
    children.extend(subassembly(n, leg.placed(n, *pose.leg(n))) for n in a.LEGS)
    if wired and with_lids and with_body and with_electronics:
        angles = {pose.leg(n)[0] for n in a.LEGS}
        if len(angles) == 1:
            wires = lines(angles.pop())
        else:
            wires = {route.name: route.model() for route in wiring.routes(pose)}
        children.append(subassembly("routing_datums", wires))
    return group("tokoguma_10S", children)

"""Installed equipment grouped by service unit."""

from functools import cache

from build123d import Pos

from .. import assembly as a
from .. import leg
from ..geom import group, named
from ..params import STAND_HEIGHT
from . import cassette, chassis, radiator, wiring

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
                    if not k.startswith(("Pi", "IMU", "Hub", "dock", "release"))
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

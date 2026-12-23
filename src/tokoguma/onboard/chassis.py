"""Installed frame, board fasteners and the two power boards."""

from build123d import Pos, Rot

from .. import body, interfaces, parts_body, vendor
from ..body import BOARDS, COVER, SIGNS, mount, rounded
from ..files import PRINT_MATERIAL, Part
from ..geom import COL, TO_X, box, cyl_y, cyl_z, fuse, group, hexagon, named
from ..params import P
from . import pdb1, profiles, pwr1, radiator

B = P.body


def inserts(x, y, top=57, diameter=4, length=5.7, bore=2.5):
    return cyl_z(diameter, top - length, top, x, y) - cyl_z(bore, top - length - 1, top + 1, x, y)


def short_fix(x, y, d):
    major = 4 if d == 3 else 3.6
    pilot = 2.4 if d == 3 else 2.05
    insert = inserts(x, y, 19, major, 5.7 if d == 3 else 4, pilot)
    screw = cyl_z(pilot, 14.6 if d == 3 else 15.6, 20.6, x, y) + cyl_z(1.8 * d, 20.6, 20.6 + 0.8 * d, x, y)
    return group(
        "pcb_mount",
        [named(insert, "insert", COL["brass"]), named(screw, "screw", COL["steel"])],
    )


def pi_fix(x, y):
    """M2.5 FF16. Lower screw through tray and PD1, upper screw through Pi."""
    z = body.PD_Z + vendor.PD_SIZE[2]
    if abs(body.PI_Z - z - 16) > 1e-6:
        raise ValueError("Check the USB-C bridge against the post and PD1 thickness")
    top = body.PI_Z + P.el.pi_size[2]
    post = Pos(x, y, 0) * hexagon(5, 16, z) - cyl_z(2.5, z - 1, z + 17, x, y)
    lower = cyl_z(4.5, 8, 10, x, y) + cyl_z(2.05, 10, 20, x, y)
    upper = cyl_z(4.5, top, top + 2, x, y) + cyl_z(2.05, top - 5, top, x, y)
    return group("pi_stack", [named(post, "R25-1001602", COL["brass"]),
                              named(lower, "M2.5x10", COL["steel"]),
                              named(upper, "M2.5x5", COL["steel"])])


def mount_set():
    for x, s in body.DECK_PORTS:
        short = (x, s) == body.SHORT_PORT
        edge = cyl_y(4, (53.3 if short else 51.1) * s, 56.8 * s, x, body.DECK_Z) - cyl_y(
            2.5, 49 * s, 57 * s, x, body.DECK_Z)
        bolt = fuse(
            [
                cyl_y(2.5, (53.5 if short else 50.5) * s, 56.8 * s, x, body.DECK_Z),
                cyl_y(3, 56.8 * s, 75.5 * s, x, body.DECK_Z),
                cyl_y(5.5, 75.5 * s, 78.5 * s, x, body.DECK_Z),
            ]
        )
        yield (
            f"deck_fix_{x}_{s}",
            group(
                "edge_M3",
                [
                    named(edge, "brass_insert", COL["brass"]),
                    named(bolt, "M3x22" if short else "M3x25", COL["steel"]),
                ],
            ),
        )
    for name, x, y, d in body.board_mounts():
        yield name, pi_fix(x, y) if name.startswith("Pi_") else short_fix(x, y, d)
    for j, (x, y) in enumerate(COVER):
        yield (
            f"pdb_insert{j}",
            named(inserts(x, y, length=3.5), "M3_heatset", COL["brass"]),
        )


def frame():
    out = {
        "deck": named(body.deck().moved(Pos()), "electronics_carrier", COL["deck"]),
        **dict(profiles.rail_set()),
        **dict(profiles.clamps()),
        **dict(mount_set()),
    }
    for tag, turn in (("front", Pos()), ("rear", Rot(0, 0, 180))):
        key = tag + "_body"
        out[key] = named(turn * parts_body.body_half(), key, COL["frame"])
        for side in SIGNS:
            for k, shape in interfaces.haa_components(side).items():
                out[f"{tag}_{side}_{k}"] = turn * shape
    for tag, (loc, model, _, _) in BOARDS.items():
        out[tag] = loc * model()
    out["Pi_socket"] = BOARDS["Pi"][0] * vendor.pi_socket()
    out["PD1"] = body.PI_BASE * vendor.pi_pd()
    # Mated L-plug gauges, not manufacturer dimensions. Stop at the
    # board edge on the hub. The USB-C receptacle is recessed by 1.57 mm.
    a, b, c = body.board_point("Pi", vendor.PI_PORTS["USB2"][0])
    x, y, z = body.board_point("Hub", vendor.HUB_PORTS["USB"][0])
    out["Pi_W14"] = group("W14_plugs", [
        named(box(a-11, a+11, b, b+18.5, c-4.7, c+4.7), "elbow_A", COL["conn_black"]),
        named(box(x-9.4, x+9.6, y+1.57, y+17.57, z-4.5, z+4.5), "elbow_C", COL["conn_black"]),
    ])
    return out


def _feed_plugs(half):
    """XT30U 2-pin installation gauges including heat shrink and retaining band."""
    low, high = body.FEED_Z[:2] if half == "F" else body.FEED_Z[1:]
    dx, dy = body.FEED_HALF_X, body.FEED_HALF_Y
    for n, (x, y) in body.FEEDS.items():
        shell = rounded(x - dx, x + dx, y - dy, y + dy, low, high, 0.9)
        yield f"XT{n}_{half}", named(shell, "XT30U_" + half, COL["conn"])


def power():
    """One lower assembly with six removable screws from the top."""
    parts = {"PWR1": pwr1.model(), **dict(_feed_plugs("F"))}
    for j, (x, y) in enumerate(pwr1.MOUNTS):
        floor, screw = B.floor_t, 6
        parts[f"pwr_post{j}"] = mount(x, y, 3, -46, pwr1.BOTTOM, floor, screw, 4, pwr1.THICKNESS)
    return parts


def columns():
    """M3 insert, 1 mm insulating washer, PDB1, MF32 and the spreader."""
    if set(COVER) != set(pdb1.MOUNTS):
        raise ValueError("pad and PDB1 do not share the same datums")
    items = {}
    z = pdb1.SPREADER
    for j, (x, y) in enumerate(COVER):
        washer = cyl_z(7, 57, pdb1.BOTTOM, x, y) - cyl_z(3.4, 56, 60, x, y)
        # Model the male end at its minor diameter inside the brass insert.
        post = Pos(x, y, 0) * hexagon(5.5, pdb1.POST, pdb1.TOP) - cyl_z(3, z - 9, z + 1, x, y)
        post += cyl_z(3, 57, pdb1.TOP, x, y) + cyl_z(2.45, pdb1.TOP - 6, 57, x, y)
        bolts = fuse(
            [
                cyl_z(3, radiator.HOT_Z - 8, radiator.HOT_Z, x, y),
                cyl_z(5.4, radiator.HOT_Z, radiator.HOT_Z + 2.4, x, y),
            ]
        )
        items[f"stack{j}"] = group(
            "posts",
            [
                named(washer, "insulator", COL["frame2"]),
                named(post, "MF32", COL["rotor"]),
                named(bolts, "M3", COL["steel"]),
            ],
        )
    return items


def middle():
    return {"PDB1": pdb1.model(), **dict(_feed_plugs("M"))}


def parts():
    return [
        Part(
            "body_half",
            parts_body.body_half(),
            2,
            PRINT_MATERIAL,
            "前後共通。股関節の外面を下に造形。支持材を除き、片方を水平に180°回して組む",
            TO_X,
        ),
        Part(
            "deck",
            body.deck(),
            1,
            PRINT_MATERIAL,
            "ボスを上に造形。PD1の4穴はM2.5通し。横からM3×25で固定。W12・W19用の穴はØ13",
            Pos(),
        ),
    ]

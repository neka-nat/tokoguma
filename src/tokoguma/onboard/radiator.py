"""Five separate resistors on one spreader. Thermal performance is unknown."""

from functools import cache

from build123d import Pos, Rot

from ..body import COVER, SIGNS, mount, rounded
from ..files import Part
from ..geom import COL, box, cut, cyl_z, fuse, group, hexagon, named
from .pdb1 import SPREADER

# The centre of the +Y sector carries the controls.
CENTRES = {"W11": (0, -33), "RD1": (70, 33), "RD2": (70, -33), "RD3": (-70, -33), "RD4": (-70, 33)}
RETURNS = {"W11": (0, -73), "RD1": (111, 33), "RD2": (111, -33), "RD3": (-111, -33), "RD4": (-111, 33)}
PANEL = [(x * 102, y * 75) for x in SIGNS for y in SIGNS]
STOP = (0, 33)
BUTTONS = {"reset": (-24, 65), "start": (24, 65)}
# NKK Series M, S4 metric bushing with the optional AT507M (C75-C78).
BUTTON_MODEL = "MBN15SS4G01"
BUTTON_CAPS = {"reset": "AT407A", "start": "AT407F"}
BUTTON_RING = "AT507M"
BUTTON_TRAVEL = 1.8
PASSAGES = {"W16": (13, 9), "W18": (-13, 9)}
# Retain the centre of each mated SM housing with a heat-resistant tie.
COUPLERS = {"stop_link": 24, "panel_link": -24}
PLATE_T = 4
HOT_Z = SPREADER + PLATE_T
# TS1..4 under the corresponding RD, TS5 under W11. Leads face Y=0.
THERMAL = {f"TS{n}": CENTRES[key] for n, key in enumerate(("RD1", "RD2", "RD3", "RD4", "W11"), 1)}
VENT_PITCH, VENTS_PER_CASE = 8, 7
LID_Z = HOT_Z + 45


# Long sides on +/-Y. End panels use the very same tab and slot detail.
# Body height 44.5, bottom tongues 2.4, top tongues 1.6. The nominal
# vertical play of 0.5 leaves at least 1.1 in the upper slots.
SCREENS = {
    "side": (230, 80.3, (-88, -35, 35, 88), (0,), None),
    "end": (156, 116.8, (-55, 0, 55), (-33, 33), 9),
}
SCREEN_T = 1.6


@cache
def screen(kind):
    """Flat profile for DXF. Local Y=0 is the top face of the spreader."""
    span, _, tabs, passages, vents = SCREENS[kind]
    bar = box(-span / 2, span / 2, 0, 44.5, 0, SCREEN_T)
    blank = fuse([bar, *(box(x - 6, x + 6, -2.4, 46.1, 0, SCREEN_T) for x in tabs)])
    if kind == "side":
        openings = [
            rounded(s * x - 15, s * x + 15, y - 2, y + 2, -1, 3, 1.9)
            for s in SIGNS for x in (22, 60, 97) for y in (8, 15.5, 23, 30.5, 38)
        ]
    else:
        slot = rounded(-2, 2, 7, 38, -1, 3, 1.9)
        openings = [Pos(x * 8, 0, 0) * slot for x in range(-vents, vents + 1)]
    openings.extend(rounded(x - 11, x + 11, -2, 3.5, -1, 3, 1.5) for x in passages)
    return cut(blank, openings)


def screen_slots(z):
    for kind, (_, offset, tabs, _, _) in SCREENS.items():
        for s in SIGNS:
            for u in tabs:
                x, y, dx, dy = u, s * offset, 7.8, 1.1
                if kind == "end":
                    x, y, dx, dy = y, x, dy, dx
                yield rounded(x - dx, x + dx, y - dy, y + dy, z - 1, z + PLATE_T + 1, 1)


def screens():
    for kind, (_, offset, _, _, _) in SCREENS.items():
        upright = Rot(90, 0, 0) * Pos(0, 0, -SCREEN_T / 2) * screen(kind)
        for j, s in enumerate(SIGNS):
            place = Pos(0, s * offset, HOT_Z) if kind == "side" else Pos(s * offset, 0, HOT_Z) * Rot(0, 0, 90)
            yield f"screen_{kind}{j}", named(place * upright, "FR4_" + kind, COL["frame"])


def bolts():
    for name, (x, y) in CENTRES.items():
        for s in SIGNS:
            yield name, x + 28.5 * s, y


@cache
def plate():
    stock = rounded(-120, 120, -83, 83, SPREADER, HOT_Z, 6)
    holes = [cyl_z(3.4, SPREADER - 1, HOT_Z + 1, x, y) for x, y in PANEL + COVER]
    holes += [cyl_z(4.5, SPREADER - 1, HOT_Z + 1, x, y) for _, x, y in bolts()]
    holes += [cyl_z(13, SPREADER - 1, HOT_Z + 1, x, y) for x, y in [*RETURNS.values(), *PASSAGES.values()]]
    for cx in COUPLERS.values():
        for x in (cx - 10.5, cx + 10.5):
            holes.append(rounded(x-1.5, x+1.5, 35, 40, SPREADER-1, HOT_Z+1, 1.4))
    holes.extend(screen_slots(SPREADER))
    return cut(stock, holes)


def stop_button():
    """Simplified operator, yellow plate and rear keep-out, not a wiring model."""
    return group(
        "A165E_S_02_envelope",
        [
            named(cyl_z(45, 2, 3), "A16Z_5070", COL["conn"]),
            named(cyl_z(30, 3, 23), "red_operator", COL["cable_pwr"]),
            named(cyl_z(16, -8, 2) + cyl_z(23, -5, 0), "lock_envelope", COL["rotor"]),
            named(box(-9, 9, -7.9, 7.9, -26.5, -8), "contact_keepout", COL["conn_black"]),
        ],
    )


def pushbutton(key):
    """Nominal envelope, Z=0 under the panel. Solder and leads are excluded."""
    base = -1.5 - 0.8  # lower AT513M nut and AT507M ring
    tip = base + 8.5
    cap = tip + 2.3  # rest position of the screw-on AT407
    color = {"reset": "motor", "start": "cable_aux"}[key]
    return group(
        BUTTON_MODEL,
        [
            named(box(-3.95, 3.95, -6.5, 6.5, base - 21, base), "contacts", COL["conn_black"]),
            named(
                fuse([
                    cyl_z(6, base, tip), hexagon(8, 1.5, base), cyl_z(12, -0.8, 0),
                    cyl_z(10.2, 2, 2.5), hexagon(8, 1.5, 2.5), cyl_z(2.9, tip, cap),
                ]),
                "bushing", COL["steel"],
            ),
            named(cyl_z(10, cap, cap + 8), BUTTON_CAPS[key], COL[color]),
        ],
    )


@cache
def guard():
    stock = rounded(-120, 120, -83, 83, LID_Z, LID_Z + 2, 6)
    z = LID_Z
    holes = list(screen_slots(z)) + [cyl_z(3.4, z - 1, z + 3, x, y) for x, y in PANEL]
    # A165E-S-02 operator and keyway, CSM_A165E_DS_E_11_6 p.5.
    for offset, d in ((0, 16.1), (7.95, 3.05)):
        holes.append(cyl_z(d, z - 1, z + 3, STOP[0], STOP[1] + offset))
    for x, y in BUTTONS.values():
        holes.extend((cyl_z(6.5, z-1, z+3, x, y), cyl_z(2.2, z-1, z+3, x, y-6.5)))
    for x, y in CENTRES.values():
        for j in range(-(VENTS_PER_CASE // 2), VENTS_PER_CASE // 2 + 1):
            holes.append(rounded(x - 24, x + 24, y + j * VENT_PITCH - 2, y + j * VENT_PITCH + 2, z - 1, z + 3, 1.9))
    return cut(stock, holes)


@cache
def resistor():
    base = fuse(
        [rounded(-28.5, 28.5, -30, 30, 0, 15.2, 2), *[cyl_z(7.7, 0, 15.2, s * 28.5, 0) for s in SIGNS]]
    )
    case = cut(base, [cyl_z(4.2, -1, 16, s * 28.5, 0) for s in SIGNS])
    towers = fuse([cyl_z(20, 15.2, 25.8, 17 * s, -18 * s) for s in SIGNS])
    # Allow for ring lugs, fasteners and individual insulating boots.
    terminals = fuse([cyl_z(14, 25.8, 33, 17 * s, -18 * s) for s in SIGNS])
    return group(
        "LPS300",
        [named(case + towers, "case", COL["conn_black"]), named(terminals, "terminal_gauge", COL["brass"])],
    )


@cache
def fixings():
    # M4x25, head at 15.2 + 1.0, full external nut on back of plate.
    washer = cyl_z(8, 15.2, 16.2) - cyl_z(4.3, 15, 17)
    bolt = cyl_z(4, -8.8, 16.2) + cyl_z(7, 16.2, 20.2)
    nut = hexagon(7, 4, -PLATE_T-4) - cyl_z(4, -PLATE_T-5, -PLATE_T+1)
    return named(fuse([washer, bolt, nut]), "M4x25", COL["steel"])


def thermostat(x, y):
    """67L060 envelope with insulated lead ends. Bond the isolated metal tab to the plate."""
    # Local +Y points to the tab. Size includes bondline and lead sleeving.
    z = SPREADER
    part = group("67L060", [
        named(box(-5.25, 5.25, -2, 15.5, z-0.95, z), "tab", COL["steel"]),
        named(box(-5.25, 5.25, -2, 9, z-6, z-0.95), "body", COL["conn_black"]),
        *[named(box(a-0.9, a+0.9, -15.5, -2, z-4.4, z-2.4), "lead", COL["brass"])
          for a in (-2.54, 2.54)],
    ])
    return Pos(x, y, 0) * Rot(0, 0, 180 if y < 0 else 0) * part


def hot():
    return {
        "spreader": named(plate().moved(Pos()), f"Al_t{PLATE_T}", COL["motor_face"]),
        **{ref: thermostat(*xy) for ref, xy in THERMAL.items()},
        # Bonded film with insulated splice, separate from the board thermistor.
        "hot_ntc": named(box(-2.5, 2.5, 23, 48, HOT_Z, HOT_Z+0.8), "103JT_025", COL["batt"]),
        **{
            tag: named(box(x-8.5, x+8.5, 22, 53, HOT_Z, HOT_Z+14), tag, COL["motor"])
            for tag, x in COUPLERS.items()
        },
        **{key: Pos(x, y, HOT_Z) * resistor() for key, (x, y) in CENTRES.items()},
        **{f"hot_bolt{j}": Pos(x, y, HOT_Z) * fixings() for j, (_, x, y) in enumerate(bolts())},
    }


def cover():
    pieces = {
        **dict(screens()),
        "guard": named(guard().moved(Pos()), "vented_shield", COL["frame2"]),
        "estop": Pos(*STOP, LID_Z) * stop_button(),
        **{key: Pos(*xy, LID_Z) * pushbutton(key) for key, xy in BUTTONS.items()},
    }
    for j, (x, y) in enumerate(PANEL):
        pieces[f"guard_post{j}"] = mount(x, y, 3, HOT_Z, LID_Z, PLATE_T, 8, 6, 2)
    return pieces


def parts():
    return [
        *[
            Part(
                "screen_" + kind,
                screen(kind),
                2,
                "耐熱絶縁板 t1.6",
                "下端は配線逃げと長い爪。全周の面取りと嵌合を試験",
                sheet=True,
            )
            for kind in SCREENS
        ],
        Part("spreader", plate(), 1, f"Al t{PLATE_T}", "上に抵抗5個とNTC、裏面にTS1～5を絶縁接着。W16/W18通し穴、SM固定用4長穴、接触面の平面度・粗さを確認", sheet=True),
        Part("guard", guard(), 1, "耐熱絶縁板 t2", "停止、RESET、STARTの回り止め付き。4面の差し込みを確認", sheet=True),
    ]

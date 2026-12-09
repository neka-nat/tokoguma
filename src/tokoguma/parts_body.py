"""3D-printed body parts (body frame B) and the body sub-assembly."""

from __future__ import annotations

from functools import lru_cache

from build123d import Compound, Pos, Rot

from . import layout as lay
from . import vendor as v
from build123d import Polygon

from .geom import COL, box, cut, cyl_x, cyl_y, cyl_z, fuse, group, named, prism_xz, prism_yz
from .params import P

b, lg, m, f, e = P.body, P.leg, P.m, P.f, P.el
W2 = 0.5 * b.width
L2 = 0.5 * b.length
INS3 = f.insert_m3[0]          # printed hole for an M3 heat-set insert
BLOCK = 9.0                    # section of the insert blocks


# ---------------------------------------------------------------------------
# Bulkhead (front instance; the rear one is the same part turned 180 deg)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def bulkhead():
    x0, x1 = b.x_in, L2
    xp = x0 - b.seat_pad_t
    body = [box(x0, x1, -W2, W2, b.z_bot, b.z_rim)]
    for sy in (1, -1):
        yc = sy * b.hip_y
        body.append(cyl_x(b.seat_pad_d, xp, x0, yc, 0))                              # inner pad
        body.append(box(xp, x0, yc - b.rib_w / 2, yc + b.rib_w / 2, b.z_floor + 0.5, b.cable_notch_z - 4.0))
    body.append(box(xp, x0, -(b.y_in - 1.0), b.y_in - 1.0, -b.rib_w / 2, b.rib_w / 2))
    body = fuse(body)

    holes = []
    screws, pins = lay.seat_pattern()
    total = b.bulkhead_t + b.seat_pad_t + lg.bulkhead_boss_h
    for sy in (1, -1):
        yc = sy * b.hip_y
        for dy, dz in screws:
            holes.append(cyl_x(f.snug_m4, xp - 1, x1 + 1, yc + dy, dz))
            holes.append(cyl_x(lg.cbore_d, xp - 0.1, xp + (total - lg.hub_under_head), yc + dy, dz))
        for dy, dz in pins:
            holes.append(cyl_x(m.out_pin_d, x1 - 5.5, x1 + 0.1, yc + dy, dz))
        holes.append(cyl_x(8.0, xp - 1, x1 + 1, yc, 0))
        # U-notch for the leg trunk harness (closed by the lid)
        holes.append(box(x0 - 1, x1 + 1, yc - b.cable_notch_w / 2, yc + b.cable_notch_w / 2, b.cable_notch_z, b.z_rim + 1))
        holes.append(cyl_x(b.cable_notch_w, x0 - 1, x1 + 1, yc, b.cable_notch_z))
    for y, z in lay.bulkhead_screws():
        holes.append(cyl_x(f.clear_m3, x0 - 1, x1 + 1, y, z))
        holes.append(cyl_x(6.2, x1 - 1.9, x1 + 0.1, y, z))
    for x, y in lay.lid_screws("front")[:4]:
        holes.append(cyl_z(INS3, b.z_rim - 8.0, b.z_rim + 0.1, x, y))
    return cut(body, holes)


def _gusset(x_a: float, x_b: float, y_c: float, z_bot: float) -> object:
    """45-degree support wedge under an insert block that hangs on a side wall
    (keeps the tubs printable without support material)."""
    sgn = 1.0 if y_c > 0 else -1.0
    yw = sgn * b.y_in
    prof = Polygon((yw, z_bot), (yw - sgn * BLOCK, z_bot), (yw, z_bot - BLOCK), align=None)
    return prism_yz(prof, x_a, x_b)


def _wall_block(x_a: float, x_b: float, y_c: float, z0: float, z1: float) -> list:
    return [box(x_a, x_b, y_c - BLOCK / 2, y_c + BLOCK / 2, z0, z1), _gusset(x_a, x_b, y_c, z0)]


def _end_blocks(x_a: float, x_b: float) -> list:
    """Insert blocks at a tub end (between x_a and x_b) for the bulkhead screws."""
    out = []
    for y, z in lay.bulkhead_screws():
        if z - BLOCK / 2 > b.z_floor + 1.0 and abs(y) > 1.0:
            out += _wall_block(x_a, x_b, y, z - BLOCK / 2, z + BLOCK / 2)
        else:
            out.append(box(x_a, x_b, y - BLOCK / 2, y + BLOCK / 2, z - BLOCK / 2, z + BLOCK / 2))
    return out


def _end_inserts(x_face: float, sgn: int) -> list:
    return [cyl_x(INS3, x_face - sgn * 0.1, x_face + sgn * 8.0, y, z) for y, z in lay.bulkhead_screws()]


# ---------------------------------------------------------------------------
# Rear tub: battery tunnel
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def tub_rear():
    xa, xj = -b.x_in, b.x_joint
    body = [
        box(xa, xj, -W2, W2, b.z_bot, b.z_floor),
        box(xa, xj, -W2, -b.y_in, b.z_bot, b.z_rim),
        box(xa, xj, b.y_in, W2, b.z_bot, b.z_rim),
        box(b.x_t0, b.x_ti0, -b.y_in, b.y_in, b.z_floor, b.tunnel_top),          # tunnel rear wall
        box(b.x_ti1, xj, -b.y_in, b.y_in, b.z_floor, b.z_rim),                   # tunnel front wall = joint wall
    ]
    body += _end_blocks(xa, b.x_t0)
    # bosses for the cable tray (right wall, inside the battery dead space) and the rear lid
    for x, y in lay.TRAY_SCREWS[2:]:
        body += _wall_block(x - BLOCK / 2, x + BLOCK / 2, -(b.y_in - BLOCK / 2), b.tunnel_top - 9.0, b.tunnel_top)
    for x, y in lay.lid_screws("rear")[6:]:
        z0 = b.tunnel_top + b.tray_t + 0.5
        body.append(box(x - BLOCK / 2, x + BLOCK / 2, y - BLOCK / 2, y + BLOCK / 2, z0, b.z_rim))
        if y < 0:                                  # right wall is solid below: add the wedge
            body.append(_gusset(x - BLOCK / 2, x + BLOCK / 2, y, z0))
    body = fuse(body)

    holes = [
        prism_xz(Polygon((b.x_ti0, b.z_floor), (b.x_ti1, b.z_floor), (b.x_ti1, b.tunnel_top - 5.0), (b.x_ti1 - 5.0, b.tunnel_top),
                         (b.x_ti0 + 5.0, b.tunnel_top), (b.x_ti0, b.tunnel_top - 5.0), align=None), b.y_in - 1, W2 + 1),   # battery opening (left wall); C5 corners clear the battery's rounded top edges
        box(b.x_ti1 - 1, xj + 1, -70.0, 70.0, b.tunnel_top + b.tray_t, b.z_rim + 1),  # cable duct through the joint wall
        box(b.x_ti1 - 1, xj + 1, -b.y_in + 0.5, b.y_in - 0.5, b.tunnel_top, b.tunnel_top + b.tray_t + 0.3),  # tray ledge
        box(b.x_ti1 - 1, xj + 1, -80.0, -62.0, b.z_floor + 3.0, b.z_floor + 19.0),    # battery lead pass-through
    ]
    holes += _end_inserts(xa, 1)
    screws, _ = lay.seat_pattern()
    for sy in (1, -1):                                                              # tool access to the rear HAA screws
        for dy, dz in screws:
            holes.append(cyl_x(9.5, b.x_t0 - 1, b.x_ti0 + 1, sy * b.hip_y + dy, dz))
    for y, z in lay.joint_screws():
        holes.append(cyl_x(INS3, xj - 7.0, xj + 0.1, y, z))
    for x, y in lay.TRAY_SCREWS[:2]:
        holes.append(cyl_z(INS3, b.tunnel_top - 8.0, b.tunnel_top + 0.1, x, y))
    for x, y in lay.TRAY_SCREWS[2:]:
        holes.append(cyl_z(INS3, b.tunnel_top - 8.0, b.tunnel_top + 0.1, x, -b.y_in + BLOCK / 2))
    for x, y in lay.lid_screws("rear")[6:]:
        holes.append(cyl_z(INS3, b.z_rim - 6.2, b.z_rim + 0.1, x, y))
    # slotted holes for the (generic) battery adapter: M3 from below
    for dx in (-24.0, 0.0, 24.0):
        for y0 in (-52.0, -16.0, 20.0):
            holes.append(box(lay.BATT_XC + dx - 1.7, lay.BATT_XC + dx + 1.7, y0, y0 + 12.0, b.z_bot - 1, b.z_floor + 1))
    return cut(body, holes)


# ---------------------------------------------------------------------------
# Front tub: electronics bay
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def tub_front():
    xj, xb = b.x_joint, b.x_in
    body = [
        box(xj, xb, -W2, W2, b.z_bot, b.z_floor),
        box(xj, xb, -W2, -b.y_in, b.z_bot, b.z_rim),
        box(xj, xb, b.y_in, W2, b.z_bot, b.z_rim),
        # joint flange lip (U-shaped)
        box(xj, xj + b.joint_lip, -b.y_in, b.y_in, b.z_floor, b.z_floor + BLOCK),
        box(xj, xj + b.joint_lip, -b.y_in, -b.y_in + BLOCK, b.z_floor, b.z_rim),
        box(xj, xj + b.joint_lip, b.y_in - BLOCK, b.y_in, b.z_floor, b.z_rim),
    ]
    body += _end_blocks(xb - b.rear_gap, xb)
    for x, y in lay.hole_xy("power_board"):
        body.append(cyl_z(9.0, b.z_floor, b.z_floor + e.pb_standoff, x, y))
    for x, y in lay.DECK_POSTS:
        body.append(box(x - BLOCK / 2, x + BLOCK / 2, y - BLOCK / 2, y + BLOCK / 2, b.z_floor, b.deck_z))
    for x, y in lay.lid_screws("front")[4:] + lay.lid_screws("rear")[4:6]:
        body += _wall_block(x - BLOCK / 2, x + BLOCK / 2, y, b.z_rim - 8.0, b.z_rim)
    for x, z in lay.RES_HOLES:
        body.append(cyl_y(8.5, -b.y_in, -b.y_in + 2.5, x, z))
    body = fuse(body)

    holes = _end_inserts(xb, -1)
    for y, z in lay.joint_screws():
        holes.append(cyl_x(f.clear_m3, xj - 1, xj + b.joint_lip + 1, y, z))
    for x, y in lay.hole_xy("power_board"):
        holes.append(cyl_z(INS3, b.z_floor + e.pb_standoff - 6.5, b.z_floor + e.pb_standoff + 0.1, x, y))
    for x, y in lay.DECK_POSTS:
        holes.append(cyl_z(INS3, b.deck_z - 7.0, b.deck_z + 0.1, x, y))
    for x, y in lay.lid_screws("front")[4:] + lay.lid_screws("rear")[4:6]:
        holes.append(cyl_z(INS3, b.z_rim - 7.0, b.z_rim + 0.1, x, y))
    for x, z in lay.RES_HOLES:
        holes.append(cyl_y(INS3, -b.y_in - 3.0, -b.y_in + 2.6, x, z))
    # ventilation slots in both side walls (above the deck, next to Pi / hub)
    for sy in (1, -1):
        for i in range(6):
            x = 20.0 + 14.0 * i
            y0, y1 = (b.y_in - 1, W2 + 1) if sy > 0 else (-W2 - 1, -b.y_in + 1)
            if sy < 0 and lay.RES_XC - 36.0 < x < lay.RES_XC + 36.0:
                continue                                   # the pre-charge resistor sits here
            holes.append(box(x - 2.0, x + 2.0, y0, y1, 24.0, 44.0))
    # floor vents under the power board
    for i in range(5):
        holes.append(box(20.0 + 15.0 * i - 2.0, 20.0 + 15.0 * i + 2.0, -25.0, 25.0, b.z_bot - 1, b.z_floor + 1))
    return cut(body, holes)


# ---------------------------------------------------------------------------
# Electronics deck (Pi 5, CAN hub, DC-DC, IMU on purchased hex standoffs)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def deck():
    """Electronics deck.  The main plate stays inside |y| <= DECK_HALF_W so that
    it passes every block on the side walls when lowered in from above; only
    four ears reach the wall, at the posts."""
    z0, z1 = b.deck_z, b.deck_z + b.deck_t
    ye = lay.DECK_HALF_W
    parts = [box(-4.0, 109.0, -ye, ye, z0, z1)]
    for x, y in lay.DECK_POSTS:
        sy = 1.0 if y > 0 else -1.0
        parts.append(box(x - 5.0, x + 4.5, sy * (ye - 1.0), sy * (b.y_in - 0.5), z0, z1))
    body = fuse(parts)
    holes = [
        box(lay.RES_XC - 34.0, lay.RES_XC + 36.0, -ye - 1, -64.0, z0 - 1, z1 + 1),   # right edge: passes the resistor, W11 / W12 come up here
        box(86.0, 111.0, -22.0, 60.0, z0 - 1, z1 + 1),                              # front: CAN / E-stop / USB cables
    ]
    for x, y in lay.DECK_POSTS:
        holes.append(cyl_z(f.clear_m3, z0 - 1, z1 + 1, x, y))
    for name, d in (("rpi5", f.clear_m25), ("can_hub", f.clear_m3), ("dcdc", f.clear_m2), ("imu", f.clear_m25)):
        for x, y in lay.hole_xy(name):
            holes.append(cyl_z(d, z0 - 1, z1 + 1, x, y))
    # cable-tie slots (pairs)
    for x, y in ((40.0, 4.0), (70.0, 4.0), (30.0, -60.0), (72.0, -60.0), (-1.0, 0.0)):
        holes.append(box(x - 2.0, x + 2.0, y - 1.1, y + 1.1, z0 - 1, z1 + 1))
        holes.append(box(x - 2.0, x + 2.0, y + 4.9, y + 7.1, z0 - 1, z1 + 1))
    return cut(body, holes)


# ---------------------------------------------------------------------------
# Cable tray = ceiling of the battery tunnel
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def cable_tray():
    z0, z1 = b.tunnel_top, b.tunnel_top + b.tray_t
    body = box(b.x_t0, b.x_joint, -(b.y_in - 0.5), b.y_in - 0.5, z0, z1)
    lips = [box(b.x_t0, b.x_joint, sy * 66.0 - 1.2, sy * 66.0 + 1.2, z1, z1 + 4.0) for sy in (1, -1)]
    body = fuse([body] + lips)
    holes = [cyl_z(f.clear_m3, z0 - 1, z1 + 1, x, y) for x, y in lay.TRAY_SCREWS[:2]]
    holes += [cyl_z(f.clear_m3, z0 - 1, z1 + 1, x, -b.y_in + BLOCK / 2) for x, y in lay.TRAY_SCREWS[2:]]
    for x in (-90.0, -62.0, -34.0):
        for y in (-48.0, 0.0, 48.0):
            holes.append(box(x - 2.0, x + 2.0, y - 4.1, y - 1.9, z0 - 1, z1 + 1))
            holes.append(box(x - 2.0, x + 2.0, y + 1.9, y + 4.1, z0 - 1, z1 + 1))
    return cut(body, holes)


# ---------------------------------------------------------------------------
# Lids
# ---------------------------------------------------------------------------
def _lid(x0: float, x1: float, part: str):
    body = box(x0, x1, -W2, W2, b.z_rim, b.z_top)
    holes = []
    for x, y in lay.lid_screws(part):
        holes.append(cyl_z(f.clear_m3, b.z_rim - 1, b.z_top + 1, x, y))
        holes.append(cyl_z(6.2, b.z_top - 1.9, b.z_top + 0.1, x, y))
    return body, holes


@lru_cache(maxsize=None)
def lid_front():
    body, holes = _lid(b.lid_split_x, L2, "front")
    pe = lay.LOC["estop"].position
    ex, ey = pe.X, pe.Y
    holes.append(cyl_z(16.2, b.z_rim - 1, b.z_top + 1, ex, ey))
    for i in range(7):                                         # vents above the Pi
        holes.append(box(8.0 + 10.0 * i - 1.5, 8.0 + 10.0 * i + 1.5, -50.0, -8.0, b.z_rim - 1, b.z_top + 1))
    return cut(body, holes)


@lru_cache(maxsize=None)
def lid_rear():
    body, holes = _lid(-L2, b.lid_split_x, "rear")
    return cut(body, holes)


# ---------------------------------------------------------------------------
# Body sub-assembly
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def seat_spacer():
    """Ø30 x 5 spacer between a bulkhead and the HAA output flange (front-left
    instance).  Keeps the bulkhead flat on its outer face for printing."""
    x1 = L2
    body = cyl_x(m.out_d - 0.5, x1, x1 + lg.bulkhead_boss_h, b.hip_y, 0)
    screws, pins = lay.seat_pattern()
    holes = [cyl_x(f.snug_m4, x1 - 1, x1 + lg.bulkhead_boss_h + 1, b.hip_y + dy, dz) for dy, dz in screws]
    holes += [cyl_x(m.out_pin_d, x1 - 1, x1 + lg.bulkhead_boss_h + 1, b.hip_y + dy, dz) for dy, dz in pins]
    holes.append(cyl_x(8.0, x1 - 1, x1 + lg.bulkhead_boss_h + 1, b.hip_y, 0))
    return cut(body, holes)


def seat_spacers() -> list:
    from build123d import Plane, mirror

    s = seat_spacer()
    sr = mirror(s, about=Plane.XZ)
    return [s, sr, Rot(0, 0, 180) * s, Rot(0, 0, 180) * sr]


PRINTED = {
    "bulkhead_front": lambda: bulkhead(),
    "bulkhead_rear": lambda: Rot(0, 0, 180) * bulkhead(),
    "tub_front": tub_front,
    "tub_rear": tub_rear,
    "deck": deck,
    "cable_tray": cable_tray,
    "lid_front": lid_front,
    "lid_rear": lid_rear,
}


def electronics() -> list:
    L = lay.LOC
    return [
        named(L["power_board"] * v.power_board(), "RobStride_PowerBoard"),
        named(L["rpi5"] * v.rpi5(), "RaspberryPi5"),
        named(L["can_hub"] * v.can_hub(), "RobStride_USB_CAN_HUB"),
        named(L["dcdc"] * v.dcdc(), "Pololu_D36V50F5"),
        named(L["imu"] * v.imu(), "BNO085_IMU"),
        named(L["resistor"] * v.resistor50w(), "Precharge_resistor_50W"),
        named(L["adapter"] * v.battery_adapter(), "XGT_adapter"),
        named(L["battery"] * v.battery(), "Makita_BL4040"),
        named(L["fuse"] * v.fuse_holder(), "inline_fuse_holder"),
        named(L["estop"] * v.estop_button(), "E-stop"),
    ]


def body_assembly(with_electronics: bool = True, with_lids: bool = True) -> Compound:
    parts = []
    for name, fn in PRINTED.items():
        if not with_lids and name.startswith("lid"):
            continue
        col = COL["frame2"] if name.startswith("lid") or name in ("deck", "cable_tray") else COL["frame"]
        parts.append(named(Compound(children=[fn()]), name, col))
    for i, sp in enumerate(seat_spacers()):
        parts.append(named(Compound(children=[sp]), f"seat_spacer_{i + 1}", COL["frame2"]))
    if with_electronics:
        parts += electronics()
    return group("body", parts)

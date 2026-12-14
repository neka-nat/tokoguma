"""Simplified envelope models of the purchased parts.

Every model is built in its own natural frame (documented per function) and is
only as detailed as needed for fit checks, harness routing and renders.
"""

from __future__ import annotations

from functools import cache

from build123d import (
    Box,
    Compound,
    Pos,
)

from .geom import (
    COL,
    MIN3,
    box,
    cut,
    cyl_z,
    fuse,
    group,
    hexagon,
    named,
    polar_xy,
)
from .params import P


# ---------------------------------------------------------------------------
# RobStride RS02
# ---------------------------------------------------------------------------
@cache
def rs02() -> Compound:
    """RS02 in motor frame M: flange face at z=0, output toward +z, body -z.

    Connector A points to +x, connector B to -x (both radial, on the rear
    cover step).  M3 mounting holes at 20 deg + k*40 deg.
    """
    m = P.m
    body = cyl_z(m.flange_d, -m.body_len, 0)
    body += cyl_z(m.back_d, -m.total_len, -m.body_len)
    body += cyl_z(m.boss_d, 0, m.boss_h)
    holes = [
        cyl_z(2.5, -m.mount_thread_depth, 0.01, x, y)
        for x, y in polar_xy(m.mount_pcd / 2, m.mount_n, m.mount_hole_phase)
    ]
    holes.append(cyl_z(m.out_d + 1.5, m.boss_h - 1.0, m.boss_h + 0.01))  # groove around the rotor
    body = cut(body, holes)
    # The rotor is smooth. Output fasteners rotate with the moving links.
    rotor = cyl_z(m.out_d, m.boss_h - 1, m.out_h) - cyl_z(m.out_bore_d, m.boss_h - 2, m.out_h + 1)
    conns = []
    for sgn in (1, -1):
        c = box(
            sgn * (m.conn_r - m.conn_depth),
            sgn * m.conn_r,
            -m.conn_w / 2,
            m.conn_w / 2,
            -m.conn_z1,
            -m.conn_z0,
        )
        slot = box(
            sgn * (m.conn_r - 7.0),
            sgn * (m.conn_r + 0.1),
            -m.conn_w / 2 + 1.0,
            m.conn_w / 2 - 1.0,
            -m.conn_z1 + 0.8,
            -m.conn_z0 - 0.8,
        )
        conns.append(c - slot)
    return group(
        "RS02",
        [
            named(body, "RS02_body", COL["motor"]),
            named(rotor, "rotor", COL["rotor"]),
            named(fuse(conns), "RS02_XT30PB(2+2)", COL["conn"]),
        ],
    )


# ---------------------------------------------------------------------------
# PCBs: frame = PCB corner at origin, PCB bottom at z=0, components +z
# ---------------------------------------------------------------------------
def _pcb(size, holes, color, hole_d=3.2):
    b = Pos(0, 0, 0) * Box(size[0], size[1], size[2], align=MIN3)
    b = cut(b, [cyl_z(hole_d, -0.1, size[2] + 0.1, x, y) for x, y in holes])
    return b


@cache
def can_hub() -> Compound:
    """RobStride USB-CAN hub V03 (65 x 55), 5 pluggable 2.54-3P CAN ports on
    the v=0 edge, USB-C on the v=55 edge."""
    e = P.el
    t = e.hub_size[2]
    pcb = named(_pcb(e.hub_size, e.hub_holes, None), "HUB_pcb", COL["pcb"])
    terms = [box(x0, x0 + 9.48, -1.08, 9.02, t, t + 8.1) for x0 in (7.69, 17.67, 27.66, 37.65, 47.63)]
    usb = box(15.91, 24.85, 45.62, 53.43, t, t + 3.25)
    mx = box(28.39, 38.40, 48.47, 53.72, t, t + 3.7)
    mcu = box(39.67, 48.67, 35.47, 44.47, t, t + 1.5)
    return group(
        "RobStride_USB_CAN_HUB",
        [
            pcb,
            named(fuse(terms), "HUB_CAN_terminals_x5", COL["pcb_green"]),
            named(fuse([usb, mx, mcu]), "HUB_USB", COL["motor_face"]),
        ],
    )


HUB_PORTS = {
    f"CAN{i + 1}": ((x0 + 4.74, -1.08, 6.5), (0, -1, 0))
    for i, x0 in enumerate((7.69, 17.67, 27.66, 37.65, 47.63))
}
HUB_PORTS["USB"] = ((20.4, 53.43, 3.2), (0, 1, 0))


@cache
def rpi5() -> Compound:
    """Raspberry Pi 5 with active cooler.  u=x (85, USB/Ethernet on the u=85
    edge, overhanging 3 mm), v=y (56, GPIO header along v=56-3.5)."""
    e = P.el
    t = e.pi_size[2]
    pcb = named(_pcb(e.pi_size, e.pi_holes, None, hole_d=2.7), "PI_pcb", COL["pcb_green"])
    usb = [box(70.0, 88.0, y0, y0 + 13.2, t, t + 16.0) for y0 in (22.4, 40.4)]
    eth = box(66.5, 88.0, 2.2, 18.2, t, t + 13.5)
    gpio = box(7.1, 57.9, 50.0, 55.0, t, t + 8.5)
    usbc = box(6.7, 15.7, -1.2, 6.2, t, t + 3.3)
    hdmi = [box(x0, x0 + 6.6, -1.0, 6.5, t, t + 3.0) for x0 in (22.5, 35.9)]
    cooler = box(12.0, 62.0, 9.0, 47.0, t + 1.0, t + 10.0)
    return group(
        "RaspberryPi5",
        [
            pcb,
            named(fuse(usb + [eth]), "PI_USB_ETH", COL["motor_face"]),
            named(fuse([gpio, usbc] + hdmi), "PI_headers", COL["conn_black"]),
            named(cooler, "PI_active_cooler", COL["rotor"]),
        ],
    )


PI_PORTS = {
    "USB2": ((88.0, 47.0, 9.0), (1, 0, 0)),
    "USB3": ((88.0, 29.0, 9.0), (1, 0, 0)),
    "GPIO_5V": ((9.0, 52.5, 10.1), (0, 0, 1)),
    "GPIO_I2C": ((12.0, 52.5, 10.1), (0, 0, 1)),
}


@cache
def imu() -> Compound:
    """Adafruit BNO085 breakout (#4754), 25.6 x 22.7."""
    e = P.el
    t = e.imu_size[2]
    pcb = named(_pcb(e.imu_size, e.imu_holes, None, hole_d=2.5), "IMU_pcb", COL["pcb_black"])
    chip = box(10.2, 15.4, 9.4, 13.2, t, t + 1.2)
    qt = fuse([box(0.2, 4.6, 8.3, 14.3, t, t + 3.0), box(21.0, 25.4, 8.3, 14.3, t, t + 3.0)])
    return group(
        "BNO085_IMU",
        [pcb, named(chip, "IMU_chip", COL["motor_face"]), named(qt, "IMU_qwiic", COL["conn_black"])],
    )


def bearing(d: float, D: float, B: float) -> Compound:
    """Deep-groove ball bearing, axis z, centred on the origin."""
    ring = cyl_z(D, -B / 2, B / 2) - cyl_z(d, -B / 2 - 0.1, B / 2 + 0.1)
    return named(ring, f"bearing_{d:g}x{D:g}x{B:g}", COL["steel"])


def hex_bolt(d: float, length: float, head_af: float, head_k: float) -> Compound:
    """Hex bolt along +z: underside of the head at z=0, head toward -z."""
    return named(
        cyl_z(d, 0, length) + hexagon(head_af, head_k, -head_k), f"hex_bolt_M{d:g}x{length:g}", COL["steel"]
    )

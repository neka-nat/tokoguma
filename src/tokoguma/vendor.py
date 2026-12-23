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


PI_GPIO_SPACER = 2.54
PI_SOCKET_HEIGHT = 15.24
PD_PITCH = 17.6  # Yahboom dual USB-C adapter, plug centre to centre
PD_SIZE = (65, 56, 1.6)
PD_INPUT = (12.5, 56, 6.8)  # KF301 two-way input, position to check on sample
PI_C = (11.2, -1.2, 3.1)


@cache
def pi_pd():
    """YB-MPP01-V1.0. Board and supplied bridge in the lower PCB frame.

    Dimensions from the outline and hole drawing. Component envelopes and
    lead protrusion are fit gauges, to be checked with the purchased kit.
    """
    t = PD_SIZE[2]
    x, y, z = PI_C
    regulator = [
        named(_pcb(PD_SIZE, P.el.pi_holes, None, hole_d=2.7), "PD_pcb", COL["pcb_black"]),
        named(box(7.4, 17.6, 46, 56, t, 12.1), "PD_KF301", COL["pcb"]),
        named(box(20, 27, 48, 56, t, 9.6), "PD_XH", COL["motor_face"]),
        named(box(41, 57.6, 48.7, 61.72, t, 11), "PD_switch", COL["conn_black"]),
        named(box(43, 57.8, 0, 9.4, t, 8.4), "PD_spare", COL["brass"]),
        named(box(16.6, 28, 0, 8, t, 8.2), "PD_PH", COL["motor_face"]),
        named(box(28.8, 38.5, 0, 14, t, 13.8), "PD_dc_out", COL["conn_black"]),
        named(box(29, 39, 42, 56, t, 13.8), "PD_dc_in", COL["conn_black"]),
        named(box(0, 65, 14.1, 41.8, t, 11.5), "PD_components", COL["pcb_black"]),
        named(box(x - 4.5, x + 4.5, y, 6, t, 4.8), "PD_C", COL["motor_face"]),
        named(fuse([box(9.5, 55.5, v, v + 6, -3, 0) for v in (2, 48)]), "PD_tails", COL["steel"]),
    ]
    # The mating portions stop at each connector face. Include both plug
    # backs and the 10 x 26 mm interposer, without modelling USB contacts.
    a = y - 7
    bridge = [box(x - 4.2, x + 4.2, a, y, c - 1.25, c + 1.25) for c in (z, z + PD_PITCH)]
    b = z + PD_PITCH / 2
    bridge.append(box(x - 5, x + 5, a - 1.6, a, b - 13, b + 13))
    return group("Pi_PD", [*regulator, named(fuse(bridge), "PD_USB_C_bridge", COL["pcb_green"])])


def pi_socket():
    """Molex 90142-0040 envelope on the Pi spacer, locking rib on the board-edge side."""
    t = P.el.pi_size[2] + PI_GPIO_SPACER
    return named(box(7.1, 57.9, 49.4, 57.12, t, t + PI_SOCKET_HEIGHT), "90142-0040", COL["conn_black"])


@cache
def rpi5() -> Compound:
    """Raspberry Pi 5 with active cooler.  u=x (85, USB/Ethernet on the u=85
    edge, overhanging 3 mm), v=y (56, GPIO header along v=56-3.5)."""
    e = P.el
    t = e.pi_size[2]
    pcb = named(_pcb(e.pi_size, e.pi_holes, None, hole_d=2.7), "PI_pcb", COL["pcb_green"])
    usb = [box(70.0, 88.0, y0, y0 + 13.2, t, t + 16.0) for y0 in (22.4, 40.4)]
    eth = box(66.5, 88.0, 2.2, 18.2, t, t + 13.5)
    # Mated header. The posts above the spacer are inside the shared socket.
    gpio = box(7.1, 57.9, 49.96, 55.04, t, t + PI_GPIO_SPACER)
    usbc = box(6.7, 15.7, PI_C[1], 6.2, t, t + 3.3)
    sd = box(2.2, 17.5, 22, 35, -1.5, 0)
    hdmi = [box(x0, x0 + 6.6, -1.0, 6.5, t, t + 3.0) for x0 in (22.5, 35.9)]
    cooler = box(12.0, 62.0, 9.0, 47.0, t + 1.0, t + 10.0)
    return group(
        "RaspberryPi5",
        [
            pcb,
            named(fuse(usb + [eth]), "PI_USB_ETH", COL["motor_face"]),
            named(fuse([gpio, usbc] + hdmi), "PI_headers", COL["conn_black"]),
            named(cooler, "PI_active_cooler", COL["rotor"]),
            named(sd, "PI_microSD", COL["conn_black"]),
        ],
    )


PI_PORTS = {
    "USB2": ((88.0, 47.0, 5.4), (1, 0, 0)),
    "USB3": ((88.0, 29.0, 9.0), (1, 0, 0)),
    "USB_C": (PI_C, (0, -1, 0)),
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

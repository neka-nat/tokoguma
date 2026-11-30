"""Simplified envelope models of the purchased parts.

Every model is built in its own natural frame (documented per function) and is
only as detailed as needed for fit checks, harness routing and renders.
"""

from __future__ import annotations

import math
from functools import lru_cache

from build123d import Align, Box, Compound, Cylinder, Pos, Rot, Sphere, Torus, fillet, Axis

from .geom import COL, MIN3, TO_X, TO_Y, box, cut, cyl, cyl_x, cyl_y, cyl_z, fuse, group, hexagon, named, polar_xy
from .params import P


# ---------------------------------------------------------------------------
# RobStride RS02
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def rs02() -> Compound:
    """RS02 in motor frame M: flange face at z=0, output toward +z, body -z.

    Connector A points to +x, connector B to -x (both radial, on the rear
    cover step).  M3 mounting holes at 20 deg + k*40 deg.
    """
    m = P.m
    body = cyl_z(m.flange_d, -m.body_len, 0)
    body += cyl_z(m.back_d, -m.total_len, -m.body_len)
    body += cyl_z(m.boss_d, 0, m.boss_h)
    holes = [cyl_z(2.5, -m.mount_thread_depth, 0.01, x, y) for x, y in polar_xy(m.mount_pcd / 2, m.mount_n, m.mount_hole_phase)]
    holes.append(cyl_z(m.out_d + 1.5, m.boss_h - 1.0, m.boss_h + 0.01))  # groove around the rotor
    body = cut(body, holes)
    # cooling-fin grooves suggestion (visual only): shallow ring
    rotor = cyl_z(m.out_d, m.boss_h - 1.0, m.out_h)
    rholes = [cyl_z(3.3, m.out_h - m.out_thread_depth, m.out_h + 0.01, x, y) for x, y in polar_xy(m.out_pcd / 2, m.out_n, m.out_hole_phase)]
    rholes += [cyl_z(m.out_pin_d, m.out_h - m.out_pin_depth, m.out_h + 0.01, x, y) for x, y in polar_xy(m.out_pcd / 2, 3, m.out_pin_phase)]
    rholes.append(cyl_z(m.out_bore_d, m.out_h - 4.0, m.out_h + 0.01))
    rotor = cut(rotor, rholes)
    conns = []
    for sgn in (1, -1):
        c = box(sgn * (m.conn_r - m.conn_depth), sgn * m.conn_r, -m.conn_w / 2, m.conn_w / 2, -m.conn_z1, -m.conn_z0)
        slot = box(sgn * (m.conn_r - 7.0), sgn * (m.conn_r + 0.1), -m.conn_w / 2 + 1.0, m.conn_w / 2 - 1.0, -m.conn_z1 + 0.8, -m.conn_z0 - 0.8)
        conns.append(c - slot)
    return group(
        "RS02",
        [
            named(body, "RS02_body", COL["motor"]),
            named(rotor, "RS02_output", COL["rotor"]),
            named(fuse(conns), "RS02_XT30PB(2+2)", COL["conn"]),
        ],
    )


def rs02_envelope(clear: float = 0.0) -> Compound:
    """Solid keep-out of the motor (optionally grown radially) for clash tests."""
    m = P.m
    body = cyl_z(m.flange_d + 2 * clear, -m.body_len, 0)
    body += cyl_z(m.back_d + 2 * clear, -m.total_len - clear, -m.body_len)
    return body


# ---------------------------------------------------------------------------
# Connectors / plugs (cable side)
# ---------------------------------------------------------------------------
def xt30_2p2_plug() -> Compound:
    """AMASS XT30(2+2)-F cable plug.  Frame: mating face at origin, plug body
    toward +x (away from the socket), width along y, thickness along z."""
    return named(box(-6.5, 5.5, -6.2, 6.2, -2.2, 2.2), "XT30(2+2)-F", COL["conn"])


# ---------------------------------------------------------------------------
# PCBs: frame = PCB corner at origin, PCB bottom at z=0, components +z
# ---------------------------------------------------------------------------
def _pcb(size, holes, color, hole_d=3.2):
    b = Pos(0, 0, 0) * Box(size[0], size[1], size[2], align=MIN3)
    b = cut(b, [cyl_z(hole_d, -0.1, size[2] + 0.1, x, y) for x, y in holes])
    return b


@lru_cache(maxsize=None)
def power_board() -> Compound:
    """RobStride power supply board V1.3 (90 x 110).  u=x (90), v=y (110).

    XT60 battery input on the u=0 edge, 4 x XT30 branch outputs on the u=90
    edge, aux 5/12/24 V outputs (Micro-Fit style) on the u=0 edge.
    """
    e = P.el
    t = e.pb_size[2]
    pcb = named(_pcb(e.pb_size, e.pb_holes, None), "PB_pcb", COL["pcb_black"])
    caps = [cyl_z(12.5, t, t + 14.56, x, y) for x, y in ((68.2, 42.3), (68.2, 59.7), (68.2, 77.1), (68.2, 94.5), (22.6, 54.6), (37.2, 101.4))]
    misc = [
        box(36.1, 48.7, 33.3, 46.7, t, t + 6.5),      # 24 V inductor
        box(31.6, 43.2, 71.2, 92.1, t, t + 2.3),      # MOSFETs
        box(20.0, 28.7, 22.1, 30.8, t, t + 3.0),      # buzzer
        box(2.9, 10.9, 48.8, 57.3, -3.95, 0),         # bottom inductors
        box(11.1, 19.6, 19.0, 27.0, -3.95, 0),
    ]
    xt60 = named(box(0.2, 18.3, 82.0, 97.5, t - 1.4, t + 8.1), "PB_XT60PW-M", COL["conn"])
    xt30 = [box(75.8, 89.75, y0, y0 + 13.3, t - 0.4, t + 5.0) for y0 in (37.43, 53.87, 70.31, 86.75)]
    aux = [box(0.14, 11.5, y0, y0 + 13.65, t, t + 5.64) for y0 in (12.75, 28.37, 43.99)]
    pre = box(0.46, 12.46, 62.18, 78.62, t, t + 12.4)
    estop = box(56.88, 67.48, 0.7, 8.2, t, t + 10.1)
    can = box(73.15, 78.91, 0.49, 5.49, t, t + 4.35)
    usb = box(11.37, 20.31, -0.12, 7.69, t, t + 3.25)
    fan = box(38.02, 48.18, 2.19, 7.99, t, t + 11.7)
    return group(
        "RobStride_PowerBoard",
        [
            pcb,
            named(fuse(caps + misc), "PB_components", COL["conn_black"]),
            xt60,
            named(fuse(xt30), "PB_XT30PW-M_x4", COL["conn"]),
            named(fuse(aux), "PB_aux_5V_12V_24V", COL["conn_black"]),
            named(fuse([pre, estop]), "PB_terminals", COL["pcb_green"]),
            named(fuse([can, usb, fan]), "PB_small_conn", COL["motor_face"]),
        ],
    )


# connector reference points of the power board in its own frame
# (position of the mating face centre, unit direction pointing away from board)
PB_PORTS = {
    "BAT": ((0.2, 89.8, 5.0), (-1, 0, 0)),
    "M1": ((89.75, 44.1, 3.9), (1, 0, 0)),
    "M2": ((89.75, 60.5, 3.9), (1, 0, 0)),
    "M3": ((89.75, 77.0, 3.9), (1, 0, 0)),
    "M4": ((89.75, 93.4, 3.9), (1, 0, 0)),
    "12V": ((0.14, 19.6, 4.4), (-1, 0, 0)),
    "24V": ((0.14, 35.2, 4.4), (-1, 0, 0)),
    "5V": ((0.14, 50.8, 4.4), (-1, 0, 0)),
    "PRE": ((0.46, 70.4, 8.0), (-1, 0, 0)),
    "ESTOP": ((62.2, 0.7, 7.0), (0, -1, 0)),
    "CAN": ((76.0, 0.49, 3.8), (0, -1, 0)),
}


@lru_cache(maxsize=None)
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


HUB_PORTS = {f"CAN{i + 1}": ((x0 + 4.74, -1.08, 6.5), (0, -1, 0)) for i, x0 in enumerate((7.69, 17.67, 27.66, 37.65, 47.63))}
HUB_PORTS["USB"] = ((20.4, 53.43, 3.2), (0, 1, 0))


@lru_cache(maxsize=None)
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


@lru_cache(maxsize=None)
def dcdc() -> Compound:
    """Pololu D36V50F5 5 V / 5.5 A step-down regulator (25.4 x 25.4)."""
    e = P.el
    t = e.dcdc_size[2]
    pcb = named(_pcb(e.dcdc_size, e.dcdc_holes, None, hole_d=2.18), "DCDC_pcb", COL["pcb_green"])
    parts = fuse([box(1.0, 11.0, 6.0, 17.0, t, t + 6.1), cyl_z(6.3, t, t + 6.1, 14.5, 20.5), cyl_z(6.3, t, t + 6.1, 21.0, 15.0)])
    return group("Pololu_D36V50F5", [pcb, named(parts, "DCDC_components", COL["conn_black"])])


DCDC_PORTS = {"VIN": ((8.9, 2.5, 0.0), (0, 0, -1)), "VOUT": ((16.5, 2.5, 0.0), (0, 0, -1))}


@lru_cache(maxsize=None)
def imu() -> Compound:
    """Adafruit BNO085 breakout (#4754), 25.6 x 22.7."""
    e = P.el
    t = e.imu_size[2]
    pcb = named(_pcb(e.imu_size, e.imu_holes, None, hole_d=2.5), "IMU_pcb", COL["pcb_black"])
    chip = box(10.2, 15.4, 9.4, 13.2, t, t + 1.2)
    qt = fuse([box(0.2, 4.6, 8.3, 14.3, t, t + 3.0), box(21.0, 25.4, 8.3, 14.3, t, t + 3.0)])
    return group("BNO085_IMU", [pcb, named(chip, "IMU_chip", COL["motor_face"]), named(qt, "IMU_qwiic", COL["conn_black"])])


@lru_cache(maxsize=None)
def resistor50w() -> Compound:
    """50 W aluminium-housed resistor (RX24 class). Frame: base centre."""
    L, W, H = P.el.res_size
    body = box(-L / 2, L / 2, -W / 2 + 6, W / 2 - 6, 0, H)
    feet = box(-L / 2 + 4, L / 2 - 4, -W / 2, W / 2, 0, 2.5)
    px, py = P.el.res_hole_pitch
    feet = cut(feet, [cyl_z(3.3, -0.1, 3, sx * px / 2, sy * py / 2) for sx in (-1, 1) for sy in (-1, 1)])
    lugs = fuse([box(-L / 2 - 9, -L / 2, -2, 2, H / 2 - 0.5, H / 2 + 0.5), box(L / 2, L / 2 + 9, -2, 2, H / 2 - 0.5, H / 2 + 0.5)])
    return group("Precharge_resistor_50W", [named(body + feet, "RES_body", COL["brass"]), named(lugs, "RES_lugs", COL["steel"])])


# ---------------------------------------------------------------------------
# Battery
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def battery() -> Compound:
    """Makita BL4040 (40Vmax XGT).  Frame: slide direction = +x (length 133),
    width along y (centred), z=0 at the rail/terminal face, body toward +z.
    (The pack is mounted upside-down on the floor-mounted adapter.)"""
    L, W, H = P.el.batt_size
    body = box(0, L, -W / 2, W / 2, 6.0, H)
    rail = box(18, L - 6, -31, 31, 0, 6.0)
    latch = box(L - 0.5, L + 2.0, -18, 18, 14, 34)
    body = fillet(body.edges().filter_by(Axis.X), 6.0)
    return group("Makita_BL4040", [named(body + rail, "BATT_body", COL["batt"]), named(latch, "BATT_latch", COL["conn"])])


@lru_cache(maxsize=None)
def battery_adapter() -> Compound:
    """Generic third-party XGT power take-off adapter (envelope).  Frame:
    x = slide direction, y centred, z=0 at the mounting face, battery side +z."""
    L, W, H = P.el.adapter_size
    plate = box(0, L, -W / 2, W / 2, 0, H - 6.0)
    rails = fuse([box(6, L - 4, sy * 33 - 3, sy * 33 + 3, H - 6.0, H) for sy in (-1, 1)])
    term = box(L - 22, L - 6, -16, 16, H - 6.0, H)
    return group("XGT_adapter", [named(plate + rails, "ADP_body", COL["conn_black"]), named(term, "ADP_terminals", COL["brass"])])


# ---------------------------------------------------------------------------
# Mechanical hardware
# ---------------------------------------------------------------------------
def bearing(d: float, D: float, B: float) -> Compound:
    """Deep-groove ball bearing, axis z, centred on the origin."""
    ring = cyl_z(D, -B / 2, B / 2) - cyl_z(d, -B / 2 - 0.1, B / 2 + 0.1)
    return named(ring, f"bearing_{d:g}x{D:g}x{B:g}", COL["steel"])


def rod_end(size: float = 6.0) -> Compound:
    """Female-thread rod end (ISO 12240-4 K series, size 6).  Frame: ball
    centre at origin, hole axis along y, threaded body toward +x."""
    lg = P.leg
    head = cyl_y(2 * lg.rod_end_head_r - 1.0, -lg.rod_end_c1 / 2, lg.rod_end_c1 / 2)
    ball = cyl_y(12.7, -lg.rod_ball_w / 2, lg.rod_ball_w / 2)
    body = cyl_x(10.0, 7.0, lg.rod_end_h)
    hole = cyl_y(size, -lg.rod_ball_w, lg.rod_ball_w)
    return named(head + ball + body - hole, "rod_end_M6", COL["steel"])


def push_rod(length: float) -> Compound:
    """Complete push rod: 2 rod ends + M6 stud + 2 jam nuts.  Frame: first eye
    at origin, second eye at (length, 0, 0), eye axes along y."""
    lg = P.leg
    e1 = rod_end()
    e2 = Pos(length, 0, 0) * (Rot(0, 0, 180) * rod_end())
    stud = named(cyl_x(6.0, lg.rod_end_h - 10.0, length - lg.rod_end_h + 10.0), "M6_stud", COL["steel"])
    nuts = fuse([Pos(lg.rod_end_h, 0, 0) * (TO_X * hexagon(10, 3.6)), Pos(length - lg.rod_end_h - 3.6, 0, 0) * (TO_X * hexagon(10, 3.6))])
    return group("push_rod", [e1, e2, stud, named(nuts, "M6_jam_nuts", COL["steel"])])


def hex_bolt(d: float, length: float, head_af: float, head_k: float) -> Compound:
    """Hex bolt along +z: underside of the head at z=0, head toward -z."""
    return named(cyl_z(d, 0, length) + hexagon(head_af, head_k, -head_k), f"hex_bolt_M{d:g}x{length:g}", COL["steel"])


def shcs(d: float, length: float) -> Compound:
    """Socket head cap screw along +z, underside of head at z=0."""
    hd, hk = {3: (5.5, 3.0), 4: (7.0, 4.0), 5: (8.5, 5.0), 6: (10.0, 6.0), 8: (13.0, 8.0)}[int(d)]
    return named(cyl_z(d, 0, length) + cyl_z(hd, -hk, 0), f"SHCS_M{d:g}x{length:g}", COL["steel"])


def rubber_foot() -> Compound:
    """Hemispherical rubber bumper with M6 stud.  Frame: mounting face at
    z=0, rubber toward -z, stud toward +z."""
    lg = P.leg
    r = lg.foot_r
    rubber = cyl_z(2 * r, -(lg.foot_len - r), 0) + Pos(0, 0, -(lg.foot_len - r)) * (Sphere(r) - box(-r, r, -r, r, 0, r))
    stud = cyl_z(6.0, 0, 12.0)
    return group("rubber_foot", [named(rubber, "foot_rubber", COL["rubber"]), named(stud, "foot_stud_M6", COL["steel"])])


def estop_button() -> Compound:
    """Ø16 mm panel-mount emergency-stop push button.  Frame: panel outer face
    at z=0, mushroom head +z, body -z."""
    head = cyl_z(24.0, 2.0, 16.0)
    bezel = cyl_z(19.0, 0, 2.0)
    body = cyl_z(15.8, -28.0, 0)
    return group("E-stop_16mm", [named(head, "ESTOP_head", COL["cable_pwr"]), named(bezel + body, "ESTOP_body", COL["conn_black"])])


def fuse_holder() -> Compound:
    """Inline blade-fuse holder (ATC/ATO) envelope. Frame: centred, along x."""
    return named(box(-17, 17, -6, 6, -11, 11), "inline_fuse_holder_40A", COL["conn_black"])

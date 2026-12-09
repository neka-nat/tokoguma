"""Placement of the purchased electronics inside the body (body frame B).

Everything that needs to agree between the printed parts, the assembly and the
harness router (mounting-hole positions, connector ports) is derived here.
"""

from __future__ import annotations

from build123d import Location, Pos, Rot, Vector

from . import vendor as v
from .geom import frame
from .params import P

b, e = P.body, P.el

# --- locations (model frame -> body frame) ---------------------------------
PB_X0, PB_Y0 = 104.0, -45.0                     # board corner (u=0, v=0); u -> +y, v -> -x
RES_XC = 46.0                                   # pre-charge resistor centre (right wall); clear of the rear deck ear
LOC = {
    "power_board": Pos(PB_X0, PB_Y0, b.z_floor + e.pb_standoff) * Rot(0, 0, 90),
    "rpi5": Pos(-2.0, -55.0, b.deck_z + b.deck_t + 6.0),
    "can_hub": Pos(85.0, 7.0, b.deck_z + b.deck_t + 6.0) * Rot(0, 0, 90),
    "dcdc": Pos(2.0, 8.0, b.deck_z + b.deck_t + 4.0),          # next to the Pi GPIO header (short 5 V lead)
    "imu": Pos(-2.0, 40.0, b.deck_z + b.deck_t + 5.0),
    "resistor": frame((RES_XC, -b.y_in + 2.5, 6.0), x_dir=(1, 0, 0), z_dir=(0, 1, 0)),
    "estop": Pos(60.0, 30.0, b.z_top),
}
# battery stack in the tunnel (battery slides along -y, rails down)
BATT_XC = 0.5 * (b.x_ti0 + b.x_ti1)
BATT_Y_LEAD = -53.0
ADAPTER_BASE_T = e.adapter_size[2] - 6.0
LOC["adapter"] = frame((BATT_XC, BATT_Y_LEAD - 4.0, b.z_floor), x_dir=(0, 1, 0), z_dir=(0, 0, 1))
LOC["battery"] = frame((BATT_XC, BATT_Y_LEAD, b.z_floor + ADAPTER_BASE_T), x_dir=(0, 1, 0), z_dir=(0, 0, 1))
LOC["fuse"] = Pos(BATT_XC, -71.0, b.z_floor + 11.5)

STANDOFF = {"rpi5": 6.0, "can_hub": 6.0, "dcdc": 4.0, "imu": 5.0}
HOLES = {"power_board": e.pb_holes, "rpi5": e.pi_holes, "can_hub": e.hub_holes, "dcdc": e.dcdc_holes, "imu": e.imu_holes}


def world(name: str, pt) -> tuple[float, float, float]:
    p = LOC[name] * Pos(*pt)
    return (p.position.X, p.position.Y, p.position.Z)


def world_dir(name: str, d) -> tuple[float, float, float]:
    o = LOC[name] * Pos(0, 0, 0)
    p = LOC[name] * Pos(*d)
    return (round(p.position.X - o.position.X, 6), round(p.position.Y - o.position.Y, 6), round(p.position.Z - o.position.Z, 6))


def hole_xy(name: str) -> list[tuple[float, float]]:
    """Mounting-hole positions of a board in body x/y."""
    return [world(name, (hx, hy, 0.0))[:2] for hx, hy in HOLES[name]]


def ports() -> dict:
    """Connector mouth positions and outward directions in the body frame."""
    out = {}
    for prefix, name, table in (("PB", "power_board", v.PB_PORTS), ("HUB", "can_hub", v.HUB_PORTS), ("PI", "rpi5", v.PI_PORTS), ("DCDC", "dcdc", v.DCDC_PORTS)):
        for key, (pt, d) in table.items():
            out[f"{prefix}_{key}"] = (world(name, pt), world_dir(name, d))
    out["IMU_QT"] = (world("imu", (0.2, 11.3, 3.0)), world_dir("imu", (-1, 0, 0)))
    out["ADAPTER"] = ((BATT_XC, BATT_Y_LEAD - 4.0, b.z_floor + 9.0), (0, -1, 0))
    out["ESTOP"] = ((60.0, 30.0, b.z_top - 30.0), (0, 0, -1))
    out["RES_A"] = ((RES_XC - 30.0, -b.y_in + 10.0, 6.0), (-1, 0, 0))
    out["RES_B"] = ((RES_XC + 30.0, -b.y_in + 10.0, 6.0), (1, 0, 0))
    return out


def seat_pattern() -> tuple[list, list]:
    """(screw, pin) offsets (dy, dz) of the HAA output pattern on a bulkhead."""
    import math

    m = P.m
    r = m.out_pcd / 2
    screws = [(r * math.sin(math.radians(m.out_hole_phase + 60 * k)), r * math.cos(math.radians(m.out_hole_phase + 60 * k))) for k in range(6)]
    pins = [(r * math.sin(math.radians(m.out_pin_phase + 120 * k)), r * math.cos(math.radians(m.out_pin_phase + 120 * k))) for k in range(3)]
    return screws, pins


# fastener positions shared between mating printed parts ---------------------
def bulkhead_screws() -> list[tuple[float, float]]:
    """(y, z) of the M3 screws joining a bulkhead to the tub end."""
    yi, zf, zr = b.y_in - 4.5, b.z_floor + 4.5, b.z_rim - 4.5
    return [(-yi, zf), (yi, zf), (-yi, zr), (yi, zr), (0.0, zf), (-yi, 20.0), (yi, 20.0)]


def joint_screws() -> list[tuple[float, float]]:
    """(y, z) of the M3 screws joining the front tub to the rear tub."""
    yi = b.y_in - 4.5
    return [(-60.0, b.z_floor + 4.5), (0.0, b.z_floor + 4.5), (60.0, b.z_floor + 4.5), (-yi, -10.0), (yi, -10.0), (-yi, 30.0), (yi, 30.0)]


def lid_screws(part: str) -> list[tuple[float, float]]:
    """(x, y) of the M3 lid screws; part = 'front' | 'rear'."""
    yi = b.y_in - 4.5
    xb = 0.5 * b.length - 4.0
    if part == "front":
        return [(xb, -70.0), (xb, -20.0), (xb, 20.0), (xb, 70.0), (50.0, -yi), (50.0, yi), (27.0, -yi), (27.0, yi)]
    return [(-xb, -70.0), (-xb, -20.0), (-xb, 20.0), (-xb, 70.0), (b.x_joint + 5.0, -yi), (b.x_joint + 5.0, yi), (b.x_t0 - 5.0, -yi), (b.x_t0 - 5.0, yi)]


# Deck posts: nothing may overhang them (lid-screw blocks, bulkhead-screw blocks,
# resistor), otherwise the deck cannot be lowered in from above.
DECK_POSTS = [(4.0, -(b.y_in - 4.5)), (4.0, b.y_in - 4.5), (103.0, -(b.y_in - 4.5)), (103.0, b.y_in - 4.5)]
DECK_HALF_W = 72.0          # main deck plate: clear of every block on the side walls
TRAY_SCREWS = [(b.x_ti1 + 4.0, -40.0), (b.x_ti1 + 4.0, 40.0), (-90.0, -(b.y_in - 4.5)), (-34.0, -(b.y_in - 4.5))]
RES_HOLES = [(RES_XC + sx * e.res_hole_pitch[0] / 2, 6.0 + sz * e.res_hole_pitch[1] / 2) for sx in (-1, 1) for sz in (-1, 1)]

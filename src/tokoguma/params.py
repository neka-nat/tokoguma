"""Body and joint datums (units: mm, deg, kg).

Frames
------
Body frame  B : x forward, y left, z up.  Origin = midpoint of the four hip
                centres, at the height of the HAA (abduction) axes.
Hip frame   H : attached to a *left-type* leg module.  Origin = intersection of
                the HAA axis (x_H) and the HFE/KFE axis (y_H).  y_H points
                outboard, z_H up.  Right-type modules are mirror images (XZ).
Motor frame M : origin at the centre of the mounting (flange) face, +z toward
                the output flange, +x along connector "A" (see vendor.rs02).
"""

from __future__ import annotations

import math
from dataclasses import dataclass


# --------------------------------------------------------------------------
# Purchased actuator: RobStride RS02 (dimensions measured from the official
# STEP file RS02-20261030.stp and the 2026-10 specification sheet)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class RS02:
    flange_d: float = 78.5      # outer diameter of body / mounting flange
    body_len: float = 28.0      # flange face -> rear face of the Ø78.5 body
    back_d: float = 65.0        # rear cover diameter
    back_len: float = 13.5      # rear cover length
    boss_d: float = 43.0        # stationary register boss (0/-0.1)
    boss_h: float = 3.5         # ... protrusion from the flange face
    out_d: float = 30.0         # rotating output flange diameter
    out_h: float = 4.0          # output face height above the flange face
    out_pcd: float = 24.0       # 6 x M4 (depth 6) + 3 x Ø4 pin holes
    out_n: int = 6
    out_thread_depth: float = 6.0
    out_pin_d: float = 4.0
    out_pin_depth: float = 5.5
    out_bore_d: float = 12.5
    mount_pcd: float = 73.0     # 9 x M3 depth 8 on the flange face
    mount_n: int = 9
    mount_thread_depth: float = 8.0
    mount_hole_phase: float = 20.0   # first M3 hole, deg from connector A
    out_hole_phase: float = 30.0     # first M4 hole (rotor at mechanical zero)
    out_pin_phase: float = 60.0
    conn_r: float = 35.0        # radius of the connector mouth
    conn_z0: float = 30.8       # connector body, distance behind flange face
    conn_z1: float = 36.0
    conn_w: float = 13.5        # tangential width of the XT30PB(2+2) housing
    conn_depth: float = 12.0    # radial depth of the housing
    mass: float = 0.418
    peak_torque: float = 17.0   # N.m
    rated_torque: float = 7.0   # N.m (with 150x150 Al heat sink)

    @property
    def total_len(self) -> float:
        return self.body_len + self.back_len

    @property
    def conn_zc(self) -> float:
        return 0.5 * (self.conn_z0 + self.conn_z1)


# --------------------------------------------------------------------------
# Fasteners / printing rules
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Fastener:
    clear_m3: float = 3.4
    clear_m8: float = 8.4
    # tight (locating) screw holes for the actuator output pattern
    snug_m4: float = 4.1
    # socket-head cap screw head (d, k)
    shcs_m4: tuple = (7.0, 4.0)
    # plain washers (d_out, t)
    washer_m4: tuple = (8.0, 0.8)
    # heat-set inserts: printed hole diameter, insert length.  Tapered brass
    # inserts of the ruthex / CNC Kitchen type: M3x5.7 has an outer diameter of
    # 4.6 mm and wants a 4.0 mm hole (M6x12.7: OD ~8.6, hole 8.0, see shank_blank()).
    insert_m3: tuple = (4.0, 5.7)


# --------------------------------------------------------------------------
# Leg module (left type, hip frame H)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Leg:
    # link lengths
    l_thigh: float = 180.0
    l_shank: float = 180.0
    crank_r: float = 40.0            # crank / shank-lever radius (parallelogram)
    knee_min: float = 40.0           # IK clipping only. See motion.py for the sampled poses.
    knee_max: float = 140.0

    # --- stack along the HFE axis (y_H), all absolute coordinates ---------
    y_min_flange: float = 41.5       # M_in (HFE motor) mounting face, faces +y
    ring_t: float = 5.0              # motor ring plates P_in / P_out
    thigh_y0: float = 48.5           # thigh inboard face
    thigh_t: float = 18.0            # thigh thickness at the hub / arm
    knee_lug_t: float = 18.0         # thigh lug at the knee (2 x 608ZZ + 4 mm spacer)
    crank_y0: float = 68.0           # crank inboard face
    crank_t: float = 9.0
    rod_ball_w: float = 9.0          # rod-end ball width (size 6)
    rod_washer_t: float = 1.6        # 6.4 mm ID washer between ball and crank/lever face
    cheek_in_t: float = 6.5          # shank fork cheeks
    fork_shim: float = 0.5           # shim ring, inboard side of the knee
    fork_shim_out: float = 1.5       # washer, outboard side (aligns lever and crank faces)
    gap_crank_ring: float = 1.5

    # --- stack along x_H (HAA axis) ----------------------------------------
    gap_min_haa: float = 2.75        # clearance M_in body <-> HAA motor rear
    haa_ring_t: float = 5.0          # plate R that carries the HAA motor
    bulkhead_boss_h: float = 5.0     # M01 projection at the bulkhead

    # --- yoke structure ------------------------------------------------------
    roof_z: float = 40.5             # inner face of the roof / floor strips
    roof_t: float = 4.0
    roof_y0: float = 13.5            # strips start outboard of the rear covers
    yoke_front_x: float = 44.0       # front edge of P_in / roof
    haa_disc_r: float = 44.0         # R is a disc of this radius + outboard ext.
    ring_or: float = 43.5            # outer radius of the motor ring plates
    shell_ir: float = 52.0           # bridge shell (over the crank)
    shell_t: float = 4.5
    shell_a0: float = 40.0           # shell spans a0..180-a0 deg (push rod sweeps below)
    bridge_bolt_r: float = 57.5
    bridge_bolt_angles: tuple = (46.0, 62.0, 79.0, 101.0, 118.0, 134.0)
    bridge_insert_angles: tuple = (46.0, 134.0)   # these two thread into inserts in P_in

    # --- hubs ----------------------------------------------------------------
    hub_boss_d: float = 29.5         # metal seat on the actuator output
    hub_top_r: float = 17.5          # hub radius in the push-rod plane
    hub_under_head: float = 10.2     # metal under M4 head (M01, M4x16)
    cbore_d: float = 9.0

    # --- links -----------------------------------------------------------------
    thigh_w: float = 22.0            # in-plane width of the thigh arm
    knee_bearing: tuple = (8.0, 22.0, 7.0)    # 608ZZ
    knee_lug_r: float = 15.5
    knee_spacer: float = 4.0         # collar between the two knee bearings
    cheek_r: float = 17.0            # shank fork cheek radius around the knee
    cheek_out_t: float = 9.0
    fork_depth: float = 36.0         # open slot length below the knee axis
    shank_w: float = 24.0            # in-plane width
    shank_t: float = 18.0

    # ---------------- derived -------------------------------------------------
    @property
    def y_pin_out(self) -> float:        # P_in outboard face
        return self.y_min_flange + self.ring_t

    @property
    def y_thigh1(self) -> float:
        return self.thigh_y0 + self.thigh_t

    @property
    def y_crank1(self) -> float:
        return self.crank_y0 + self.crank_t

    @property
    def y_pout0(self) -> float:          # P_out inboard face
        return self.y_crank1 + self.gap_crank_ring

    @property
    def y_mout_flange(self) -> float:    # M_out mounting face, faces -y
        return self.y_pout0 + self.ring_t

    @property
    def y_rod(self) -> float:            # centre plane of the push rod
        return self.crank_y0 - self.rod_washer_t - 0.5 * self.rod_ball_w

    @property
    def y_lug0(self) -> float:           # knee lug (thigh) inboard face
        return self.thigh_y0

    @property
    def y_lug1(self) -> float:
        return self.thigh_y0 + self.knee_lug_t

    @property
    def y_leg(self) -> float:            # centre plane of knee / shank / foot
        return self.thigh_y0 + 0.5 * self.knee_lug_t

    @property
    def y_cheek_in0(self) -> float:
        return self.y_lug0 - self.fork_shim - self.cheek_in_t

    @property
    def y_cheek_out0(self) -> float:
        return self.y_lug1 + self.fork_shim_out

    @property
    def y_cheek_out1(self) -> float:     # = lever outboard face = crank face
        return self.y_cheek_out0 + self.cheek_out_t

    def x_haa_back(self, m: RS02) -> float:
        return -(0.5 * m.flange_d + self.gap_min_haa)

    def x_haa_flange(self, m: RS02) -> float:
        return self.x_haa_back(m) - m.total_len

    def x_haa_out(self, m: RS02) -> float:
        return self.x_haa_flange(m) - m.out_h

    def x_bulkhead(self, m: RS02) -> float:
        """Outer face of the body bulkhead in the hip frame."""
        return self.x_haa_out(m) - self.bulkhead_boss_h

    @property
    def shell_or(self) -> float:
        return self.shell_ir + self.shell_t


# --------------------------------------------------------------------------
# Body
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Body:
    length: float = 252.0        # bulkhead outer face to outer face
    width: float = 170.8        # including flared PDB1 seats
    z_bot: float = -50.0         # relative to the HAA axes
    z_rim: float = 54.0         # top edge of main bulkhead
    z_screen: float = 86.0      # top of printed walls
    seam: float = 0.70          # nominal non-bearing seam between halves
    guide_width: float = 5.1     # slides in a 6 mm slot
    lap_t: float = 3.0           # one of two overlapping tabs
    floor_t: float = 4.0
    bulkhead_t: float = 8.0
    hip_y: float = 48.0          # HAA axis lateral position (+/-)
    seat_pad_d: float = 54.0     # inner reinforcement pad behind each HAA seat
    seat_pad_t: float = 8.0
    rib_w: float = 6.0
    cable_notch_w: float = 12.0
    cable_notch_z: float = 44.0  # lower end of the cable opening
    # Four MISUMI HFS5-2020, TPW both ends. Datum at each centre bore.
    rail_y: float = 67.5
    upper_z: float = 43.0
    profile: float = 20.0
    tap_depth: float = 15.0
    head_seat: float = 4.0
    end_washer: tuple = (5.5, 12.0, 0.8)  # old JIS flat, ID/OD/thickness
    end_screw: float = 16.0

    @property
    def lower_z(self):
        return self.z_floor + self.profile / 2

    @property
    def rail_axes(self):
        return tuple((s * self.rail_y, z) for s in (-1, 1) for z in (self.lower_z, self.upper_z))

    @property
    def end_engagement(self):
        return self.end_screw - self.end_washer[2] - (self.bulkhead_t - self.head_seat)

    @property
    def rail_length(self):
        return self.x_in * 2

    @property
    def rail_code(self):
        return f"HFS5-2020-{self.rail_length:g}-TPW"

    @property
    def z_floor(self) -> float:  # top of the floor
        return self.z_bot + self.floor_t

    @property
    def x_in(self) -> float:     # inner face of the bulkheads (+/-)
        return 0.5 * self.length - self.bulkhead_t

    @property
    def y_in(self) -> float:     # outboard surface of the Y-side rails
        return self.rail_y + self.profile / 2

# --------------------------------------------------------------------------
# Electronics envelopes (see vendor.py for the models)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Elec:
    # RobStride USB-CAN hub V03 (from CANHUB STEP)
    hub_size: tuple = (65.0, 55.0, 1.6)
    hub_holes: tuple = ((4.0, 6.0), (61.0, 6.0), (4.0, 49.0), (61.0, 49.0))
    hub_top_h: float = 9.7
    # Raspberry Pi 5 (official mechanical drawing)
    pi_size: tuple = (85.0, 56.0, 1.6)
    pi_holes: tuple = ((3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5))
    pi_top_h: float = 17.0       # USB / Ethernet stacks; active cooler ~ 10
    # Adafruit BNO085 breakout #4754
    imu_size: tuple = (25.6, 22.7, 1.6)
    imu_holes: tuple = ((2.54, 2.54), (23.06, 2.54), (2.54, 20.16), (23.06, 20.16))


@dataclass(frozen=True)
class Params:
    m: RS02 = RS02()
    f: Fastener = Fastener()
    leg: Leg = Leg()
    body: Body = Body()
    el: Elec = Elec()

    # ---- derived robot-level numbers -------------------------------------
    @property
    def hip_x(self) -> float:
        """x of the HFE axes (+/-) in the body frame."""
        return 0.5 * self.body.length - self.leg.x_bulkhead(self.m)

    @property
    def hip_centres(self) -> dict:
        hx, hy = self.hip_x, self.body.hip_y
        return {"FL": (hx, hy), "FR": (hx, -hy), "RL": (-hx, hy), "RR": (-hx, -hy)}

    @property
    def foot_y(self) -> float:
        return self.body.hip_y + self.leg.y_leg

    def summary(self) -> str:
        lg, m, b = self.leg, self.m, self.body
        lines = [
            f"hip-to-hip (x)        : {2 * self.hip_x:.1f} mm",
            f"HAA axis y            : +/-{b.hip_y:.1f} mm",
            f"leg plane y (foot)    : +/-{self.foot_y:.1f} mm  (hip offset {lg.y_leg:.1f})",
            f"overall width (motors): {2 * (b.hip_y + lg.y_mout_flange + m.total_len):.1f} mm",
            f"HFE axis -> bulkhead  : {-lg.x_bulkhead(m):.1f} mm",
            f"push-rod plane y_H    : {lg.y_rod:.1f} mm",
            f"knee fork (y_H)       : {lg.y_cheek_in0:.1f} .. {lg.y_cheek_out1:.1f} mm",
            (
                f"IK clamp (geometry)   : {2 * lg.l_thigh * math.sin(math.radians(lg.knee_min / 2)):.0f}"
                f" .. {2 * lg.l_thigh * math.sin(math.radians(lg.knee_max / 2)):.0f} mm"
            ),
        ]
        return "\n".join(lines)


P = Params()
STAND_HEIGHT = 310  # Installed version, hip axis to toe centre, mm.

if __name__ == "__main__":
    print(P.summary())

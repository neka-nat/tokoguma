"""RS02 yokes and load-bearing blanks in the left hip frame."""

from __future__ import annotations

import math
from functools import cache

from build123d import Axis, Polygon, Pos, RectangleRounded, fillet

from .geom import (
    TO_Y,
    box,
    cut,
    cyl_x,
    cyl_y,
    cyl_z,
    disc,
    fuse,
    hexagon,
    hull,
    pol,
    prism_xy,
    prism_xz,
    prism_yz,
    rect,
    sector,
)
from .params import P


def _mount_xy(k: int) -> tuple[float, float]:
    """k-th M3 mounting hole as (sin, cos) components (connector A = 'up')."""
    m = P.m
    a = math.radians(m.mount_hole_phase + k * 360.0 / m.mount_n)
    r = m.mount_pcd / 2
    return r * math.sin(a), r * math.cos(a)


def _tie_slot():
    """Retain the 4 x 2.2 opening and round the four corners for the strap."""
    return RectangleRounded(4, 2.2, 0.7)


# ---------------------------------------------------------------------------
# Hip yoke, inboard half: carries the HAA motor (plate R) and the HFE motor
# (plate P_in), tied together by roof and floor strips.
# ---------------------------------------------------------------------------
@cache
def yoke_in():
    lg, m, f = P.leg, P.m, P.f
    y0, y1 = lg.y_min_flange, lg.y_pin_out
    xr1 = lg.x_haa_flange(m)
    xr0 = xr1 - lg.haa_ring_t
    zt = lg.roof_z + lg.roof_t
    xf = lg.yoke_front_x
    ra = lg.bridge_bolt_r + 4.5

    top = sector(0.0, ra, lg.shell_a0 - 8.0, 188.0 - lg.shell_a0)
    p_in = prism_xz(rect(xr0, xf, -zt, zt) + top, y0, y1)
    r_plate = prism_yz(disc(lg.haa_disc_r) + rect(lg.roof_y0, y1, -zt, zt), xr0, xr1)
    roof = box(xr0, xf, lg.roof_y0, y1, lg.roof_z, zt)
    floor = box(xr0, xf, lg.roof_y0, y1, -zt, -lg.roof_z)
    # corner gussets between R and the strips (stiffen the HAA joint)
    g = 19.0
    gus = []
    for sz in (1, -1):
        prof = Polygon(
            (xr1, sz * lg.roof_z), (xr1 + g, sz * lg.roof_z), (xr1, sz * (lg.roof_z - g)), align=None
        )
        gus.append(prism_xz(prof, y0 - 6.0, y0))
    body = fuse([p_in, r_plate, roof, floor] + gus)

    holes = [cyl_y(m.boss_d + 0.4, y0 - 5, y1 + 1), cyl_x(m.boss_d + 0.4, xr0 - 1, xr1 + 1)]
    for k in range(m.mount_n):
        a, b = _mount_xy(k)
        # HFE motor: holes at (x, z) = (a, b), button heads sunk in the outboard face
        holes.append(cyl_y(f.clear_m3, y0 - 1, y1 + 1, a, b))
        holes.append(cyl_y(6.2, y1 - 1.9, y1 + 0.1, a, b))
        # HAA motor: holes at (y, z) = (a, b), button heads sunk in the rear face
        holes.append(cyl_x(f.clear_m3, xr0 - 1, xr1 + 1, a, b))
        holes.append(cyl_x(6.2, xr0 - 0.1, xr0 + 1.9, a, b))
    for ang in lg.bridge_bolt_angles:
        x, z = pol(lg.bridge_bolt_r, ang)
        if ang in lg.bridge_insert_angles:  # heat-set insert pressed in from the outboard face
            holes.append(cyl_y(f.insert_m3[0], y1 - 9.0, y1 + 0.1, x, z))
        else:
            holes.append(cyl_y(f.clear_m3, y0 - 1, y1 + 1, x, z))
    holes.append(
        box(-5.5, 5.5, y0 - 1, y1 + 1, lg.shell_or - 0.5, ra + 1)
    )  # harness channel passes the plate
    # cable-tie slots (roof: HAA->HFE->KFE harness, floor: HAA->HFE harness)
    for x in (-70.0, -30.0, 30.0):
        for z0, z1 in ((lg.roof_z - 1, zt + 1), (-zt - 1, -lg.roof_z + 1)):
            for offset in (4.1, 12.1):
                holes.append(prism_xy(Pos(x, lg.roof_y0 + offset) * _tie_slot(), z0, z1))
    # Full 9 mm bore wall for the M3 inserts at the ends of the bridge.
    bosses = []
    drills = []
    for angle in lg.bridge_insert_angles:
        x, z = pol(lg.bridge_bolt_r, angle)
        bosses.append(cyl_y(9, y0 - 5, y0, x, z))
        drills.append(cyl_y(f.insert_m3[0], y1 - 9, y1 + 0.5, x, z))
    return cut(fuse([cut(body, holes), *bosses]), drills)


# ---------------------------------------------------------------------------
# Hip yoke, outboard half: KFE motor plate P_out + bridge shell over the crank
# ---------------------------------------------------------------------------
@cache
def yoke_out():
    lg, m, f = P.leg, P.m, P.f
    # The complete KFE side prints on the bed. M04 provides the last mm
    # under both the case and the bridge heads, keeping every screw stack.
    y0, y1 = lg.y_pout0, lg.y_mout_flange - 1
    ya = lg.y_pin_out
    ra = lg.bridge_bolt_r + 4.5
    p_out = prism_xz(disc(lg.ring_or) + sector(0.0, ra, lg.shell_a0 - 8.0, 188.0 - lg.shell_a0), y0, y1)
    prof = sector(lg.shell_ir, lg.shell_or, lg.shell_a0, 180.0 - lg.shell_a0)
    for ang in lg.bridge_bolt_angles:
        prof += disc(4.5, *pol(lg.bridge_bolt_r, ang))
    shell = prism_xz(prof, ya, y0)
    # U-channel on top for the HFE -> KFE harness
    chan = box(-8.0, -5.5, ya, y1, lg.shell_or - 1.0, lg.shell_or + 7.5) + box(
        5.5, 8.0, ya, y1, lg.shell_or - 1.0, lg.shell_or + 7.5
    )
    body = p_out + shell + chan

    holes = [cyl_y(m.boss_d + 0.4, y0 - 1, y1 + 1)]
    for k in range(m.mount_n):
        a, b = _mount_xy(k)
        holes.append(cyl_y(f.clear_m3, y0 - 1, y1 + 1, -a, b))
        holes.append(cyl_y(6.2, y0 - 0.1, y0 + 1.9, -a, b))
    for ang in lg.bridge_bolt_angles:
        x, z = pol(lg.bridge_bolt_r, ang)
        holes.append(cyl_y(f.clear_m3, ya - 1, y1 + 1, x, z))
    holes.append(
        box(-5.5, 5.5, y0 - 1, y1 + 1, lg.shell_or - 0.5, ra + 1)
    )  # harness channel passes the plate
    # tie slots through the channel walls
    for y in (ya + 8.0, y0 - 6.0):
        holes.append(prism_yz(Pos(y, lg.shell_or + 2.1) * _tie_slot(), -9, 9))
    return cut(body, holes)


def _spread_blank():
    lg = P.leg
    crown = disc(lg.bridge_bolt_r + 4) & Polygon((0, 0), (70, 50), (70, 70), (-70, 70), (-70, 50), align=None)
    profile = disc(42.5) + rect(-15, 15, -50, -36) + crown
    profile -= rect(-6.5, 6.5, lg.shell_or - 1, 65)
    blank = prism_xz(profile, lg.y_mout_flange - 1, lg.y_mout_flange)
    return fillet(blank.edges().filter_by(Axis.Y), 1)


@cache
def spreader():
    m = P.m
    holes = [cyl_y(43.6, 81, 85)]
    for k in range(m.mount_n):
        x, z = _mount_xy(k)
        holes.append(cyl_y(3.4, 81, 85, -x, z))
    for angle in P.leg.bridge_bolt_angles:
        holes.append(cyl_y(P.f.clear_m3, 81, 85, *pol(P.leg.bridge_bolt_r, angle)))
    return cut(_spread_blank(), holes)


@cache
def thigh_blank():
    """Closed section, including the ten millimetre deep internal cavity."""
    lg = P.leg
    L = lg.l_thigh
    ya, yb = lg.thigh_y0, lg.y_thigh1
    w = lg.thigh_w / 2
    prof = disc(lg.hub_top_r) + rect(-w, w, -L, 0) + disc(lg.knee_lug_r, 0, -L)
    body = prism_xz(prof, ya, yb)
    pocket = hull(disc(5.5, 0, -42), disc(5.5, 0, -(L - 34)))
    # Printed from +Y towards -Y. The two 45 degree haunches leave a 3 mm
    # bridge at the crown. Keep both 4 mm skins and the rounded pocket ends.
    y = lg.y_leg - 5
    section = Polygon(
        (-1.5, y),
        (1.5, y),
        (6, y + 4.5),
        (6, y + 11),
        (-6, y + 11),
        (-6, y + 4.5),
        align=None,
    )
    holes = [prism_xz(pocket, y, y + 10) & prism_xy(section, -L, 0)]
    _, D, B = lg.knee_bearing
    holes.append(cyl_y(D + 0.05, ya - 0.1, ya + B, 0, -L))
    holes.append(cyl_y(D + 0.05, yb - B, yb + 0.1, 0, -L))
    holes.append(cyl_y(D - 2.5, ya, yb, 0, -L))
    return cut(body, holes)


@cache
def shank_blank(seat_z):
    """Fork, lever, hollowed side faces and foot seat before filleting."""
    lg, f = P.leg, P.f
    yi0, yi1 = lg.y_cheek_in0, lg.y_lug0 - lg.fork_shim
    yo0, yo1 = lg.y_cheek_out0, lg.y_cheek_out1
    yb0, yb1 = lg.y_leg - lg.shank_t / 2, lg.y_leg + lg.shank_t / 2
    hw = lg.shank_w / 2
    rc = lg.cheek_r
    zf = -lg.fork_depth
    r = lg.crank_r

    # cheeks: D-shaped around the knee (flat rear face x=-hw for printing)
    cheek = (disc(rc) & rect(-hw, rc, -rc, rc)) + rect(-hw, hw, zf - 12.0, 0)
    cheeks = prism_xz(cheek, yi0, yi1) + prism_xz(cheek, yo0, yo1)
    # lever above the knee carrying the push-rod pin (outboard cheek only)
    lever = rect(-hw, hw, 0, r) + (disc(hw, 0, r) & rect(-hw, hw, r, r + hw)) + rect(-hw, 0, r, r + hw)
    lev = prism_xz(lever, yo0, yo1)
    web = box(-hw, -hw + 4.5, yi0, yo1, zf - 12.0, -(lg.knee_lug_r + 3.5))
    block = box(-hw, hw, yi0, yo1, zf - 12.0, zf)
    taper = prism_yz(
        Polygon((yi0, zf - 12.0), (yo1, zf - 12.0), (yb1, zf - 34.0), (yb0, zf - 34.0), align=None), -hw, hw
    )
    beam = box(-hw, hw, yb0, yb1, seat_z, zf - 34.0)
    flange = cyl_z(30, seat_z, seat_z + 5, 0, lg.y_leg) & box(-hw, 16, 40, 75, seat_z - 1, seat_z + 6)
    body = fuse([cheeks, lev, web, block, taper, beam, flange])
    holes = [
        cyl_y(f.clear_m8, yi0 - 1, yo1 + 1),
        cyl_z(8, seat_z - 1, seat_z + 14, 0, lg.y_leg),
        cyl_y(10.2, yo0 - 1, yo1 + 1, 0, r),
        # The M03 seat has a short relief immediately below its 14.3 mm flats.
        Pos(0, yo1 - 3.8, r) * TO_Y * hexagon(10.3, 1),
        Pos(0, yo1 - 3, r) * TO_Y * hexagon(14.3, 4),
    ]
    # I-beam pockets on the beam (inboard / outboard faces)
    for y0_, y1_ in ((yb0 - 0.1, yb0 + 5.0), (yb1 - 5.0, yb1 + 0.1)):
        holes.append(prism_xz(hull(disc(6.0, 0, zf - 46.0), disc(6.0, 0, -lg.l_shank + 34.0)), y0_, y1_))
    return cut(body, holes)

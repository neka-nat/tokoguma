"""3D-printed parts of one leg module (left type, hip frame H).

yoke_in / yoke_out are returned in the hip frame.  thigh / crank are built
with their hub axis on the origin (axis = y) and the arm pointing to -z;
shank is built with the knee axis on the origin and the foot toward -z.
"""

from __future__ import annotations

import math
from functools import lru_cache

from build123d import Polygon, Pos, chamfer, Axis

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


# ---------------------------------------------------------------------------
# Hip yoke, inboard half: carries the HAA motor (plate R) and the HFE motor
# (plate P_in), tied together by roof and floor strips.
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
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
    g = 14.0
    gus = []
    for sz in (1, -1):
        prof = Polygon((xr1, sz * lg.roof_z), (xr1 + g, sz * lg.roof_z), (xr1, sz * (lg.roof_z - g)), align=None)
        gus.append(prism_xz(prof, y0 - 3.0, y0))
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
        if ang in lg.bridge_insert_angles:      # heat-set insert pressed in from the outboard face
            holes.append(cyl_y(f.insert_m3[0], y1 - 9.0, y1 + 0.1, x, z))
        else:
            holes.append(cyl_y(f.clear_m3, y0 - 1, y1 + 1, x, z))
    holes.append(box(-5.5, 5.5, y0 - 1, y1 + 1, lg.shell_or - 0.5, ra + 1))   # harness channel passes the plate
    # cable-tie slots (roof: HAA->HFE->KFE harness, floor: HAA->HFE harness)
    for x in (-70.0, -30.0, 30.0):
        for z0, z1 in ((lg.roof_z - 1, zt + 1), (-zt - 1, -lg.roof_z + 1)):
            holes.append(box(x - 2.0, x + 2.0, lg.roof_y0 + 3.0, lg.roof_y0 + 5.2, z0, z1))
            holes.append(box(x - 2.0, x + 2.0, lg.roof_y0 + 11.0, lg.roof_y0 + 13.2, z0, z1))
    return cut(body, holes)


# ---------------------------------------------------------------------------
# Hip yoke, outboard half: KFE motor plate P_out + bridge shell over the crank
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def yoke_out():
    lg, m, f = P.leg, P.m, P.f
    y0, y1 = lg.y_pout0, lg.y_mout_flange
    ya = lg.y_pin_out
    ra = lg.bridge_bolt_r + 4.5
    p_out = prism_xz(disc(lg.ring_or) + sector(0.0, ra, lg.shell_a0 - 8.0, 188.0 - lg.shell_a0), y0, y1)
    prof = sector(lg.shell_ir, lg.shell_or, lg.shell_a0, 180.0 - lg.shell_a0)
    for ang in lg.bridge_bolt_angles:
        prof += disc(4.5, *pol(lg.bridge_bolt_r, ang))
    shell = prism_xz(prof, ya, y0)
    # U-channel on top for the HFE -> KFE harness
    chan = box(-8.0, -5.5, ya, y1, lg.shell_or - 1.0, lg.shell_or + 7.5) + box(5.5, 8.0, ya, y1, lg.shell_or - 1.0, lg.shell_or + 7.5)
    body = p_out + shell + chan

    holes = [cyl_y(m.boss_d + 0.4, y0 - 1, y1 + 1)]
    for k in range(m.mount_n):
        a, b = _mount_xy(k)
        holes.append(cyl_y(f.clear_m3, y0 - 1, y1 + 1, -a, b))
        holes.append(cyl_y(6.2, y0 - 0.1, y0 + 1.9, -a, b))
    for ang in lg.bridge_bolt_angles:
        x, z = pol(lg.bridge_bolt_r, ang)
        holes.append(cyl_y(f.clear_m3, ya - 1, y1 + 1, x, z))
    holes.append(box(-5.5, 5.5, y0 - 1, y1 + 1, lg.shell_or - 0.5, ra + 1))    # harness channel passes the plate
    # tie slots through the channel walls
    for y in (ya + 8.0, y0 - 6.0):
        holes.append(box(-9.0, 9.0, y - 2.0, y + 2.0, lg.shell_or + 1.0, lg.shell_or + 3.2))
    return cut(body, holes)


# ---------------------------------------------------------------------------
# Output-flange interface shared by thigh / crank / body bulkhead
# ---------------------------------------------------------------------------
def _output_pattern(y_face: float, y_far: float, y_cbore: float | None, toward_plus: bool = True):
    """Holes for the RS02 output flange whose face lies in the plane y=y_face.

    Screws are M4 on PCD 24 (30 deg + k*60 from the arm axis, arm = -z),
    3 dowel pins Ø4 between them.  Returns a list of cutters.
    """
    m, f, lg = P.m, P.f, P.leg
    cutters = []
    lo, hi = min(y_face, y_far) - 0.1, max(y_face, y_far) + 0.1
    for k in range(m.out_n):
        x, z = pol(m.out_pcd / 2, -90.0 + m.out_hole_phase + 60.0 * k)
        cutters.append(cyl_y(f.snug_m4, lo, hi, x, z))
        if y_cbore is not None:
            cutters.append(cyl_y(lg.cbore_d, y_cbore, y_far + (0.1 if y_far > y_cbore else -0.1), x, z))
    for k in range(3):
        x, z = pol(m.out_pcd / 2, -90.0 + m.out_pin_phase + 120.0 * k)
        d = 6.0 if y_far > y_face else -6.0
        cutters.append(cyl_y(m.out_pin_d, y_face - (0.1 if d > 0 else -0.1), y_face + d, x, z))
    cutters.append(cyl_y(10.0, lo, hi))
    return cutters


# ---------------------------------------------------------------------------
# Thigh
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def thigh():
    lg, m = P.leg, P.m
    L = lg.l_thigh
    ya, yb = lg.thigh_y0, lg.y_thigh1
    yo = lg.y_min_flange + m.out_h           # output face of the HFE motor
    w = lg.thigh_w / 2
    prof = disc(lg.hub_top_r) + rect(-w, w, -L, 0) + disc(lg.knee_lug_r, 0, -L)
    body = prism_xz(prof, ya, yb)
    body += prism_xz(disc(lg.hub_disc_r), ya, lg.hub_disc_y1)
    body += cyl_y(lg.hub_boss_d, yo, ya)
    holes = _output_pattern(yo, yb, yo + lg.hub_under_head)
    d, D, B = lg.knee_bearing
    holes.append(cyl_y(D + 0.05, ya - 0.1, ya + B, 0, -L))
    holes.append(cyl_y(D + 0.05, yb - B, yb + 0.1, 0, -L))
    holes.append(cyl_y(D - 2.5, ya, yb, 0, -L))
    # weight-saving pockets on both faces of the arm (I-beam section)
    for y0_, y1_ in ((ya - 0.1, ya + 5.0), (yb - 5.0, yb + 0.1)):
        holes.append(prism_xz(hull(disc(5.5, 0, -42.0), disc(5.5, 0, -(L - 34.0))), y0_, y1_))
    return cut(body, holes)


# ---------------------------------------------------------------------------
# Crank (on the KFE motor output)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def crank():
    lg, m, f = P.leg, P.m, P.f
    ya, yb = lg.crank_y0, lg.y_crank1
    yo = lg.y_mout_flange - m.out_h          # output face of the KFE motor
    r = lg.crank_r
    body = prism_xz(hull(disc(lg.hub_top_r), disc(9.0, 0, -r)), ya, yb)
    body += cyl_y(lg.hub_boss_d, yb, yo)
    holes = _output_pattern(yo, ya, yo - lg.crank_under_head)
    holes.append(cyl_y(f.clear_m6, ya - 1, yb + 1, 0, -r))
    af, hk = f.nut_m6_thin
    holes.append(Pos(0, yb - hk - 0.2, -r) * (TO_Y * hexagon(af + 0.3, hk + 0.3)))
    return cut(body, holes)


# ---------------------------------------------------------------------------
# Shank (fork + lever + foot mount)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def shank():
    lg, f = P.leg, P.f
    L2 = lg.l_shank
    yi0, yi1 = lg.y_cheek_in0, lg.y_lug0 - lg.fork_shim
    yo0, yo1 = lg.y_cheek_out0, lg.y_cheek_out1
    yb0, yb1 = lg.y_leg - lg.shank_t / 2, lg.y_leg + lg.shank_t / 2
    hw = lg.shank_w / 2
    rc = lg.cheek_r
    zf = -lg.fork_depth
    r = lg.crank_r
    z_mount = -(L2 - (lg.foot_len - lg.foot_r))

    # cheeks: D-shaped around the knee (flat rear face x=-hw for printing)
    cheek = (disc(rc) & rect(-hw, rc, -rc, rc)) + rect(-hw, hw, zf - 12.0, 0)
    cheeks = prism_xz(cheek, yi0, yi1) + prism_xz(cheek, yo0, yo1)
    # lever above the knee carrying the push-rod pin (outboard cheek only)
    lever = rect(-hw, hw, 0, r) + (disc(hw, 0, r) & rect(-hw, hw, r, r + hw)) + rect(-hw, 0, r, r + hw)
    lev = prism_xz(lever, yo0, yo1)
    web = box(-hw, -hw + 4.5, yi0, yo1, zf - 12.0, -(lg.knee_lug_r + 3.5))
    block = box(-hw, hw, yi0, yo1, zf - 12.0, zf)
    taper = prism_yz(Polygon((yi0, zf - 12.0), (yo1, zf - 12.0), (yb1, zf - 34.0), (yb0, zf - 34.0), align=None), -hw, hw)
    beam = box(-hw, hw, yb0, yb1, z_mount, zf - 34.0)
    flange = cyl_z(30.0, z_mount, z_mount + 5.0, 0, lg.y_leg) & box(-hw, 15.0, lg.y_leg - 15.0, lg.y_leg + 15.0, z_mount, z_mount + 5.0)
    body = fuse([cheeks, lev, web, block, taper, beam, flange])

    holes = [cyl_y(f.clear_m8, yi0 - 1, yo1 + 1)]
    holes.append(cyl_y(f.clear_m6, yo0 - 1, yo1 + 1, 0, r))
    af, hk = f.nut_m6_thin
    holes.append(Pos(0, yo1 - hk - 0.2, r) * (TO_Y * hexagon(af + 0.3, hk + 0.3)))
    d_ins, l_ins = 8.0, 13.0                                                   # M6 heat-set insert for the rubber foot
    holes.append(cyl_z(d_ins, z_mount - 0.1, z_mount + l_ins + 1.0, 0, lg.y_leg))
    # I-beam pockets on the beam (inboard / outboard faces)
    for y0_, y1_ in ((yb0 - 0.1, yb0 + 5.0), (yb1 - 5.0, yb1 + 0.1)):
        holes.append(prism_xz(hull(disc(6.0, 0, zf - 46.0), disc(6.0, 0, z_mount + 28.0)), y0_, y1_))
    return cut(body, holes)

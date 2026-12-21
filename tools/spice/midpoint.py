"""K2 inter-pole voltage, U17 open drain and asynchronous reset of U7.

The U17 contribution to CLEAR_N is isolated from the other reset sources
so its effect can be measured even when U9 also trips. Voltages and times
below are sensitivity assumptions, not device models or safety limits.
"""

from itertools import product

import numpy as np

from .engine import edges

C51_NF = 2.2
BOUNCE_MS = 1337  # 1 ms after removing the third load
# SN74HCS74 at 4.5 V, 50 pF. Treat the guaranteed low as 0.2 VCC
# across this sweep. A narrower pulse may still reset the latch.
LOW_FRACTION = 0.2
MIN_LOW_NS = 11
U7_NS = 19
U17_NS = 100  # assumed propagation; the open-drain RC is simulated separately


def network(p, cmd):
    c = p.guard_corner
    # +1 favours early cutoff. -1 favours missed opens. These changes are
    # local to the monitor, independent of the current-channel sensitivity.
    v = 5 + 0.3 * c
    high = v - (0.8 if c < 0 else 0)
    hold = v - (0.8 if c > 0 else 0)
    low = 0.4 if c < 0 else 0
    return f"""
* CMD2 is the request before U8. Use DRV3 (not the K3 pole) for overlap.
Vmonitor vg 0 {v}
Vrequest cmd 0 {cmd}
Bcmd2 cmd2 0 v={high}*v(cmd)/5
Bmask mask 0 v={low}+{hold - low}*v(drv3)/5
Ileak 0 link2b {p.link_ua}u
R106 link2b k2_d {120000 * (1 + 0.003 * c)}
R107 k2_d k2_p {120000 * (1 + 0.003 * c)}
R108 k2_p 0 {17800 * (1 - 0.003 * c)}
R113 k2_p 0 {17800 * (1 - 0.003 * c)}
R109 vg k2_p {100000 * (1 + 0.003 * c)}
R110 mask k2_p {39000 * (1 - 0.02 * c)}
R111 cmd2 k2_n {47000 * (1 - 0.02 * c)}
R112 k2_n 0 {10000 * (1 + 0.003 * c)}
C51 k2_p 0 {p.guard_nf}n
Cminus k2_n 0 15p
Bdiff diff 0 v=v(k2_n,k2_p)+({0.003 * c})
* 10 uV numerical hysteresis only. No external feedback on U17.
S17 clr 0 diff 0 u17
.model u17 sw(ron={43.75 if p.guard else 1e12} roff=1e12 vt=0 vh=10u)
R32 vg clr 4700
Cclear clr 0 {p.clear_pf}p
"""


def reset_ms(p, w):
    """First qualifying low, including propagation to RUN. Never re-arm."""
    if not p.guard:
        return None
    t = w["time"]
    y = w["v(clr)"]
    level = LOW_FRACTION * (5 + 0.3 * p.guard_corner)
    if y[0] <= level:
        raise ValueError(f"{p.name}: U17 already low before K2 request")
    fall = edges(t, y, level, False)
    rise = edges(t, y, level)
    if len(rise) < len(fall):
        rise = np.r_[rise, t[-1]]
    valid = fall[rise - fall >= MIN_LOW_NS * 1e-9]
    if len(valid):
        return float(1e3 * valid[0] + (U17_NS + U7_NS) * 1e-6)
    return None


def metrics(p, s, w, reset):
    t = w["time"] * 1000
    # Avoid counting discharge after a commanded shutdown as a detection.
    end = s.trip or t[-1]
    mask = (t < end) & (w["v(drv3)"] >= 4.99) & (w["v(cmd)"] >= 4.99)
    delay = None
    if reset is not None and s.release is not None:
        opened = s.release + (BOUNCE_MS if p.bounce_us else (p.late_open_ms or 0))
        if reset >= opened:
            delay = 1e3 * (reset - opened)
    return {
        "u17_ms": reset,
        "u17_delay_us": delay,
        "guard_peak_V": w["v(k2_p)"].max(),
        "mask_margin_V": np.min(w["v(k2_p)"][mask] - w["v(k2_n)"][mask])
        if mask.any()
        else None,
    }


def limits():
    """Enumerate independent endpoint stresses on the divider and drivers.

    Both pairs of equal resistors enter monotonically. Their extreme sums
    occur at the two matching endpoints. Loads in the power-off screen
    are R5/R6 and the assumed U16 leakage with U8 in high impedance.
    """
    a = np.array(list(product((-1, 1), repeat=10))).T
    v = 5 + 0.3 * a[0]
    top = 120 * (1 + 0.003 * a[1])
    bot = 17.8 * (1 + 0.003 * a[2])
    bias = 100 * (1 + 0.003 * a[3])
    mask = 39 * (1 + 0.02 * a[4])
    cmd = 47 * (1 + 0.02 * a[5])
    low = 10 * (1 + 0.003 * a[6])
    ref = (v - 0.4 * (1 + a[7])) * low / (cmd + low) + 0.003 * a[8]
    vol = 0.2 * (1 + a[9])
    g = 1 / (2 * top) + 2 / bot + 1 / bias + 1 / mask
    trip = 2 * top * (ref * g - v / bias - vol / mask)
    # Minimum high and maximum low stress, no correlation with CMD2.
    overlap = (v / bias + (v - 0.8) / mask) / g - ref
    idle = v / bias / g - vol * low / (cmd + low) - 0.003 * a[8]

    def peak(n, m):
        return (
            (60 / (n * top) + v / bias + v / mask)
            / (1 / (n * top) + m / bot + 1 / bias + 1 / mask)
        ).max()

    def gate(rb, volts, leak_ma):
        r6 = rb * (1 + 0.02 * a[5])
        r = r6 + 0.1 * (1 + 0.02 * a[6])
        vp = (volts / (2 * top) + leak_ma * r / (mask + r)) / (
            1 / (2 * top) + 2 / bot + 1 / bias + 1 / (mask + r)
        )
        return ((vp + mask * leak_ma) * r6 / (mask + r)).max()

    return {
        "corners": len(v),
        "trip_min_V": trip.min(),
        "trip_max_V": trip.max(),
        "overlap_min_V": overlap.min(),
        "idle_min_V": idle.min(),
        "peak_60_V": peak(2, 2),
        "top_short_60_V": peak(1, 2),
        "bottom_open_60_V": peak(2, 1),
        "clear_sink_mA": v.max() / (4.7 * 0.98),
        **{
            f"g3_{rb:g}k_{volts}V_{ua}uA": gate(rb, volts, ua / 1000)
            for rb, volts, ua in product((47, 4.7), (42, 60), (0, 10))
        },
    }

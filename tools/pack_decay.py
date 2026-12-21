"""J1 decay after a BMS opens, with VB still live behind Q1.

Compare the voltage at the falling U13 input threshold. Logic delay,
contact release, cell impedance and the battery's restart are separate.
All charges start at 42 V unless checking the preloaded SPICE network.
"""

from itertools import product
from math import isfinite, log1p
from numbers import Real
from typing import NamedTuple

from tokoguma.onboard import battery

from .spice import pack

# R84 in the BOM is a 1%, 100 ppm/K CRCW2010-HP. Use the same 65 K
# sensitivity as for R81..83. Other values are hypothetical substitutions.
SPREAD = 0.01 + 65e-6 * 100
BLEEDS = (battery.BLEED, 6800, 4700, 3300)


class Decay(NamedTuple):
    trip_v: float
    hold_ma: float
    tau_ms_per_uf: float  # parallel resistance in kohms

    def crossing_ms(self, total_uf, leak_ma, start_v=battery.FULL_V):
        """Time to S_UV falling threshold, or None for a sustained voltage."""
        if (
            not all(map(isfinite, (total_uf, leak_ma, start_v)))
            or total_uf < pack.C1_UF
            or leak_ma < 0
            or start_v <= self.trip_v
        ):
            raise ValueError("invalid output capacitance, backfeed or initial voltage")
        if leak_ma >= self.hold_ma:
            return None
        drop = (self.hold_ma - leak_ma) * self.tau_ms_per_uf
        return total_uf * self.tau_ms_per_uf * log1p((start_v - self.trip_v) / drop)


def divider(bleed, threshold=0.3945, vf=0.6, a=1, b=1, c=1, ia=0, ib=0):
    """Keep the same divider, input-current signs and diode drop for V and I."""
    top, mid, low = battery.TOP * a, battery.MID * b, battery.LOW * c
    trip = battery.trip_v("UV", threshold, vf, top, mid, low, ia, ib)
    current = trip / bleed + (trip - vf - threshold) / top
    tau = 1e-3 / (1 / bleed + 1 / (top + mid + low))
    return Decay(trip, current * 1000, tau)


def corners(ohms):
    r = (1 - battery.R_SPREAD, 1 + battery.R_SPREAD)
    for factor, *args in product(
        (1 - SPREAD, 1 + SPREAD),
        (0.387, 0.400),
        (0, 0.6, 1),
        r,
        r,
        r,
        (-25e-9, 25e-9),
        (-15e-9, 15e-9),
    ):
        yield divider(ohms * factor, *args)


def compare_loss(rows):
    """Check the independent SPICE threshold crossings, including misses."""
    for key, row in rows.items():
        for field in (
            "bleed",
            "vf",
            "total_uf",
            "open_ms",
            "leak_ma",
            "uv_V",
            "hold_mA",
            "uv_ms",
        ):
            x = row[field]
            if field == "uv_ms" and x is None:
                continue
            if (
                isinstance(x, bool)
                or not isinstance(x, Real)
                or not isfinite(x)
                or x < 0
                or (x == 0 and field not in ("leak_ma", "vf"))
            ):
                raise ValueError(f"{key}: invalid U13 measurement for {field}")
        d = divider(row["bleed"], vf=row["vf"])
        leak = row["leak_ma"]
        # BMS on: the source has 0.15 ohm plus the 0.01 ohm closed switch.
        # The same backfeed current flows before the switch opens.
        headroom = battery.FULL_V - d.trip_v
        r = 0.00016  # kohm
        start = d.trip_v + (headroom - r * (d.hold_ma - leak)) / (
            1 + r / d.tau_ms_per_uf
        )
        predicted = d.crossing_ms(row["total_uf"], leak, start)
        actual = row["uv_ms"]
        crosses = predicted is not None and predicted < row["open_ms"]
        if (
            abs(row["uv_V"] - d.trip_v) > 1e-6
            or abs(row["hold_mA"] - d.hold_ma) > 1e-6
            or crosses != (actual is not None)
            or crosses
            and abs(actual - predicted) > 0.001
        ):
            raise ValueError(f"{key}: J1 decay disagrees with the U13 crossing")


def sensitivity():
    return {
        "initial_v": battery.FULL_V,
        "min_uf": pack.C1_UF,
        "bleeds": [
            {
                "ohm": r,
                "peak_w": battery.FULL_V**2 / (r * (1 - SPREAD)),
                "nominal": divider(r),
                "corners": list(corners(r)),
            }
            for r in BLEEDS
        ],
    }

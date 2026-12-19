"""10S supplier enquiry and PWR1 J1 screens, with no credit for a BMS trip."""

from itertools import product
from math import log

from ..bus import PLAN_A, V_START
from .shunt import R_SPREAD

# The supplier lists three bodies with this same code. Keep all selection keys.
MODEL = "DNK-LTB10S1PC21P45B"
LISTED_MM = (110, 30, 143)  # L, W, H without wire and connector
LISTED_SIZE = "×".join(map(str, LISTED_MM))
INSTALLED_MM = (LISTED_MM[2], LISTED_MM[0], LISTED_MM[1])  # proposed X, Y, Z
LIMIT_MM = (150, 120, 50)  # including protection, retention and tolerances
LIMIT_SIZE = "×".join(map(str, LIMIT_MM))
LISTED_KG, ALLOWANCE_KG = 0.800, 0.100
BUDGET_KG = LISTED_KG + ALLOWANCE_KG
LISTED_A, REQUIRED_A, CHARGE_A = 20, 16, 1
NOMINAL_V, LOW_V, FULL_V = 36.0, 30.0, V_START  # cell data, not the listing's 37 V
AH = 4.5
SOURCE_OHM = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30)
START_V, DRIVE_V = 489 * 65 / 1024, 473 * 65 / 1024  # U9 at VB, downstream of J1
TOP, MID, LOW, BLEED = 120_000, 560, 1130, 10_000  # R81, R82, R83, R84
IDLE_W = FULL_V**2 / BLEED + FULL_V**2 / (TOP + MID + LOW)
# These two loads bypass RS1. Use low resistor values and zero diode drop
# at the full-charge ceiling for the static margin to the pack requirement.
UNSENSED_A = FULL_V / (BLEED * 0.99) + FULL_V / ((TOP + MID + LOW) * (1 - R_SPREAD))


def trip_v(node, threshold, vf, top=TOP, mid=MID, low=LOW, ia=0, ib=0):
    """Solve the loaded U13 divider for PACK. Positive bias flows into the IC."""
    if node == "UV":
        uv = threshold
        current = (uv + ib * low) / (mid + low) + ia
    elif node == "OV":
        current = threshold / low + ia + ib
        uv = threshold + (current - ia) * mid
    else:
        raise ValueError(node)
    return vf + uv + current * top


def window():
    """TPS3700 inputs, independent extremes. D10 forward drop is a sensitivity."""
    spread = (1 - R_SPREAD, 1 + R_SPREAD)
    for node, edge in product(("UV", "OV"), ("fall", "rise")):
        lo, typ, hi = (0.387, 0.3945, 0.400) if edge == "fall" else (0.396, 0.400, 0.404)
        for vf in (0, 0.6, 1.0):
            points = [
                trip_v(node, v, vf, TOP * a, MID * b, LOW * c, ia, ib)
                for v, a, b, c, ia, ib in product(
                    (lo, hi), spread, spread, spread, (-25e-9, 25e-9), (-15e-9, 15e-9)
                )
            ]
            yield {
                "input": node, "edge": edge, "D10_V": vf,
                "assert_clear": (node == "UV") == (edge == "fall"),
                "pack_min_V": min(points), "pack_typ_V": trip_v(node, typ, vf), "pack_max_V": max(points),
            }


def hold_up():
    """Passive, isolated J1 only. R84 alone, +1%, excludes leakage and backfeed."""
    uv = min(r["pack_min_V"] for r in window() if r["input"] == "UV" and r["assert_clear"])
    for c in (0.1, 0.11, 1, 10, 100):
        yield {
            "isolated_total_uF": c, "from_V": FULL_V, "to_V": uv,
            "decay_ms": 1.01 * BLEED * c * 1e-3 * log(FULL_V / uv),
            "R84_loss_W_at_42V": FULL_V**2 / (BLEED * 0.99),
        }


def load_line():
    """OCV to J1, before extra losses in PWR1. VB headroom is optimistic."""
    for ocv, r, amps in product((LOW_V, 33, NOMINAL_V, FULL_V), SOURCE_OHM, (PLAN_A * 0.85, PLAN_A, REQUIRED_A)):
        loaded = ocv - amps * r
        yield {
            "ocv_V": ocv, "source_ohm": r, "load_A": amps, "J1_V": loaded,
            "source_loss_W": amps**2 * r, "start_headroom_V": loaded - START_V,
            "drive_headroom_V": loaded - DRIVE_V,
        }


def tables():
    yield "pack_window", window()
    yield "pack_hold_up", hold_up()
    yield "pack_load_line", load_line()

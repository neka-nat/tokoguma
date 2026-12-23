"""Isolated controller supply. Sensitivities, never a PD negotiation or a rating.

U1 is an RP50-4812SAW/P, upstream of the TPS25944L circuit breaker. PD1 is a
separate 12 V to USB-C module. Its conversion efficiency, compensation,
input capacitance, bridge resistance, cooling and protection are unverified.
"""

from itertools import product
from math import isfinite, sqrt

# RP50-AW data sheet, single output, positive logic. No heatsink or trim.
U1_W, U1_A, U1_V, U1_UF = 50, 4.2, 12.0, 2520
U1_TYP_EFF, U1_CASE_K_W = 0.92, 9.8  # 3 × 3 inch evaluation board
# Sum set, line and load errors, 65 K from +25 °C and the entire ripple
# excursion. Independent screening extremes, not guaranteed waveforms.
U1_ERROR = 0.01 + 0.002 + 0.002 + 65 * 0.0002
U1_LOW = U1_V * (1 - U1_ERROR) - 0.100
U1_HIGH = U1_V * (1 + U1_ERROR) + 0.100
U1_STEP = U1_V * 0.05  # sensitivity only. No specified deviation for the step.
# U2, TI SLVSCE9D, sections 7.5, 9.3, 10.2.2. Trip is not a current clamp.
R1_K, R2_K, R3_K, R4_K = 150.0, 5.62, 12.0, 24.9
C1_UF, C2_UF, C3_NF, C4_UF = 22, 33, 33, 1
R5_K = 10.5  # IMON to PD_RTN. Monitor only.
R_ERROR = 0.001 + 100 * 25e-6
# 24.9 kΩ is tabulated at 1 V across the switch, unlike arbitrary
# values derived using Eq. 4. Approximate the additional effect of R4.
R4_ERROR = 0.005 + 100 * 100e-6
TRIP = 3.53
TRIP_LOW = 3.25 / (1 + R4_ERROR)
TRIP_HIGH = 3.81 / (1 - R4_ERROR)
TIMER_MS = 4  # typical, no timing limits inferred
R_ON, R_HOT = 0.042, 0.064
U2_JA = 38.1  # reference footprint and test board only
HOUSEKEEPING_A = 0.0005  # U2 + input divider
PI_MIN, PI_MAX = 4.8, 5.25
# Screening budgets, not component specifications.
CONTROL_W, U1_EFF, INPUT_LOSS_W = 34.0, 0.88, 0.50
BOARD_OHM = 0.010  # complete local loop other than U2
W12_EXTRA = 0.120  # F5, contacts, landings, tracks


def current(v, watts, loop):
    """Stable, lower-current solution of I (V - RI) = P."""
    if not all(map(isfinite, (v, watts, loop))) or v <= 0 or watts < 0 or loop < 0:
        raise ValueError("invalid constant-power operating point")
    d = v * v - 4 * loop * watts
    if d <= 0:
        raise ValueError("no stable constant-power operating point")
    return 2 * watts / (v + sqrt(d))


def copper(length_mm, area_mm2, temp_c):
    """Round trip, two equal stranded leads. Excludes contacts and strand lay."""
    if (not all(map(isfinite, (length_mm, area_mm2, temp_c))) or
            length_mm <= 0 or area_mm2 <= 0 or not -40 <= temp_c <= 125):
        raise ValueError("wire geometry or temperature")
    return 2 * 0.0175 * length_mm / 1000 / area_mm2 * (1 + 0.00393 * (temp_c - 20))


def fast_trip(trip):
    return 1.5 * trip + 0.375


def slew(c_nf=C3_NF, gain=11.9, ua=1.0):
    """Output slope in V/ms after the delay, before loading or saturation."""
    return ua * gain / c_nf


SLOW = slew(C3_NF * 1.05, 11.65, 0.85)
FAST = slew(C3_NF * 0.95, 12.05, 1.15)


def _thresholds(r1, r2, r3, en_na, ov_na, rising, falling):
    # Series divider. Both leakage currents load the same top resistor.
    total = r1 + r2 + r3
    uv_offset = r1 * (en_na + ov_na * r3 / (r2 + r3)) * 1e-6
    ov_offset = (r1 * en_na + (r1 + r2) * ov_na) * 1e-6
    return {
        "UV_on_V": rising * total / (r2 + r3) + uv_offset,
        "UV_off_V": falling * total / (r2 + r3) + uv_offset,
        "OV_off_V": rising * total / r3 + ov_offset,
        "OV_on_V": falling * total / r3 + ov_offset,
    }


def thresholds():
    # Report marginal ranges only. Minima may occur at different corners.
    nominal = _thresholds(R1_K, R2_K, R3_K, 0, 0, 0.99, 0.92)
    ratios = (1 - R_ERROR, 1 + R_ERROR)
    corners = [
        _thresholds(a * R1_K, b * R2_K, c * R3_K, en, ov, up, down)
        for a, b, c, en, ov, up, down in product(
            ratios, ratios, ratios, (-100, 100), (-100, 100), (0.97, 1.01), (0.90, 0.94)
        )
    ]
    for label, reduce, trip, slope in (
        ("minimum", min, TRIP_LOW, SLOW),
        ("nominal", None, TRIP, slew()),
        ("maximum", max, TRIP_HIGH, FAST),
    ):
        values = nominal if reduce is None else {
            k: reduce(row[k] for row in corners) for k in nominal
        }
        yield dict(
            edge=label, **values, trip_A=trip, fast_typ_formula_A=fast_trip(trip),
            U1_margin_A=U1_A - trip - HOUSEKEEPING_A,
            slope_V_ms=slope, rise_12V_ms=U1_V / slope,
            cap_only_at_low_trip_uF=1000 * TRIP_LOW / slope - C4_UF,
        )


def w13_drop(length_mm):
    """Bound the upstream burden even when VBUS itself is out of spec."""
    for (condition, v), (temp, ron), contact, eta, out, load in product(
        (("nominal", U1_V), ("low", U1_LOW), ("step", U1_LOW - U1_STEP)),
        ((20, R_ON), (80, R_HOT)), (5, 10, 20), (0.85, 0.90, 0.95),
        (5.0, 5.1, PI_MAX), (3, 5),
    ):
        lead = copper(length_mm, 0.52, temp)
        # Red and black, two terminations EACH, including KF301 on PD1.
        w13 = lead + 4 * contact / 1000
        loop = ron + BOARD_OHM + w13
        pd_w = out * load / eta
        amps = current(v, pd_w, loop)
        watts = (amps + HOUSEKEEPING_A) * v
        limit = min(TRIP_LOW, U1_A - HOUSEKEEPING_A, CONTROL_W / v - HOUSEKEEPING_A)
        yield {
            "length_mm": length_mm, "corner": condition, "U1_V": v, "wire_C": temp,
            "contact_mohm": contact, "PD_efficiency": eta, "PD_source_V": out,
            "USB_A": load, "copper_mohm": lead * 1000, "loop_mohm": loop * 1000,
            "W13_A": amps, "W13_drop_V": amps * w13, "W13_loss_W": amps**2 * w13,
            "PD_input_V": v - amps * loop, "PD_loss_W": pd_w - out * load,
            "U2_loss_W": amps**2 * ron, "U1_W": watts,
            "trip_margin_A": TRIP_LOW - amps, "budget_margin_W": CONTROL_W - watts,
            "min_PD_efficiency": out * load / (limit * (v - limit * loop)),
            "over_screen": amps >= limit or v - amps * loop < 7,
        }


def bridge():
    """PD1 output is an independent variable. Do not assume cable compensation."""
    for v, load, loop in product((4.9, 5.0, 5.1, PI_MAX), (0, 3, 5), (10, 20, 30, 40, 60, 90)):
        pi_v = v - load * loop / 1000
        yield {
            "PD_source_V": v, "USB_A": load, "bridge_loop_mohm": loop,
            "pi_V": pi_v, "loss_W": load**2 * loop / 1000,
            "lower_margin_V": pi_v - PI_MIN,
            "limit_mohm": (v - PI_MIN) * 1000 / load if load else None,
            "voltage_window_only": PI_MIN < pi_v <= PI_MAX,
        }


def thermal():
    """Sensitivity only. Neither U1 nor U2 models convection from nearby parts."""
    for ambient, watts, eta in product((25, 40, 50, 60, 65, 70, 75), (30, CONTROL_W, U1_W), (U1_EFF, U1_TYP_EFF)):
        # Family plots do not include this exact 48 V → 12 V model.
        # Stress assumption: 100% at 35 °C down to zero at 110 °C.
        rating = U1_W * (1 - max(ambient - 35, 0) / 75)
        loss = watts * (1 / eta - 1)
        case = ambient + U1_CASE_K_W * loss
        junction = ambient + U2_JA * TRIP_HIGH**2 * R_HOT
        yield {
            "ambient_C": ambient, "U1_W": watts, "efficiency": eta,
            "assumed_derated_W": rating, "U1_loss_W": loss, "estimated_case_C": case,
            "max_case_to_ambient_K_W": (110 - ambient) / loss,
            "U2_J_at_high_trip_C": junction,
            "over_screen": rating < watts or case >= 110 or junction >= 125,
        }


def input_path(length_mm):
    # W12 and F5 are on the primary side, unlike C1..4 and W13.
    for vb, watts, temp in product((27.5, 30, 36, 42), (CONTROL_W, U1_W), (20, 80)):
        loop = copper(length_mm, 0.326, temp) + W12_EXTRA
        amps = current(vb, watts / U1_EFF, loop)
        yield {
            "VB_V": vb, "length_mm": length_mm, "wire_C": temp, "U1_W": watts,
            "W12_loop_mohm": loop * 1000, "F5_A": amps, "U1_input_V": vb - amps * loop,
            "loss_W": amps**2 * loop, "input_W": vb * amps,
        }

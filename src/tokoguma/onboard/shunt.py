"""Offline PDB1 design screens. No credit for battery absorption or a common brake.

The comparator hysteresis and saturated swings are sensitivity assumptions.
A grid of static corners does not bound dynamic behaviour on hardware.
"""

from itertools import product
from math import expm1, sqrt

from ..bus import V_LIMIT, V_TARGET

RH, RL, RF = 180_000, 10_500, 1_500_000
FILTER_PF = 2200  # Cx03, VS to RTN
BIAS_R = 2 * 1500
REF_R, SHDN_R, PULL_R = 68_000, 22_000, 22_000
UV_R, UV_LOW_R = 261_000, 10_000
UV_RATIO = 1 + UV_R / UV_LOW_R
BIAS_V = 12
REF_V = 2.5
# Rounded high-end assumptions used for the installed shunts.
ON_V, OFF_V = 47.0, 45.5
# One PWR1 and one PDB1 capacitor per island, 20 °C / 120 Hz / ±20%.
# Only the second one remains on the motor side when XT is removed.
PWR_MF, LOCAL_MF = 1.5, 1.2
LOCAL_MIN_MF, LOCAL_MAX_MF = round(LOCAL_MF * 0.8, 3), round(LOCAL_MF * 1.2, 3)
CAP_MF = PWR_MF + LOCAL_MF
MIN_MF, MAX_MF = round(CAP_MF * 0.8, 3), round(CAP_MF * 1.2, 3)
R_SPREAD = 0.001 + 65 * 25e-6  # initial tolerance plus 65 K at 25 ppm/K


def thresholds(rh=RH, rl=RL, rf=RF, ref=REF_V, offset=0.0, hyst=0.014, low=0, high=BIAS_V):
    """Positive feedback comes from comparator OUT, before the gate stopper."""
    gain = 1 + rh / rl + rh / rf
    return (
        (ref + offset + hyst / 2) * gain - low * rh / rf,
        (ref + offset - hyst / 2) * gain - high * rh / rf,
    )


def corners():
    """LM4040A25I ±19 mV plus 1 mV load change. Hysteresis range assumed."""
    ratios = (1 - R_SPREAD, 1 + R_SPREAD)
    for a, b, c, ref, vos, hyst, low, high in product(
        ratios, ratios, ratios, (2.48, 2.52), (-0.0065, 0.0065), (0, 0.028), (0, 0.3), (10.0, 13.5)
    ):
        args = {
            "rh": RH * a,
            "rl": RL * b,
            "rf": RF * c,
            "ref": ref,
            "offset": vos,
            "hyst": hyst,
            "low": low,
            "high": high,
        }
        on, off = thresholds(**args)
        yield {**args, "on_v": on, "off_v": off, "band_v": on - off}


def uvlo():
    """TPS3700 B input. Independent maxima need not occur on the same part."""
    for a, b, v, i in product(
        (-R_SPREAD, R_SPREAD), (-R_SPREAD, R_SPREAD), (0.387, 0.396, 0.4, 0.404), (-15e-9, 15e-9)
    ):
        upper, lower = UV_R * (1 + a), UV_LOW_R * (1 + b)
        bias = v * (1 + upper / lower) + i * upper
        yield {"upper_ohm": upper, "lower_ohm": lower, "threshold_v": v, "bias_na": i * 1e9, "rail_v": bias}


def idle_w(v):
    """Four live branches, clamps off. Nominal shunt bias, OUT assumed at 0 V."""
    sense = v / (RH + 1 / (1 / RL + 1 / RF))
    return 4 * v * ((v - BIAS_V) / BIAS_R + (v - REF_V) / REF_R + sense)


def bias():
    """Indicative headroom. The Zener is specified at 5 mA, not at all these loads."""
    for v, hz in product((27.5, 36, 42, 48, ON_V, 55, 60), (0, 1000, 5000, 10000)):
        feed = (v - BIAS_V) / BIAS_R
        # 80 nC illustrative gate charge at 12 V. Assume 100% high for the
        # bleeder budget even though a switching gate has lower mean duty.
        gate = 80e-9 * hz + (BIAS_V / (PULL_R + 47) if hz else 0)
        used = 0.0004 + 13e-6 + BIAS_V / (UV_R + UV_LOW_R) + gate + BIAS_V / RF
        # When OUTB pulls SD low, R11 draws from the shunt reference.
        ref = (v - REF_V) / REF_R - REF_V / SHDN_R
        yield {
            "bus_v": v,
            "assumed_hz": hz,
            "feed_ma": feed * 1e3,
            "headroom_ma": (feed - used) * 1e3,
            "reference_ua": ref * 1e6,
            "bias_resistor_W": feed**2 * BIAS_R / 2,
            "all_four_off_W": idle_w(v) if hz == 0 else None,
        }


def cold_start(energy_j):
    """Separate open-loop cold start, zero initial bus and bias.

    Ideal constant returned power into the isolated bus. Integrate the RC
    response to the rising bus with exact constant-input steps at midpoints.
    Reserve 0.5 mA on the rail once it starts rising. No gate current yet.
    Record time available, never extrapolate a driven MOSFET from this result.
    """
    load_a = 0.0005
    release_v = max(c["rail_v"] for c in uvlo())
    for cap_mf, pulse_ms, gate_uf in product(
        (0.001, 0.25, 0.5, LOCAL_MIN_MF, LOCAL_MF, LOCAL_MAX_MF, MIN_MF, CAP_MF, MAX_MF), (10, 20, 50, 100), (0.33, 0.67, 0.737, 1.2, 2.4)
    ):
        watts = energy_j * 1000 / pulse_ms
        c = cap_mf * 1e-3

        def time_at(v, c=c, watts=watts):
            return c * v * v / (2 * watts)

        end = min(time_at(V_LIMIT), pulse_ms * 1e-3)
        dt = end / 2048
        scale = -expm1(-dt / (BIAS_R * gate_uf * 1e-6))
        rail = 0
        t_power = ready = None
        for j in range(2048):
            v = sqrt(2 * watts * (j + 0.5) * dt / c)
            rail = max(0, min(BIAS_V, rail + (v - rail - BIAS_R * load_a) * scale))
            if rail >= 1.8 and t_power is None:
                t_power = (j + 1) * dt
            if rail >= release_v:
                # Startup allowance from VDD=1.8 V plus assumed switching delay.
                ready = max((j + 1) * dt, t_power + 450e-6) + 50e-6
                break
        deadline = min(time_at(V_TARGET), end)
        yield {
            "bus_mf": cap_mf,
            "load_ma": load_a * 1000,
            "release_v": release_v,
            "bias_uf": gate_uf,
            "pulse_ms": pulse_ms,
            "input_W": watts,
            "open_55_us": time_at(V_TARGET) * 1e6 if time_at(V_TARGET) <= end else None,
            "open_60_us": time_at(V_LIMIT) * 1e6 if time_at(V_LIMIT) <= end else None,
            "bias_ready_us": ready * 1e6 if ready is not None else None,
            "status": "NO_CREDIT" if ready is None or ready >= deadline else "CHECK_TIMING",
        }


def gate_charge():
    """Reservoir-only single transition. A rail dip may release the inhibit."""
    for capacitance, charge in product((0.33, 0.67, 0.737, 1.2, 2.4), (61, 80, 120)):
        droop = charge * 1e-3 / capacitance
        yield {
            "bias_uf": capacitance,
            "gate_nc": charge,
            "droop_v": droop,
            "nominal_margin_at_release_v": UV_RATIO * 0.0055 - droop,
            "gate_supply_after_at_12v": BIAS_V - droop,
        }


def traces():
    """Straight 38 mm x 7 mm trace pair only. No connectors, holes or spreading."""
    for copper_um, temp, current in product((35, 70), (20, 80), (8, 16, 32)):
        loop = 2 * 0.0175 * 0.038 / (7 * copper_um / 1000) * (1 + 0.00393 * (temp - 20))
        yield {
            "finished_um": copper_um,
            "assumed_C": temp,
            "branch_A": current,
            "loop_mohm": loop * 1e3,
            "drop_mv": loop * current * 1e3,
            "loss_W": loop * current**2,
        }


def tables(energy_j):
    cases = list(corners())
    if (max(c["on_v"] for c in cases) > ON_V or max(c["off_v"] for c in cases) > OFF_V
            or min(c["off_v"] for c in cases) <= 42):
        raise ValueError("PDB1 threshold assumption no longer covers the sensitivity grid")
    yield "pdb1_thresholds", cases
    yield "pdb1_uvlo", uvlo()
    yield "pdb1_bias", bias()
    yield "pdb1_cold", cold_start(energy_j)
    yield "pdb1_gate", gate_charge()
    yield "pdb1_traces", traces()

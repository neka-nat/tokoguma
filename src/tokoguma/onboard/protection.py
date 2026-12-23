"""Electrical stress estimates for the two boards. No clearing or safety credit."""

from itertools import product
from math import exp, log, sqrt
from typing import NamedTuple

from . import battery, pd, power, shunt


class Fuse(NamedTuple):
    """One published DC test point. Confirm applicable approvals for the pack."""

    part: str
    rating_a: float
    melt_a2s: float
    interrupt_vdc: int
    interrupt_a: int


# Littelfuse 463/885 datasheets, p. 1. Keep the DC test voltage with its
# interrupting rating. Nominal melting I²t excludes the arc interval.
FUSES = {
    "FMAIN": Fuse("0463020.ER", 20, 433, 48, 1400),
    "F1..4": Fuse("0885005.DR", 5, 35, 125, 1500),
    "F5": Fuse("08853.15DR", 3.15, 13.35, 125, 1500),
    "F6": Fuse("0885001.DR", 1, 0.80, 350, 1500),
    "F7": Fuse("0885002.DR", 2, 4.70, 350, 1500),
}
# Conservative project pulse screen. It does not predict fuse service life.
F5_REVIEW_FRACTION = 0.20
PLATE_TRIP, PLATE_REARM = 265, 320
BOARD_TRIP, BOARD_REARM = 313, 365
R76_OHM = 1500
Q1_VDS = 150


def u11_limits():
    """Solve both loaded divider equations independently, including VCC injection."""
    spread = (1 - shunt.R_SPREAD, 1 + shunt.R_SPREAD)
    for vcc, pre in product((4.70, 5.0, 5.30), (32, 36, 42)):
        thresholds = []
        for factors, offset in product(product(spread, repeat=6), (-0.0055, 0.0055)):
            a, b, c, d, e, f = [r * k for r, k in zip((120, 100, 10) * 2, factors, strict=True)]
            eqn = pre / (1 + a / b + a / c)
            at_bus = (eqn + offset) * (1 + d / e + d / f) - vcc * d / e
            thresholds.append(pre - at_bus)
        yield {
            "pre_V": pre, "vcc_V": vcc, "veto_min_V": min(thresholds), "veto_max_V": max(thresholds),
            "request_V": power.SECOND_DELTA, "offset_budget_V": min(thresholds) - power.SECOND_DELTA,
        }


def current_limits():
    """Illustrative tolerances. Excludes PCB pickup, PWM and dynamic response."""
    for vcc in (4.70, 5, 5.30):
        points = []
        for a, b, sh, gain, vos in product((-1, 1), repeat=5):
            hi = power.LIMIT_TOP_K * (1 + a * shunt.R_SPREAD)
            lo = 10 * (1 + b * shunt.R_SPREAD)
            # Sensitivity assumptions: shunt ±2%, gain ±0.5%, combined
            # comparator and amplifier output-referred offset ±12 mV.
            slope = power.SENSE_V_PER_A * (1 + sh * 0.02) * (1 + gain * 0.005)
            points.append((vcc * lo / (lo + hi) + vos * 0.012) / slope)
        yield {
            "VCC_V": vcc, "nominal_A": vcc * 10 / (power.LIMIT_TOP_K + 10) / power.SENSE_V_PER_A,
            "min_A": min(points), "max_A": max(points),
            "planning_A": power.PLAN_A, "monitor_outside_RS1_A": battery.UNSENSED_A,
            "margin_to_pack_A": power.CONTINUOUS_A - max(points) - battery.UNSENSED_A,
        }


def input_stress():
    """D1/D2 test points are independent. Only Q1 sees the entire difference.

    D1: Vishay 98838, 45 V bidirectional part, two specified waveforms.
    D2: Littelfuse TPSMB64A-L. The test currents for these clamps differ.
    No credit for the snapback device turning off at a given source current.
    The specified points do not bound overshoot on an actual cable or pack.
    Use an ideal 62 V D8 to illustrate the topology only. A zener specified
    at 6 mA has no guaranteed 62 V ceiling at a different current.
    """
    for name, pack, block, peak in (
        ("full", 42, 42, None), ("discharged_reverse", -42, 0, None),
        ("residual_reverse", -42, 42, None), ("regen_reverse", -42, 55, None),
        ("D1_positive", 55.3, 55.3, 151.6), ("D1_negative", -55.3, 0, 151.6),
        ("D1_negative_held", -55.3, 42, 151.6),
        ("D1_fast_positive", 78.9, 78.9, 1773), ("D1_fast_negative", -78.9, 0, 1773),
        ("D1_fast_negative_held", -78.9, 42, 1773), ("D2_source_open", 0, 75, 7),
        ("D2_source_present", 42, 75, 7),
    ):
        raw = block - pack
        differential = min(raw, 62)
        ks = pack + differential
        current = (block - ks) / R76_OHM
        margin = min(pack + 65, 70 - pack, differential + 5, 75 - differential, Q1_VDS - raw)
        yield {
            "case": name, "pack_V": pack, "block_V": block, "test_pulse_A": peak,
            "pulse_us": "8/20" if "fast" in name else "10/1000" if peak else None,
            "Q1_VDS_V": raw, "Q1_VDS_margin_V": Q1_VDS - raw, "D8_open_U1_margin_V": 75 - raw,
            "ideal_KS_V": ks, "ideal_U1_differential_V": differential, "ideal_D8_mA": current * 1000,
            "ideal_D8_W": differential * current, "ideal_R76_W": R76_OHM * current**2,
            "ideal_absolute_margin_V": round(margin, 4),
            "status": "LIMIT_REACHED" if margin <= 0 else "OUTSIDE_OPERATION"
            if not (-60 <= pack <= 65 and ks <= 65 and differential <= 70)
            else "VERIFY_CLAMP" if current else "REVIEW_ONLY",
        }


def sense_clamp():
    """R76 voltage error at cited CATHODE currents and hypothetical node RC.

    Ignore D8 leakage for this sensitivity calculation. KS is lower than
    BLOCK, so Q1 needs a larger reverse drop to trigger the comparator.
    Neither the quoted currents nor the capacitances bound the errors.
    """
    for ua, cap_pf, factor in product((1.2, 1.7, 2.2, 3.5), (30, 100, 300, 1000), (0.99, 1, 1.01)):
        resistance = R76_OHM * factor
        offset = resistance * ua / 1000
        yield {
            "cathode_uA": ua, "assumed_pF": cap_pf, "R76_ohm": resistance,
            "KS_error_mV": offset, "reverse_typical_mV": 11 + offset,
            "RC_ns": resistance * cap_pf / 1000,
        }


def assist_short():
    """Forward conduction at the instant K3 makes with empty capacitors.

    Stiff source, simple RC with neither opening nor arcing. Contact, BMS
    and wiring impedances are additional to the parallel charge paths.
    In the ideal switch model a single short still leaves one switch off.
    Both channels share EN2. Gate transients are not represented.
    """
    w11 = power.PRECHARGE_R * 0.95
    array = power.ASSIST_CHIP_R * 0.99 / 4
    cases = (
        ("Q6_short", None), ("Q10_short", None),
        ("both_short", 0.04), ("premature_common_enable", power.ASSIST_EXTRA[0]),
    )
    for (fault, extra), voltage, mf, common in product(cases, (32, 36, 42), (4 * power.MIN_MF, 4 * power.MAX_MF, 20, 32), (0, 0.05, 0.20)):
        g = 0 if extra is None else 1 / (array + extra)
        parallel = 1 / (1 / w11 + g)
        r = parallel + common
        tau = mf * r / 1000
        peak = voltage / r
        boost = peak * parallel * g
        integral = boost**2 * tau / 2
        yield {
            "case": fault, "source_V": voltage, "total_mf": mf, "common_ohm": common, "tau_ms": tau * 1000,
            "K3_initial_A": peak, "assist_initial_A": boost, "assist_A2s_no_clearing": integral,
            "per_2512_J_no_clearing": integral * array / 4,
            "over_F7_nominal_melt": integral >= FUSES["F7"].melt_a2s, "over_K3_inrush": peak >= 40,
        }


def assist_gates():
    """Static PG and PG2 drives. Ideal 12 V diode and a low-impedance sink.

    The two sources only approach equality once Q6 conducts. Each gate
    has its own RC and zener. This cannot predict the linear-mode SOA.
    """
    for source, vcc in product((25, 30, 36, 42, 55), (4.7, 5, 5.3)):
        pull_down = 2 * 2200
        pull_up = 4700
        vsg = min(source * pull_up / (pull_up + pull_down), 12)
        sink = (source - vsg) / pull_down
        zener = max(0, sink - vsg / pull_up)
        yield {
            "source_V": source, "VCC_V": vcc, "EN2_V": vcc / (1 + 2200 * 2 / 47000),
            "VSG_assumed_V": vsg, "each_driver_mA": sink * 1000, "each_zener_mA": zener * 1000,
            "each_2010_W": sink**2 * 2200, "each_zener_W": zener * vsg,
            "turnoff_RC_us": 1e6 * pull_up * 100e-9,
        }


def faults():
    """A stuck switch heats RD continuously until isolation, even at zero RPM."""
    for volts, delay_ms in product((30, 36, 42, 55), (4, 20, 40, 100)):
        current = volts / (power.RESISTOR * 0.95)
        yield {
            "voltage_V": volts, "time_ms": delay_ms, "assumed_branch_A": current,
            "RD_W": volts * current, "RD_J": volts * current * delay_ms / 1000,
            "I2t_A2s": current**2 * delay_ms / 1000,
            "RDS_8m_loss_W": current**2 * 0.008, "RDS_16m_loss_W": current**2 * 0.016,
            "source_can_feed_fault": volts <= power.FULL_V,
            "above_HEV_25A": current > 25,
        }


def fuse_loads():
    """Compare stress with component data, without inferring fuse opening time."""
    cases = list(power.precharge())
    for name, condition, amps, integral in (
        ("FMAIN", "plan", power.PLAN_A, None),
        ("FMAIN", "pack_requirement", power.CONTINUOUS_A, None),
        ("FMAIN", "precharge", max(c["peak_with_aux_A"] for c in cases), None),
        ("F1..4", "branch_plan", power.BRANCH_PLAN_A, None),
        ("F1..4", "shorted_RD_42V_40ms", 42 / (power.RESISTOR * 0.95), (42 / (power.RESISTOR * 0.95))**2 * 0.04),
        ("F5", "12V_34W_at_30V", power.CTRL_IN_W / power.LOW_V, None),
        ("F5", "12V_50W_at_30V", pd.current(power.LOW_V, pd.U1_W / power.EFF,
                                            pd.copper(300, 0.326, 80) + pd.W12_EXTRA), None),
        ("F6", "12V_10W_at_30V", power.AUX_W / power.LOW_V, None),
        ("F7", "assist", max(c["assist_peak_A"] for c in cases), max(c["F7_A2s"] for c in cases)),
    ):
        fuse = FUSES[name]
        yield {
            "ref": name, "condition": condition, "part": fuse.part, "nameplate_A": fuse.rating_a,
            "current_A": amps, "rating_fraction": amps / fuse.rating_a, "nominal_melt_A2s": fuse.melt_a2s,
            "pulse_A2s": integral, "pulse_fraction": integral / fuse.melt_a2s if integral is not None else None,
            "interrupt_test_VDC": fuse.interrupt_vdc, "interrupt_A": fuse.interrupt_a,
        }


def thermal_loop():
    """Closed-chain current and open-chain gate response. No thermal lag included."""
    for vcc, resistance in product((4.7, 5.0, 5.3), (0.25, 5, 100, 1000, None)):
        r = 2200
        closed = resistance is not None
        current = vcc / (r + resistance) if closed else 0
        yield {
            "VCC_V": vcc, "loop_ohm": resistance, "closed": closed,
            "loop_mA": current * 1000, "gate_V": vcc - r * current,
            "open_to_3V_us": None if closed else -1e6 * (r + 1000) * 100e-9 * log(1 - 3 / vcc),
        }


def ntc():
    """10 kΩ NTC to GND, 10 kΩ to VCC. Single-beta sensitivity only."""
    for label, code in (
        ("plate_trip", PLATE_TRIP), ("plate_reset", PLATE_REARM),
        ("board_trip", BOARD_TRIP), ("board_reset", BOARD_REARM),
    ):
        ratio = code / (1024 - code)
        for beta in (3435 * 0.97, 3435, 3435 * 1.03):
            celsius = 1 / (1 / 298.15 + log(ratio) / beta) - 273.15
            yield {"limit": label, "ADC": code, "beta_K": beta, "nominal_C": celsius}


def plate_response(kg, plate_kg):
    """Single lump, 900 J/(kg K). No credit for sinks, no case hot-spot prediction."""
    capacity = 900 * plate_kg
    for ambient, hz, resistance in product((25, 40), (0.5, 1, 2, 5), (0.5, 1, 2, 4)):
        watts = power.pulse_j(kg) * hz
        rise = watts * resistance
        tau = capacity * resistance
        yield {
            "air_C": ambient, "events_Hz": hz, "total_W": watts, "plate_kg": plate_kg,
            "assumed_K_W": resistance, "plate_J_K": capacity, "tau_s": tau,
            "mean_60s_C": ambient + rise * (1 - exp(-60 / tau)), "mean_steady_C": ambient + rise,
            "mean_55C_s": -tau * log(1 - (55 - ambient) / rise) if ambient + rise > 55 else None,
        }


def capacitor_pulse(row, events):
    """Integral of the total bank current squared during one recorded pulse.

    For each constant-power segment, Ic = C dV/dt = P/V - G V.
    Therefore the integral of Ic² dt is C [P log(V) - G V²/2].
    The stored switch state applies to the segment after each event.
    """
    integral = peak = 0.0
    watts = row["input_w"]
    for start, end in zip(events, events[1:]):
        if start["event"] == "pulse_end":
            watts = 0
        if start["t_ms"] == end["t_ms"]:
            continue
        v0, v1 = start["bus_v"], end["bus_v"]
        g = start["dump_a_after"] / v0
        peak = max(peak, abs(watts / v0 - g * v0), abs(watts / v1 - g * v1))
        integral += watts * log(v1 / v0) - g * (v1**2 - v0**2) / 2
    return peak, integral * row["cap_mf"] / 1000


def ripple(kg):
    """Ideal pulses, excluding reset to 42 V. Evaluate ESR separately for one local can.

    At an RD edge with approximately constant source current, the change in
    capacitor current is the RD step. The peak is a conservative proxy for
    that step within the ideal trace. No ESR/ESL or ringing in the simulation.
    """
    narrowest = min(r["band_v"] for r in shunt.corners())
    for row, events in power.regen(kg):
        if row["status"] == "STOP_60V" or not row["ohm"]:
            continue
        cap_peak, cap_integral = capacitor_pulse(row, events)
        single = row["case"].startswith("XT_open") or row["case"] == "PDB1_onboard_C_only"
        for hz in (0.5, 1, 2, 5):
            i2t = row["dump_j"] / row["ohm"]
            yield {
                "case": row["case"], "events_Hz": hz, "peak_A": row["peak_a"],
                "RD_path_A2s": i2t, "RD_path_rms_A": sqrt(i2t * hz),
                "RD_path_W": row["dump_j"] * hz, "MOSFET_16m_conduction_W": i2t * hz * 0.016,
                "bank_peak_A": cap_peak, "bank_pulse_A2s": cap_integral,
                "bank_pulse_rms_A": sqrt(cap_integral * hz),
                "single_30m_step_V": row["peak_a"] * 0.030 if single else None,
                "single_30m_pulse_loss_W": cap_integral * hz * 0.030 if single else None,
                "single_band_over_peak_mohm": narrowest * 1000 / row["peak_a"] if single else None,
            }


def tables(kg, plate_kg):
    yield from (
        ("u11_veto", u11_limits()), ("input_limits", current_limits()), ("input_stress", input_stress()),
        ("sense_clamp", sense_clamp()), ("assist_short", assist_short()), ("assist_gates", assist_gates()),
        ("rd_short", faults()), ("fuses", fuse_loads()), ("thermal_loop", thermal_loop()),
        ("ntc", ntc()), ("plate", plate_response(kg, plate_kg)), ("rd_rms", ripple(kg)),
    )

"""10S screening cases, never commands. No credit for battery absorption."""

from itertools import product
from math import ceil, exp, isfinite, log, pi

from ..bus import PLAN_A, V_TARGET, Case, Path, simulate
from ..files import write_csv
from . import shunt, wiring

NOMINAL_V, LOW_V, FULL_V = 36.0, 30.0, 42.0
AH, CONTINUOUS_A = 4.0, 16.0  # pack RFQ only
TRIP_A = 14.0  # nominal firmware comparison
RESISTOR, PRECHARGE_R = 4.7, 4.7  # RDx and W11 are separate physical loads
EXTRA_OHM = 0.10  # path sensitivity including lead and switch
CAP_MF, MIN_MF, MAX_MF = shunt.CAP_MF, shunt.MIN_MF, shunt.MAX_MF
BLEED = 10000
SECOND_DELTA = 60 * 65 / 1024
CLOSE_DELTA = 8 * 65 / 1024  # U9. Verify the true step at K2
CLOSE_TIMEOUT_MS = 360
CTRL_OUT_W, EFF, AUX_W = 25.0, 0.90, 10 / 0.82  # allocate all 10 W of U3
PDB_IDLE_W = shunt.idle_w(FULL_V)
BLEED_W = 4 * FULL_V**2 / BLEED
OVERHEAD_W = CTRL_OUT_W / EFF + AUX_W + PDB_IDLE_W + BLEED_W


def pulse_j(kg):
    if not isfinite(kg) or kg <= 0:
        raise ValueError("invalid installed mass")
    return kg * 9.81 * 0.1


def regen(kg):
    energy = pulse_j(kg)
    # Credit one already biased dump and its local capacitor, even when
    # other branches are connected. Cable inductance is outside the model.
    high = RESISTOR * 1.05
    board = Path(shunt.ON_V, shunt.OFF_V, high + EXTRA_OHM, 50)
    for name, ms, path, cap, joules in [
        ("open_no_shunt", 20, None, MIN_MF, energy),
        ("PDB1_quarter", 20, board, MIN_MF, energy / 4),
        ("PDB1_concentrated", 20, board, MIN_MF, energy),
        ("PDB1_50ms", 50, board, MIN_MF, energy),
        ("PDB1_low_C", 20, board, 0.25, energy),
        ("PDB1_lag", 20, Path(board.on_v, board.off_v, board.ohm, 250), MIN_MF, energy),
        ("PDB1_lag_derated", 20, Path(board.on_v, board.off_v, board.ohm, 250), 1, energy),
        ("PDB1_lag_500us", 20, Path(board.on_v, board.off_v, board.ohm, 500), MIN_MF, energy),
        ("PDB1_onboard_C_only", 20, board, 0.001, energy),
        ("PDB1_no_extra_R", 20, Path(board.on_v, board.off_v, high, 50), MIN_MF, energy),
        ("PDB1_10ms", 10, board, MIN_MF, energy),
        ("PDB1_250W_250us", 10, Path(board.on_v, board.off_v, board.ohm, 250), MIN_MF, 2.5),
        ("PDB1_400W_10ms", 10, board, MIN_MF, 4.0),
        ("PDB1_400W_250us", 10, Path(board.on_v, board.off_v, board.ohm, 250), MIN_MF, 4.0),
    ]:
        yield simulate(Case(name, ms, path, cap, joules))


def sweep(kg):
    for ms, mf, lag, tol, extra in product(
        (10, 20, 50, 100), (0.25, MIN_MF, CAP_MF, MAX_MF), (10, 50, 100, 250), (-5, 0, 5), (0, EXTRA_OHM)
    ):
        path = Path(shunt.ON_V, shunt.OFF_V, RESISTOR * (1 + tol / 100) + extra, lag)
        row, _ = simulate(Case("PDB1", ms, path, mf, pulse_j(kg)))
        yield dict(tol_pct=tol, series_ohm=extra, **row)


def _step_ms(delta, band, resistance, c, load):
    """Constant load. The gap to the source approaches I * R."""
    final = resistance * load
    if delta <= band:
        return 0
    if final >= band:
        return None
    return 1000 * resistance * c * log((delta - final) / (band - final))


def _interval(delta, resistance, c, load, ms):
    """Final voltage difference and integral of squared difference (V² s)."""
    floor = resistance * load
    tau = c * resistance
    e = exp(-ms / (1000 * tau))
    a = delta - floor
    return floor + a * e, (floor**2 * ms / 1000 + 2 * floor * a * tau * (1 - e) +
                           a**2 * tau * (1 - e**2) / 2)


def precharge():
    """K3 applies W11, then Q6 enables the fused 4 x 1.8 Ω assist.

    Conservative 30 ms contact pickup, 2 ms for gate turn-on, one complete
    tick for each sample, 12/20 ms confirmation windows, 60 ms K2 overlap.
    W11 and assist share the same 360 ms deadline. No contact bounce, coil
    tolerance, current trip, conversion error or drive electronics dynamics.
    """
    for mf, tol, load, assist in product(
        (4 * MIN_MF, 4 * CAP_MF, 4 * MAX_MF, 8, 12, 20), (-5, 5), (0, 0.04, 0.12, 0.25, 0.5, 0.75, 1), (True, False)
    ):
        r = PRECHARGE_R * (1 + tol / 100)
        # Sensitivity values for Q6 and the rest of the path, not ratings.
        array = 1.8 / 4 * (1.01 if tol > 0 else 0.99)
        rq = array + (0.20 if tol > 0 else 0.08)
        parallel = r * rq / (r + rq) if assist else r
        c = mf / 1000
        t1 = _step_ms(FULL_V, SECOND_DELTA, r, c, load)
        request = None if t1 is None else 4 * ceil(max(60, t1 + 30) / 4) + 12
        active = request is not None and request < CLOSE_TIMEOUT_MS
        start = request + 2 if active else CLOSE_TIMEOUT_MS + 10
        gap, first = _interval(FULL_V, r, c, load, start - 30)
        t2 = _step_ms(gap, CLOSE_DELTA, parallel, c, load) if active else None
        close = request + 4 * ceil(max(20, t2 + 2) / 4) + 20 if t2 is not None else None
        proceed = close is not None and close < CLOSE_TIMEOUT_MS
        end = close + 30 if proceed else CLOSE_TIMEOUT_MS + 10
        final, second = _interval(gap, parallel, c, load, end - start)
        i2t = second / rq**2 if assist else 0
        yield {
            "total_mf": mf, "W11_ohm": r, "idle_A": load, "assist_fitted": assist,
            "initial_A": FULL_V / r, "initial_W": FULL_V**2 / r,
            "assist_request_ms": request if active else None,
            "assist_R_ohm": rq if assist else None, "assist_step_V": gap if active else None,
            "assist_peak_A": gap / rq if assist and active else 0,
            "peak_total_A": max(FULL_V / r, gap / parallel if active else 0),
            "F7_A2s": i2t, "per_2512_J": i2t * array / 4,
            "delta_at_end_V": final, "close_band_V": CLOSE_DELTA,
            "K2_request_ms": close if proceed else None,
            "K3_request_ms": close + 60 if proceed else CLOSE_TIMEOUT_MS,
            "W11_J": (first + second) / r, "W11_A2s": (first + second) / r**2,
            "short_until_timeout_J": FULL_V**2 / r * (CLOSE_TIMEOUT_MS + 10) / 1000,
            "status": "MODEL_ONLY" if proceed else "NO_CONVERGENCE" if t1 is None or (active and t2 is None)
            else "TIMEOUT",
        }


def residual():
    """One 10 kΩ per fused island. Excludes bias loads and motor generation."""
    for v, mf in product((42, 55, 60), (MIN_MF, CAP_MF, MAX_MF, 3, 5)):
        tau = mf * 1e-3 * BLEED * 1.01
        yield {
            "initial_V": v, "per_branch_mf": mf, "bleed_max_ohm": BLEED * 1.01,
            "initial_bleed_max_W": v**2 / (BLEED * 0.99), "initial_J": mf * v**2 / 2000,
            "to_5V_s": tau * log(v / 5), "to_reset_s": tau * log(v / (23 * 65 / 1024)),
        }


def supply():
    """Input demand with no recovery. Never infer DC current from phase current."""
    fixed = OVERHEAD_W
    for v, drive_w in product((27.5, LOW_V, NOMINAL_V, FULL_V), (0, 100, 200, 400, 600, 800)):
        watts = drive_w + fixed
        yield {
            "voltage_V": v,
            "drive_bus_W": drive_w,
            "pdb1_idle_budget_W": PDB_IDLE_W,
            "bleed_budget_W": BLEED_W,
            "aux_total_W": fixed,
            "input_A": watts / v,
            "max_drive_at_12A_W": v * PLAN_A - fixed,
            "within_12A": watts <= v * PLAN_A and v >= LOW_V,
            "trip_nominal": watts >= v * TRIP_A or v < LOW_V,
            "max_drive_at_16A_W": v * CONTINUOUS_A - fixed,
            "within_16A": watts <= v * CONTINUOUS_A,
            "minutes_80pct_Wh": 60 * NOMINAL_V * AH * 0.8 / watts if watts <= v * PLAN_A and v >= LOW_V else None,
        }


def sag():
    """Constant-power Thevenin sensitivity. Pack AC impedance is not DCIR."""
    fixed = OVERHEAD_W
    for ocv, r, drive_w in product((30.0, 33.0, 36.0, 42.0), (0.05, 0.10, 0.20), (100, 200, 400, 600, 800)):
        demand = drive_w + fixed
        discriminant = ocv**2 - 4 * r * demand
        if discriminant < 0:
            yield {
                "ocv_V": ocv,
                "source_ohm": r,
                "drive_W": drive_w,
                "loaded_V": None,
                "input_A": None,
                "source_loss_W": None,
                "status": "NO_EQUILIBRIUM",
            }
            continue
        v = (ocv + discriminant**0.5) / 2
        current = demand / v
        status = []
        if v < LOW_V:
            status.append("BELOW_DRIVE_THRESHOLD")
        if current > PLAN_A:
            status.append("OVER_12A")
        if current >= TRIP_A:
            status.append("TRIP_14A")
        if current > CONTINUOUS_A:
            status.append("OVER_16A")
        yield {
            "ocv_V": ocv,
            "source_ohm": r,
            "drive_W": drive_w,
            "loaded_V": v,
            "input_A": current,
            "source_loss_W": r * current**2,
            "status": "+".join(status) or "MODEL_ONLY",
        }


def drive():
    for tau, rpm, v in product((2.0, 6.0, 17.0), (30, 50, 100), (30.0, NOMINAL_V)):
        branch = 3 * tau * rpm * 2 * pi / 60 / 0.8
        total_a = (4 * branch + OVERHEAD_W) / v
        yield {
            "torque_Nm": tau,
            "rpm": rpm,
            "voltage_V": v,
            "one_branch_A": branch / v,
            "all_axes_input_A": total_a,
            "within_12A": total_a <= PLAN_A,
            "trip_nominal": total_a >= TRIP_A,
            "within_16A": total_a <= CONTINUOUS_A,
        }


def voltage_drop(length_mm):
    """Worst direction of the initial -1% set accuracy only, no transient budget."""
    if length_mm <= 0 or not isfinite(length_mm):
        raise ValueError("W13 length")
    for current, contacts_mohm, pairs in product((3.0, 5.0), (5.0, 10.0, 20.0), (1, 2)):
        # Copper at 20 C, 0.326 mm² per wire, two plug interfaces per wire.
        wire_pair = 0.0175 * (2 * length_mm / 1000) / 0.326
        loop = (wire_pair + 4 * contacts_mohm / 1000) / pairs + 0.002
        yield {
            "length_mm": length_mm,
            "current_A": current,
            "contact_mohm": contacts_mohm,
            "pairs": pairs,
            "loop_mohm": loop * 1000,
            "loss_W": current**2 * loop,
            "pi_V": 4.95 - current * loop,
        }


def discharge_budget(kg):
    """Necessary screens for a constant pulse. No other shunt credited."""
    for cap_mf, ms in product((0.25, MIN_MF, CAP_MF, MAX_MF, 1, 2), (10, 20, 50, 100)):
        watts = pulse_j(kg) * 1000 / ms
        window_j = cap_mf / 2000 * (V_TARGET**2 - shunt.ON_V**2)
        shunt_w = V_TARGET**2 / (1.05 * RESISTOR + EXTRA_OHM)
        yield {
            "path": "PDB1",
            "on_v": shunt.ON_V,
            "target_v": V_TARGET,
            "cap_mf": cap_mf,
            "pulse_ms": ms,
            "input_W": watts,
            "trigger_to_target_J": window_j,
            "to_target_if_off_us": window_j / watts * 1e6,
            "full_on_at_target_W": shunt_w,
            "power_margin_W": shunt_w - watts,
            "max_input_at_50us_W": min(shunt_w, window_j / 50e-6),
            "max_input_at_250us_W": min(shunt_w, window_j / 250e-6),
            "peak_A_at_55V_low_R": V_TARGET / (RESISTOR * 0.95),
        }


def thermal_budget(kg):
    """First-order thermal requirement at one shared plate, not a temperature prediction."""
    # One event for the entire robot, conservatively allocate all heat to
    # the same case. A second table row cannot be counted as another sink.
    for ambient, hz in product((25, 40, 50), (0.5, 1, 2, 5, 10)):
        average = pulse_j(kg) * hz
        yield {
            "local_air_C": ambient,
            "whole_events_per_s": hz,
            "assumed_J_per_event": pulse_j(kg),
            "average_W": average,
            "case_budget_C": 60,
            "case_to_air_max_K_per_W": (60 - ambient) / average,
        }


def auxiliary():
    """Coil rail, before any credit for hot windings or PWM holding.

    Sensitivity to 0/20 °C copper, 75 ohms ±10%, full rated voltage
    including ±5%. The extra 100 mA is a shared budget for U4 and indicators.
    No transient-regulation, bounce or coil clamp model.
    """
    for coils, v, tol, cold_c in product((2, 3), (11.4, 12, 12.6), (-0.1, 0, 0.1), (0, 20)):
        r = 75 * (1 + tol) * (1 + 0.00393 * (cold_c - 20))
        current = coils * v / r
        load = current + 0.100
        yield {
            "coils": coils, "rail_V": v, "coil_tol_pct": tol * 100, "initial_C": cold_c,
            "coil_each_A": v / r, "coil_total_W": v * current, "aux_A": load,
            "margin_to_833mA": 833 - 1000 * load, "margin_to_10W": 10 - v * load,
        }


def sense():
    """Sensitivity of raw ADC and hard comparator thresholds to local VCC.

    Ideal bandgap with nearest-code quantisation, nominal resistors and
    100 mV/A high-side gain. Not an uncertainty bound or a calibration.
    """
    for vcc, bg5, vb in product((4.75, 5.0, 5.25), (205, 225, 245), (30, 36, 42)):
        vref = vcc * 10 / (17.4 + 10)
        bg = round(bg5 * 5 / vcc)
        raw = round(1024 * vb / (13 * vcc))
        corrected = (raw * bg5 + bg // 2) // bg
        yield {
            "VCC_V": vcc, "bg_at_5V": bg5, "bandgap_code": bg, "input_V": vb,
            "raw_ADC": raw, "scaled_ADC": corrected, "scaled_V": 65 * corrected / 1024,
            "U5_under_V": 13 * vref, "U5_stop_loop_V": 4.9 * vref,
            "U5_over_A": vref / 0.100, "U11_veto_delta_V": vcc,
        }


def contact_step():
    """K2 closure sensitivity after precharge, with a stiff source.

    Effective ESR and total loop resistance are hypotheses. The staggered
    samples, divider error and contact motion can make the actual step higher.
    RC step only, no cable inductance, ongoing motor current or bounce.
    """
    for delta, r, mf in product((CLOSE_DELTA, 1, 2), (0.02, 0.05, 0.1, 0.2), (4 * MAX_MF, 12, 20)):
        c = mf / 1000
        yield {
            "delta_V": delta, "loop_mohm": r * 1000, "total_mf": mf,
            "peak_A": delta / r, "tau_us": c * r * 1e6,
            "I2t_A2s": c * delta**2 / (2 * r), "loss_J": c * delta**2 / 2,
        }


def save(folder, kg):
    shunt.output(folder, pulse_j(kg))
    rows, events = [], []
    for row, trace in regen(kg):
        rows.append(row)
        events.extend(trace)
        print(f"{row['case']:25} {row['peak_v']:.2f} V {row['status']}")
    write_csv(folder / "regen.csv", rows)
    write_csv(folder / "regen_events.csv", events)
    write_csv(folder / "regen_sweep.csv", sweep(kg))
    write_csv(folder / "precharge.csv", precharge())
    write_csv(folder / "residual.csv", residual())
    write_csv(folder / "pwr1_coils.csv", auxiliary())
    write_csv(folder / "pwr1_sense.csv", sense())
    write_csv(folder / "pwr1_closure.csv", contact_step())
    write_csv(folder / "discharge_budget.csv", discharge_budget(kg))
    write_csv(folder / "thermal_budget.csv", thermal_budget(kg))
    write_csv(folder / "supply.csv", supply())
    write_csv(folder / "sag.csv", sag())
    write_csv(folder / "drive.csv", drive())
    length = next(r["stock_mm"] for r in wiring.stock() if r["route"] == "W13")
    write_csv(folder / "W13_drop.csv", voltage_drop(length))

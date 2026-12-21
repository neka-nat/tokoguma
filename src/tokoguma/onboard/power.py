"""10S screening cases, never commands. No credit for battery absorption."""

from itertools import groupby, product
from math import exp, isfinite, log, pi

from ..bus import BRANCH_FUSE_A, PLAN_A, V_TARGET, Case, Path, simulate
from ..files import write_csv
from . import battery, shunt, wiring

NOMINAL_V, LOW_V, FULL_V = battery.NOMINAL_V, battery.LOW_V, battery.FULL_V
AH, CONTINUOUS_A = battery.AH, battery.REQUIRED_A  # minimum continuous pack rating
DESIGN_A = PLAN_A * 0.85  # retain 15% for transients in motion estimates
BRANCH_PLAN_A = BRANCH_FUSE_A * 0.75  # provisional 25 °C planning fraction
RS02_KT, RS02_R_LL, RS02_RATED_NM = 1.22, 0.58, 6.0
TRIP_A = 14.0  # nominal firmware comparison
SENSE_V_PER_A = 0.0025 * 50  # RS1 and INA240A2
LIMIT_TOP_K = 17.8  # R30, common U5 threshold with R31 = 10 kΩ
RESISTOR, PRECHARGE_R = 2.0, 4.7  # RDx and W11 are separate physical loads
EXTRA_OHM = 0.10  # path sensitivity including lead and switch
CAP_MF, MIN_MF, MAX_MF = shunt.CAP_MF, shunt.MIN_MF, shunt.MAX_MF
BLEED = 10000
SECOND_DELTA = 72 * 65 / 1024
ASSIST_CHIP_R = 1.5
# Q6 and Q10 in series, F7 and copper. Screening assumptions, not SOA.
# F7's nominal cold resistance is 32.2 mΩ. Allow 2 × 120 mΩ for hot switches.
ASSIST_EXTRA = (0.11, 0.30)
VETO_RATIO = 120_000 / 100_000  # R66/R67, mirror R63/R64 at EQN
FIRST_RISE_MS, HALF_RISE_MS, ASSIST_LIMIT_MS = 80, 160, 100
CLOSE_DELTA = 8 * 65 / 1024  # U9. Verify the true step at K2
CLOSE_TIMEOUT_MS = 600
CTRL_OUT_W, EFF, AUX_W = 25.0, 0.90, 10 / 0.82  # allocate all 10 W of U3
PDB_IDLE_W = shunt.idle_w(FULL_V)
BLEED_W = 8 * FULL_V**2 / BLEED
OVERHEAD_W = CTRL_OUT_W / EFF + AUX_W + PDB_IDLE_W + BLEED_W + battery.IDLE_W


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
        ("PDB1_onboard_C_only", 20, board, shunt.LOCAL_MIN_MF, energy),
        ("XT_open_10ms", 10, board, shunt.LOCAL_MIN_MF, energy),
        ("XT_open_250us", 10, Path(board.on_v, board.off_v, board.ohm, 250), shunt.LOCAL_MIN_MF, energy),
        ("XT_open_derated_250us", 10, Path(board.on_v, board.off_v, board.ohm, 250), 0.72, energy),
        ("XT_open_no_shunt", 20, None, shunt.LOCAL_MIN_MF, energy),
        ("local_cap_open", 20, board, 0.001, energy),
        ("PDB1_overload", 5, board, MIN_MF, energy),
        ("PDB1_no_extra_R", 20, Path(board.on_v, board.off_v, high, 50), MIN_MF, energy),
        ("PDB1_10ms", 10, board, MIN_MF, energy),
        ("PDB1_250W_250us", 10, Path(board.on_v, board.off_v, board.ohm, 250), MIN_MF, 2.5),
        ("PDB1_400W_10ms", 10, board, MIN_MF, 4.0),
        ("PDB1_400W_250us", 10, Path(board.on_v, board.off_v, board.ohm, 250), MIN_MF, 4.0),
    ]:
        yield simulate(Case(name, ms, path, cap, joules))


def sweep(kg):
    for ms, mf, lag, tol, extra in product(
        (10, 20, 50, 100), (0.25, shunt.LOCAL_MIN_MF, shunt.LOCAL_MF, shunt.LOCAL_MAX_MF, MIN_MF, CAP_MF, MAX_MF), (10, 50, 100, 250), (-5, 0, 5), (0, EXTRA_OHM)
    ):
        path = Path(shunt.ON_V, shunt.OFF_V, RESISTOR * (1 + tol / 100) + extra, lag)
        row, _ = simulate(Case("PDB1", ms, path, mf, pulse_j(kg)))
        yield dict(tol_pct=tol, series_ohm=extra, **row)


def _interval(delta, resistance, c, load, ms):
    """Final voltage difference and integral of squared difference (V² s)."""
    floor = resistance * load
    tau = c * resistance
    e = exp(-ms / (1000 * tau))
    a = delta - floor
    return floor + a * e, (floor**2 * ms / 1000 + 2 * floor * a * tau * (1 - e) +
                           a**2 * tau * (1 - e**2) / 2)


def charge_case(mf, tol, load, assist, source=FULL_V, extra=None):
    """Mirror the 4 ms decision windows with an ideal ADC and constant load.

    K3 and K2 pick up in 30 ms. The Q6/Q10 pair responds after 2 ms.
    Model an additional 10 ms to interrupt an aborted charge. No credit
    for a partial W11 current reduction when K2 closes early. The gate
    request alone does not prove that both conduct. Source sag, bounce,
    component temperature, faults and sampling errors need separate tests.
    """
    r = PRECHARGE_R * (1 + tol / 100)
    array = ASSIST_CHIP_R / 4 * (1.01 if tol > 0 else 0.99)
    if extra is None:
        extra = ASSIST_EXTRA[1 if tol > 0 else 0]
    rq = array + extra
    parallel = r * rq / (r + rq)
    c = mf / 1000
    request = closed = step = None
    confirmations = 0
    reason = "TIMEOUT"
    for ms in range(32, CLOSE_TIMEOUT_MS, 4):
        if request is None:
            gap, _ = _interval(source, r, c, load, ms - 30)
            if (ms >= FIRST_RISE_MS and gap > 0.8 * source) or (ms >= HALF_RISE_MS and gap > 0.5 * source):
                reason = "SLOW_RISE"
                break
            confirmations = confirmations + 1 if ms >= 60 and gap <= SECOND_DELTA else 0
            # Four readings at 4 ms spacing cover a 12 ms interval.
            if confirmations == 4:
                request = ms
                step, _ = _interval(source, r, c, load, request + 2 - 30)
                confirmations = 0
        else:
            elapsed = ms - request
            if elapsed >= ASSIST_LIMIT_MS:
                reason = "ASSIST_TIMEOUT"
                break
            gap, _ = _interval(step, parallel if assist else r, c, load, elapsed - 2)
            confirmations = confirmations + 1 if elapsed >= 20 and gap <= CLOSE_DELTA else 0
            if confirmations == 6:  # 20 ms from first to last reading
                closed = ms
                reason = "MODEL_ONLY"
                break
    else:
        ms = CLOSE_TIMEOUT_MS
    end = ms + (30 if closed else 10)
    active = assist and request is not None
    start = request + 2 if active else end
    gap, first = _interval(source, r, c, load, start - 30)
    final, second = _interval(gap, parallel, c, load, end - start)
    i2t = second / rq**2
    peak = max(source / r, gap / parallel if active else 0)
    return {
        "source_V": source, "total_mf": mf, "W11_ohm": r, "idle_A": load, "assist_fitted": assist,
        "initial_A": source / r, "initial_W": source**2 / r, "assist_extra_ohm": extra if assist else None,
        "assist_request_ms": request, "assist_R_ohm": rq if assist else None, "assist_step_V": step,
        "assist_peak_A": gap / rq if active else 0, "peak_total_A": peak,
        "peak_with_aux_A": peak + (CTRL_OUT_W / EFF + AUX_W + battery.IDLE_W) / source,
        "F7_A2s": i2t, "per_2512_J": i2t * array / 4, "assist_path_extra_J": i2t * extra,
        "delta_at_end_V": final, "close_band_V": CLOSE_DELTA,
        "K2_request_ms": closed, "K3_release_ms": closed + 60 if closed else ms,
        "W11_J": (first + second) / r, "W11_A2s": (first + second) / r**2,
        "short_to_first_check_J": source**2 / r * (FIRST_RISE_MS + 10) / 1000,
        "status": reason,
    }


def precharge():
    """Total bus capacitance includes four connected pairs plus unknown drives."""
    for mf, tol, load, extra, source in product(
        (4 * MIN_MF, 4 * CAP_MF, 4 * MAX_MF, 16, 20, 24, 32),
        (-5, 5), (0, 0.04, 0.12, 0.25, 0.5, 0.75, 0.9, 1, 1.25), (*ASSIST_EXTRA, None), (32, 36, FULL_V)
    ):
        yield charge_case(mf, tol, load, extra is not None, source, extra)


def residual():
    """No load except populated bleeders. Include separated and open paths."""
    for name, mf, count in (
        ("pair_min", MIN_MF, 2), ("pair", CAP_MF, 2), ("pair_max", MAX_MF, 2),
        ("PWR1_after_XT", 1.2 * shunt.PWR_MF, 1), ("PDB1_after_XT", shunt.LOCAL_MAX_MF, 1),
        ("pair_one_bleeder_open", MAX_MF, 1), ("pair_plus_drive_one_bleeder", 5, 1),
        ("isolated_no_bleeder", shunt.LOCAL_MAX_MF, 0)
    ):
        for v in (42, 55, 60):
            resistance = BLEED * 1.01 / count if count else None
            tau = mf * 1e-3 * resistance if count else None
            yield {
                "path": name, "initial_V": v, "per_branch_mf": mf, "bleeders": count,
                "bleed_max_ohm": resistance, "each_bleed_max_W": v**2 / (BLEED * 0.99) if count else 0,
                "initial_J": mf * v**2 / 2000,
                "to_5V_s": tau * log(v / 5) if count else None,
                "to_reset_s": tau * log(v / (23 * 65 / 1024)) if count else None,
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
            "pack_monitor_budget_W": battery.IDLE_W,
            "aux_total_W": fixed,
            "input_A": watts / v,
            "max_drive_with_reserve_W": v * DESIGN_A - fixed,
            "max_drive_at_12A_W": v * PLAN_A - fixed,
            "within_12A": watts <= v * PLAN_A and v >= battery.DRIVE_V,
            "trip_nominal": watts >= v * TRIP_A or v < battery.DRIVE_V,
            "max_drive_at_16A_W": v * CONTINUOUS_A - fixed,
            "within_16A": watts <= v * CONTINUOUS_A,
            "minutes_80pct_Wh": 60 * NOMINAL_V * AH * 0.8 / watts if watts <= v * PLAN_A and v >= battery.DRIVE_V else None,
        }


def sag():
    """Constant-power Thevenin sensitivity. Pack AC impedance is not DCIR."""
    fixed = OVERHEAD_W
    for ocv, r, drive_w in product((LOW_V, 33.0, NOMINAL_V, FULL_V), battery.SOURCE_OHM, (100, 200, 400, 600, 800)):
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
        if v < battery.DRIVE_V:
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


def axis_input(torque, rpm, winding_c=80, idle_w=2):
    """RS02 motoring or holding, shaft torque and Kt on the same output.

    Balanced sinusoidal phase currents, line-to-line DC resistance assumed
    at 20 °C. No assertion that the motor can reach the requested point.
    90% mechanical, 95% inverter efficiency and idle loss are hypotheses.
    """
    if min(torque, rpm, idle_w) < 0 or not all(map(isfinite, (torque, rpm, winding_c, idle_w))):
        raise ValueError("motoring case requires nonnegative, finite inputs")
    phase_rms = torque / RS02_KT
    copper_w = 1.5 * phase_rms**2 * RS02_R_LL * (1 + 0.00393 * (winding_c - 20))
    shaft_w = torque * rpm * 2 * pi / 60
    return (shaft_w / 0.90 + copper_w) / 0.95 + idle_w


def drive():
    """Simultaneous identical demands, one to four active legs.

    Unloaded controllers still draw idle power. Leg fuses see the two
    bleeders and local bias in addition to motor input.
    """
    leg_fixed = (PDB_IDLE_W + BLEED_W) / 4
    for tau, rpm, v, winding_c, legs in product(
        (2.0, 4.0, RS02_RATED_NM, 17.0), (0, 15, 30, 50, 100),
        (LOW_V, NOMINAL_V, FULL_V), (20, 80), (1, 2, 3, 4)
    ):
        axis_w = axis_input(tau, rpm, winding_c)
        branch_a = (3 * axis_w + leg_fixed) / v
        total_a = (3 * legs * axis_w + 3 * (4 - legs) * axis_input(0, 0) + OVERHEAD_W) / v
        yield {
            "torque_Nm": tau, "rpm": rpm, "voltage_V": v, "winding_C": winding_c,
            "active_legs": legs, "phase_rms_A": tau / RS02_KT,
            "shaft_W": tau * rpm * 2 * pi / 60, "one_axis_input_W": axis_w,
            "one_branch_A": branch_a, "pack_input_A": total_a,
            "within_rated_torque": tau <= RS02_RATED_NM,
            "within_branch_plan": branch_a <= BRANCH_PLAN_A,
            "within_reserve": total_a <= DESIGN_A and branch_a <= BRANCH_PLAN_A and v >= battery.DRIVE_V,
            "within_12A": total_a <= PLAN_A and v >= battery.DRIVE_V,
            "trip_nominal": total_a >= TRIP_A or v < battery.DRIVE_V,
            "within_16A": total_a <= CONTINUOUS_A,
        }


def holding(rows):
    """Use all four legs of a single static CAD pose, including the swing leg."""
    keys = ("height_mm", "shift_mm", "lifted", "swing_x_mm", "lift_mm", "added_kg")
    for pose, group in groupby(rows, key=lambda r: tuple(r[k] for k in keys)):
        legs = list(group)
        if len(legs) != 4 or len({leg["leg"] for leg in legs}) != 4:
            raise ValueError("expected four simultaneous leg torques")
        if legs[0]["margin_mm"] <= 0:
            continue
        torques = [[leg[k] for k in ("haa_Nm", "hfe_Nm", "kfe_Nm")] for leg in legs]
        peak = max(map(max, torques))
        for v, winding_c in product((LOW_V, NOMINAL_V, FULL_V), (20, 80)):
            demand = [sum(axis_input(t, 0, winding_c) for t in leg) for leg in torques]
            branch = (max(demand) + (PDB_IDLE_W + BLEED_W) / 4) / v
            total = (sum(demand) + OVERHEAD_W) / v
            yield {
                **dict(zip(keys, pose, strict=True)), "voltage_V": v, "winding_C": winding_c,
                "peak_Nm": peak, "peak_phase_rms_A": peak / RS02_KT,
                "max_branch_A": branch, "pack_A": total,
                "within_rated_torque": peak <= RS02_RATED_NM,
                "within_reserve": total <= DESIGN_A and branch <= BRANCH_PLAN_A and v >= battery.DRIVE_V,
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
    for cap_mf, ms in product((0.25, shunt.LOCAL_MIN_MF, shunt.LOCAL_MF, shunt.LOCAL_MAX_MF, MIN_MF, CAP_MF, MAX_MF), (10, 20, 50, 100)):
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
            "case_budget_C": 55,
            "case_to_air_max_K_per_W": (55 - ambient) / average,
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
    125 mV/A high-side gain. Not an uncertainty bound or a calibration.
    """
    for vcc, bg5, vb in product((4.75, 5.0, 5.25), (205, 225, 245), (30, 36, 42)):
        vref = vcc * 10 / (LIMIT_TOP_K + 10)
        bg = round(bg5 * 5 / vcc)
        raw = round(1024 * vb / (13 * vcc))
        corrected = (raw * bg5 + bg // 2) // bg
        yield {
            "VCC_V": vcc, "bg_at_5V": bg5, "bandgap_code": bg, "input_V": vb,
            "raw_ADC": raw, "scaled_ADC": corrected, "scaled_V": 65 * corrected / 1024,
            "U5_under_V": 13 * vref, "U5_stop_loop_V": 4.9 * vref,
            "U5_over_A": vref / SENSE_V_PER_A, "U11_veto_delta_V": VETO_RATIO * vcc,
        }


def contact_step():
    """K2 closure sensitivity after precharge, with a stiff source.

    Effective ESR and total loop resistance are hypotheses. The staggered
    samples, divider error and contact motion can make the actual step higher.
    RC step only, no cable inductance, ongoing motor current or bounce.
    """
    for delta, r, mf in product((CLOSE_DELTA, 1, 2), (0.02, 0.05, 0.1, 0.2), (4 * MIN_MF, 4 * MAX_MF, 20)):
        c = mf / 1000
        yield {
            "delta_V": delta, "loop_mohm": r * 1000, "total_mf": mf,
            "peak_A": delta / r, "below_40A": delta / r < 40, "tau_us": c * r * 1e6,
            "I2t_A2s": c * delta**2 / (2 * r), "loss_J": c * delta**2 / 2,
        }


def tables(kg, plate_kg):
    """Shared inventory for generating and auditing the electrical calculations."""
    from . import protection

    yield from protection.tables(kg, plate_kg)
    yield from shunt.tables(pulse_j(kg))
    rows, events = [], []
    for row, trace in regen(kg):
        rows.append(row)
        events.extend(trace)
    yield "regen", rows
    yield "regen_events", events
    yield "regen_sweep", sweep(kg)
    yield "precharge", precharge()
    yield "residual", residual()
    yield "pwr1_coils", auxiliary()
    yield "pwr1_sense", sense()
    yield "pwr1_closure", contact_step()
    yield "discharge_budget", discharge_budget(kg)
    yield "thermal_budget", thermal_budget(kg)
    yield "supply", supply()
    yield "sag", sag()
    yield from battery.tables()
    yield "drive", drive()
    length = next(r["stock_mm"] for r in wiring.stock() if r["route"] == "W13")
    yield "W13_drop", voltage_drop(length)


def save(folder, kg):
    from . import loads, radiator

    plate = loads.component("spreader", radiator.plate())[0]
    for name, rows in tables(kg, plate.kg):
        if name == "regen":
            for row in rows:
                print(f"{row['case']:25} {row['peak_v']:.2f} V {row['status']}")
        write_csv(folder / f"{name}.csv", rows)

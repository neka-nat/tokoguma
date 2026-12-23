"""Offline evidence reduction. Never opens a bus, issues a start or releases a build."""

from __future__ import annotations

import csv
import math
from pathlib import Path

from .bus import BRANCH_FUSE_A, PLAN_A, V_START, V_TARGET
from .files import write_csv
from .onboard.battery import DRIVE_V, window

POWER = (
    "t_us",
    "bat_v",
    "block_v",
    "ks_v",
    "mid_v",
    "pre_v",
    "bus_v",
    "branch_v",
    "kfe_v",
    "bat_a",
    "branch_a",
    "w11_v",
    "w11_a",
    "assist_a",
    "rd_v",
    "rd_a",
    "pi_v",
    "aux12_v",
    "ts_open",
    "stop",
    "drive",
    "reset",
    "start",
)
LEG = (
    "t_s",
    "fz_n",
    "fy_n",
    "tip_mm",
    "fork_mm",
    "backlash_deg",
    "haa_c",
    "hfe_c",
    "kfe_c",
    "socket_c",
    "yoke_c",
)
THERMAL = (
    "t_s", "w11_c", "rd1_c", "rd2_c", "rd3_c", "rd4_c", "pwr1_c", "relay_c",
    "plate_c", "ts1_c", "ts2_c", "ts3_c", "ts4_c", "ts5_c", "converter_c",
    "terminal_c", "cap_c", "ambient_c",
)
PD = ("t_us", "pd_in_v", "w13_a", "port_v", "pi_v", "usb_a", "pd_5v5a", "full_load")
F5 = ("t_us", "u1_in_v", "f5_a")
U2 = ("t_us", "tp6_v", "tp3_v", "tp5_v", "pd_in_v", "w13_a", "full_load")
PD_TEMP = (
    "t_s", "usb_a", "pd_5v5a", "ambient_c", "u1_case_c", "u2_top_c",
    "j2_c", "w13_c", "kf301_c", "pd1_hot_c", "usb_source_c", "usb_load_c",
)
SCHEMAS = {
    "power": POWER, "leg": LEG, "thermal": THERMAL,
    "pd": PD, "f5": F5, "pd-temp": PD_TEMP, "u2": U2,
}


def templates(directory):
    # Headers only. Never replace a measurement, even on repeated builds.
    for name, fields in SCHEMAS.items():
        path = directory / f"{name}.csv"
        if not path.exists():
            write_csv(path, [], columns=fields)


def samples(path: Path, columns):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != list(columns):
            raise ValueError(f"{path}: expected header {','.join(columns)}")
        previous = None
        for line, data in enumerate(reader, 2):
            try:
                row = {name: float(value) for name, value in data.items()}
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{path}:{line}: missing or extra field, or invalid number") from exc
            if not all(map(math.isfinite, row.values())):
                raise ValueError(f"{path}:{line}: non-finite sample")
            now = row[columns[0]]
            if previous is not None and now <= previous:
                raise ValueError(f"{path}:{line}: time must increase")
            previous = now
            yield row


def _power(row):
    # Positive current is from the source toward the load. Each boundary
    # is reported separately. Never add battery and branch return energy.
    return {
        "bat_return_j": max(0, -row["bat_v"] * row["bat_a"]),
        "branch_return_j": max(0, -row["branch_v"] * row["branch_a"]),
        "w11_j": row["w11_v"] * row["w11_a"],
        "rd_j": row["rd_v"] * row["rd_a"],
    }


def inspect_power(path, *, voltage_error, max_gap, stop_limit=None):
    """A stop capture must include run, request, drive-off, release and hold.

    A subsequent enable edge requires a fresh reset and then a fresh start
    edge. This is an observation of independent signals, not a safety relay.
    """
    if (
        not math.isfinite(voltage_error)
        or voltage_error < 0
        or not math.isfinite(max_gap)
        or max_gap <= 0
        or (stop_limit is not None and (not math.isfinite(stop_limit) or stop_limit <= 0))
    ):
        raise ValueError("invalid measurement settings")
    prev = previous_power = None
    high, low = {}, {}
    energy = {}
    last_gap = 0
    issues = set()
    stopped_at = release = reset = None
    latched = armed = False
    delays = []
    # Flag a definite excursion beyond the entire modelled U13 rising range.
    # A lower peak can still trigger a particular unit. Review all excursions
    # above the pack's 42 V ceiling separately.
    ov = max(r["pack_max_V"] for r in window() if r["input"] == "OV" and r["assert_clear"])
    n = 0
    i2t = {"battery": 0, "branch": 0, "assist": 0, "rd": 0}
    for n, row in enumerate(samples(path, POWER), 1):
        t = row["t_us"]
        if any(row[k] not in (0, 1) for k in POWER[-5:]):
            raise ValueError("flags must be 0 or 1")
        # Require fresh button edges after an observed fault at J1 even if
        # regenerated voltage remains downstream. Use a separate uncertainty
        # review for marginal samples. This is not a reconstructed U13 trip.
        outside = row["bat_v"] + voltage_error < DRIVE_V or row["bat_v"] - voltage_error > ov
        if row["drive"] and row["bat_v"] - voltage_error < DRIVE_V:
            issues.add("pack_undervoltage_review")
        row["stop_request"] = row["stop"] or row["ts_open"] or outside
        row["q1_vds_v"] = row["block_v"] - row["bat_v"]
        row["u1_diff_v"] = row["ks_v"] - row["bat_v"]
        row["r76_v"] = row["block_v"] - row["ks_v"]
        for k in (*POWER[1:-5], "q1_vds_v", "u1_diff_v", "r76_v"):
            high[k] = max(row[k], high.get(k, -math.inf))
            low[k] = min(row[k], low.get(k, math.inf))
        watts = _power(row)
        if prev is not None:
            gap = t - prev["t_us"]
            last_gap = max(gap, last_gap)
            if gap > max_gap:
                issues.add("sampling_gap")
            for key, signal in (("battery", "bat_a"), ("branch", "branch_a"), ("assist", "assist_a"), ("rd", "rd_a")):
                i2t[key] += 0.5 * (prev[signal] ** 2 + row[signal] ** 2) * gap * 1e-6
            for k, value in watts.items():
                energy[k] = energy.get(k, 0) + 0.5 * (value + previous_power[k]) * gap * 1e-6
        else:
            begin = t
            if row["stop_request"]:
                issues.add("missing_pretrigger")

        if row["stop_request"]:
            if prev and not prev["stop_request"]:
                if not prev["drive"]:
                    issues.add("stop_without_prior_drive")
                stopped_at = t
                release = reset = None
                armed = False
            latched = True
        elif prev and prev["stop_request"]:
            release = t
            if stopped_at is not None:
                issues.add("release_before_drive_off")
        if stopped_at is not None and not row["drive"]:
            delays.append(t - stopped_at)
            stopped_at = None

        if latched and prev:
            if row["drive"] and not prev["drive"]:
                if not armed or row["stop_request"]:
                    issues.add("unexpected_restart")
                latched = armed = False
            elif not row["drive"] and not row["stop_request"] and release is not None:
                if row["reset"] and not prev["reset"] and t > release:
                    reset = t
                if row["start"] and not prev["start"] and reset is not None and t > reset:
                    armed = True
        prev, previous_power = row, watts
    if n < 2:
        raise ValueError("need at least two measured samples")
    if not all(math.isfinite(x) for x in (*energy.values(), *i2t.values(), t - begin)):
        raise ValueError("non-finite integrated result")
    if stop_limit is not None:
        if not delays or stopped_at is not None or release is None or t <= release:
            issues.add("incomplete_stop_capture")
        if any(d + last_gap > stop_limit for d in delays):
            issues.add("stop_too_slow_with_sampling_uncertainty")
    elif delays or stopped_at is not None:
        issues.add("stop_limit_not_supplied")
    for k in ("bat_v", "bus_v", "branch_v", "kfe_v"):
        if high[k] + voltage_error > V_TARGET:
            issues.add(f"over_target_{k}")
        if low[k] < -voltage_error:
            issues.add(f"negative_voltage_{k}")
    if low["u1_diff_v"] - 2 * voltage_error <= -5 or high["u1_diff_v"] + 2 * voltage_error >= 75:
        issues.add("U1_differential_limit")
    if low["bat_v"] - voltage_error <= -65 or high["bat_v"] + voltage_error >= 70:
        issues.add("U1_input_limit")
    if high["q1_vds_v"] + 2 * voltage_error >= 150:
        issues.add("Q1_VDS_limit")
    if (high["ks_v"] + voltage_error > 65 or high["u1_diff_v"] + 2 * voltage_error > 70
            or low["bat_v"] - voltage_error < -60 or high["bat_v"] + voltage_error > 65):
        issues.add("U1_operating_limit")
    if high["r76_v"] - 2 * voltage_error > 0.1 or low["r76_v"] + 2 * voltage_error < -0.1:
        issues.add("sense_clamp_review")
    if low["bat_a"] < 0:
        issues.add("source_reverse_current_review")
    # Review peak samples. Fuse operation also depends on pulse time, heat
    # and repetition. The feed current probe must be on the fused lead.
    if high["bat_a"] > PLAN_A:
        issues.add("pack_budget_review")
    if high["bat_v"] + voltage_error > V_START:
        issues.add("charge_limit_review")
    if max(abs(low["branch_a"]), high["branch_a"]) >= BRANCH_FUSE_A:
        issues.add("branch_current_review")
    if energy["rd_j"] < 0 or energy["w11_j"] < 0:
        issues.add("dump_probe_polarity")
    return {
        "status": "REVIEW_ONLY",
        "samples": n,
        "duration_us": t - begin,
        "max_gap_us": last_gap,
        "high": high,
        "low": low,
        "energy": energy,
        "integral_A2s": i2t,
        "stop_delays_us": delays,
        "issues": sorted(issues),
    }


def _capture(path, fields, probe_error, current_error, max_gap, report):
    """Stream a single synchronised capture. Never interpolate missing samples."""
    if not all(math.isfinite(x) and x > 0 for x in (probe_error, current_error, max_gap)):
        raise ValueError("positive, finite probe errors and maximum sample gap required")
    high, low, issues = {}, {}, set()
    time_key = fields[0]
    unit = time_key.removeprefix("t_")
    n = 0
    largest = 0
    for n, row in enumerate(samples(path, fields), 1):
        t = row[time_key]
        if n == 1:
            start = last = t
        gap = t - last
        largest = max(largest, gap)
        if gap > max_gap:
            issues.add("sampling_gap")
        for k in fields[1:]:
            high[k] = max(high.get(k, -math.inf), row[k])
            low[k] = min(low.get(k, math.inf), row[k])
        yield row, gap, issues
        last = t
    if n < 2 or not math.isfinite(t - start):
        raise ValueError("need at least two measured samples with finite duration")
    report.update(status="REVIEW_ONLY", samples=n, high=high, low=low, issues=issues)
    report["duration_" + unit] = t - start
    report["max_gap_" + unit] = largest


def inspect_pd(path, *, voltage_error, current_error, max_gap, min_load_s):
    """PD1 input, both ends of the USB-C bridge and actual PD contract.

    full_load marks the requested plateau. Never infer a contract from VBUS,
    current or the source's capabilities. One capture per start/thermal state.
    """
    from .onboard import pd

    if not math.isfinite(min_load_s) or min_load_s <= 0 or current_error >= 1:
        raise ValueError("specify positive load time and current uncertainty below 1 A")
    report = {}
    best = over = 0
    plateau = excursion = None
    lowest = worst_drop = lowest_eta = contract_start = load_start = None
    first = True
    contracted = False
    for row, gap, issues in _capture(path, PD, voltage_error, current_error, max_gap, report):
        t = row["t_us"]
        contract, requested = row["pd_5v5a"], row["full_load"]
        if contract not in (0, 1) or requested not in (0, 1):
            raise ValueError("PD contract and full-load flags must be 0 or 1")
        if first and contract:
            issues.add("missing_precontract_capture")
        first = False
        if contract and contract_start is None:
            contract_start = t
        if gap > max_gap:
            plateau = excursion = None
        vin, current = row["pd_in_v"], row["w13_a"]
        port, pi, usb = row["port_v"], row["pi_v"], row["usb_a"]
        if min(port, pi, vin) < -voltage_error or min(usb, current) < -current_error:
            issues.add("reverse_or_probe_polarity")
        if current + current_error >= pd.TRIP_LOW:
            issues.add("W13_trip_margin_review")
            if excursion is None:
                excursion = t
            over = max(over, t - excursion)
        else:
            excursion = None
        if vin + voltage_error > 24 or ((contract or requested) and vin - voltage_error < 7):
            issues.add("PD1_input_review")
        if max(port, pi) + voltage_error > pd.PI_MAX:
            issues.add("USB_overvoltage_review")
        # 4.815 - 0.015 can round one ULP above the strict 4.8 V lower limit.
        low = math.nextafter(min(port, pi) - voltage_error, -math.inf)
        if (contract or requested) and low <= pd.PI_MIN:
            issues.add("USB_undervoltage_review")
        if requested and not contracted:
            issues.add("missing_prior_5V5A_contract")
        if contracted and not contract:
            issues.add("lost_5V5A_contract")
        contracted = contracted or bool(contract)
        if not contract and (requested or usb - current_error > 3):
            issues.add("missing_5V5A_contract")
        if usb - current_error > 5:
            issues.add("USB_overcurrent_review")
        if requested:
            if load_start is None:
                load_start = t
            drop = port - pi
            worst_drop = drop if worst_drop is None else max(worst_drop, drop)
            lowest = pi if lowest is None else min(lowest, pi)
            if drop < -2 * voltage_error:
                issues.add("bridge_probe_or_backfeed_review")
            if abs(usb - 5) > current_error:
                issues.add("USB_load_review")
            # Instantaneous comparison with the low-efficiency design point.
            # Storage current and unsynchronised probes can bias this estimate.
            pin = (vin + voltage_error) * (current + current_error)
            pout = (port - voltage_error) * (usb - current_error)
            if not all(map(math.isfinite, (drop, pin, pout))):
                raise ValueError("non-finite PD measurement result")
            if pin < pout:
                issues.add("power_balance_review")
            if current <= current_error:
                issues.add("W13_current_missing")
            if pin > 0 and port >= voltage_error and usb >= current_error:
                eta = pout / pin
                if not math.isfinite(eta):
                    raise ValueError("non-finite PD efficiency")
                lowest_eta = eta if lowest_eta is None else min(eta, lowest_eta)
                if eta < 0.85:
                    issues.add("PD1_efficiency_review")
        if requested and contract and abs(usb - 5) <= current_error:
            if plateau is None:
                plateau = t
            best = max(best, t - plateau)
        else:
            plateau = None
    if load_start is None or best / 1e6 < min_load_s:
        issues.add("insufficient_continuous_5A_capture")
    if over >= pd.TIMER_MS * 1000:
        issues.add("W13_typical_timer_review")
    report.update(first_contract_us=contract_start, first_load_us=load_start,
                  min_load_PD1_efficiency_lower=lowest_eta,
                  longest_5A_s=best * 1e-6, min_load_pi_v=lowest,
                  max_load_bridge_drop_v=worst_drop, longest_W13_over_us=over,
                  issues=sorted(issues))
    return report


def inspect_u2(path, *, voltage_error, current_error, max_gap):
    """One start and load cycle on the isolated secondary, with TP4 as reference.

    Use the 11 V and 9 V observation levels from the transient report. The
    voltage at TP5 cannot establish load current, a trip or the latch state.
    """
    from .onboard import pd

    report = {}
    first_in = first_out = first_load = first_low = returned = None
    high_start = peak_at = peak = worst_drop = min_in = None
    was_loaded = loaded_span = False
    longest = 0
    for row, gap, issues in _capture(path, U2, voltage_error, current_error, max_gap, report):
        t, vin, out, monitor = (row[k] for k in U2[:4])
        remote, amps, requested = row["pd_in_v"], row["w13_a"], row["full_load"]
        if requested not in (0, 1):
            raise ValueError("full_load must be 0 or 1")
        if not gap and (max(abs(vin), abs(out), abs(remote), abs(monitor)) > voltage_error
                        or abs(amps) > current_error or requested):
            issues.add("missing_pretrigger")
        if gap > max_gap:
            high_start = None
        if min(vin, out, monitor, remote) < -voltage_error or amps < -current_error:
            issues.add("reverse_or_probe_polarity")
        if max(vin, out) + voltage_error > 18 or monitor + voltage_error > 6:
            issues.add("U2_voltage_review")
        if remote + voltage_error > 24 or (requested and remote - voltage_error < 7):
            issues.add("PD1_input_review")
        if first_in is None and vin - voltage_error >= 11:
            first_in = t
        if out - voltage_error >= 11:
            if first_out is None:
                first_out = t
            elif first_low is not None and returned is None:
                returned = t
        elif first_out is not None and out - voltage_error < 9:
            issues.add("TP3_dropout_review")
            if first_low is None:
                first_low = t
        if peak is None or amps > peak:
            peak, peak_at = amps, t
        if amps + current_error >= pd.TRIP_LOW:
            issues.add("W13_trip_margin_review")
            if high_start is None:
                high_start = t
            longest = max(longest, t - high_start)
        else:
            high_start = None
        if requested:
            loaded_span |= was_loaded and gap <= max_gap
            if first_load is None:
                first_load = t
            if not was_loaded and (first_out is None or t <= first_out or out - voltage_error < 11):
                issues.add("load_before_observed_rise")
            if amps <= current_error:
                issues.add("W13_current_missing")
            drop = out - remote
            if not math.isfinite(drop):
                raise ValueError("non-finite lead drop")
            if drop < -2 * voltage_error:
                issues.add("W13_probe_or_backfeed_review")
            worst_drop = drop if worst_drop is None else max(worst_drop, drop)
            min_in = remote if min_in is None else min(min_in, remote)
        was_loaded = bool(requested)
    if first_in is None or first_out is None:
        issues.add("missing_12V_start")
    if not loaded_span:
        issues.add("missing_load_interval")
    if longest >= pd.TIMER_MS * 1000:
        issues.add("W13_typical_timer_review")
    report.update(first_tp6_11v_us=first_in, first_tp3_11v_us=first_out, first_load_us=first_load,
                  first_tp3_below_9v_us=first_low, next_tp3_11v_us=returned,
                  peak_W13_at_us=peak_at, longest_W13_over_us=longest,
                  min_load_PD1_v=min_in, max_load_W13_drop_v=worst_drop,
                  protection="NOT_ASSESSED", issues=sorted(issues))
    return report


def inspect_f5(path, *, voltage_error, current_error, max_gap):
    """One primary-side turn-on pulse, including pretrigger and settling."""
    from .onboard.protection import F5_REVIEW_FRACTION, FUSES

    report = {}
    integral = upper = previous = previous_upper = 0
    fuse = FUSES["F5"]
    reached_input_range = False
    for row, gap, issues in _capture(path, F5, voltage_error, current_error, max_gap, report):
        v, a = row["u1_in_v"], abs(row["f5_a"])
        if not gap and (abs(v) > voltage_error or a > current_error):
            issues.add("missing_pretrigger")
        if row["f5_a"] < -current_error or v < -voltage_error:
            issues.add("reverse_or_probe_polarity")
        if v + voltage_error > 75:
            issues.add("U1_input_review")
        if v - voltage_error >= 18:
            reached_input_range = True
        elif reached_input_range:
            issues.add("U1_input_dropout_review")
        high = a + current_error
        integral += (previous * previous + a * a) * gap * 0.5e-6
        upper += (previous_upper * previous_upper + high * high) * gap * 0.5e-6
        previous, previous_upper = a, high
    if not math.isfinite(upper):
        raise ValueError("non-finite integrated result")
    if v - voltage_error < 18 or high >= 0.75 * fuse.rating_a or row["f5_a"] <= current_error:
        issues.add("incomplete_start_or_settling")
    if upper >= F5_REVIEW_FRACTION * fuse.melt_a2s:
        issues.add("F5_repetition_review")
    if upper >= fuse.melt_a2s:
        issues.add("F5_melt_review")
    report.update(integral_A2s=integral, with_probe_error_A2s=upper,
                  nominal_melt_fraction=upper / fuse.melt_a2s, issues=sorted(issues))
    return report


def inspect_pd_temp(path, *, temperature_error, current_error, max_gap, min_load_s):
    """Long, slower recording under a sustained USB load, separate from start-up.

    Never turn component surface temperature into junction or conductor temperature.
    The test plan, cooling conditions and equilibrium criterion belong to the record.
    """
    if not math.isfinite(min_load_s) or min_load_s <= 0 or current_error >= 1:
        raise ValueError("specify positive load time and current uncertainty below 1 A")
    report = {}
    begin = None
    best = 0
    rises = {}
    for row, gap, issues in _capture(path, PD_TEMP, temperature_error, current_error, max_gap, report):
        if row["pd_5v5a"] not in (0, 1):
            raise ValueError("PD contract flag must be 0 or 1")
        if gap > max_gap:
            begin = None
        if row["pd_5v5a"] and abs(row["usb_a"] - 5) <= current_error:
            if begin is None:
                begin = row["t_s"]
            best = max(best, row["t_s"] - begin)
        else:
            issues.add("load_or_contract_interrupted")
            begin = None
        for field in PD_TEMP[4:]:
            rise = row[field] - row["ambient_c"]
            if not math.isfinite(rise):
                raise ValueError("non-finite temperature rise")
            rises[field] = max(rises.get(field, -math.inf), rise)
        # RECOM RP50-AW maximum case, UL AWM Style 1007 insulation rating.
        if row["u1_case_c"] + temperature_error >= 110:
            issues.add("U1_case_temperature_review")
        if row["w13_c"] + temperature_error >= 80:
            issues.add("W13_temperature_review")
    if best < min_load_s:
        issues.add("insufficient_continuous_5A_capture")
    report.update(longest_5A_s=best, max_rise_C=rises,
                  equilibrium="NOT_ASSESSED", issues=sorted(issues))
    return report


def inspect_slow(path, kind):
    """Measured extrema and residual. No invented temperature or load limits."""
    fields = SCHEMAS[kind]
    high, low = {}, {}
    n = 0
    for n, row in enumerate(samples(path, fields), 1):
        if n == 1:
            start = row
        for k in fields[1:]:
            high[k] = max(row[k], high.get(k, -math.inf))
            low[k] = min(row[k], low.get(k, math.inf))
    if n < 2:
        raise ValueError("need at least two measured samples")
    report = {
        "status": "REVIEW_ONLY",
        "samples": n,
        "duration_s": row["t_s"] - start["t_s"],
        "high": high,
        "low": low,
        "issues": [],
    }
    if kind == "thermal":
        report["hottest_switch_C"] = max(high[f"ts{i}_c"] for i in range(1, 6))
        report["hottest_resistor_C"] = max(high[k] for k in ("w11_c", "rd1_c", "rd2_c", "rd3_c", "rd4_c"))
        if high["plate_c"] >= 55 or high["pwr1_c"] >= 48 or report["hottest_switch_C"] >= 55:
            report["issues"].append("thermal_trip_region_review")
    if kind == "leg":
        if any(abs(v[k]) > 1 for v in (start, row) for k in ("fz_n", "fy_n")):
            report["issues"].append("unloaded_endpoints_missing")
        elif max(abs(low[k]) for k in ("fz_n", "fy_n")) <= 1 and max(high["fz_n"], high["fy_n"]) <= 1:
            report["issues"].append("load_missing")
        else:
            report["residual_tip_mm"] = row["tip_mm"] - start["tip_mm"]
            report["residual_fork_mm"] = row["fork_mm"] - start["fork_mm"]
    return report

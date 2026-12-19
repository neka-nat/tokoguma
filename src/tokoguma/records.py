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
SCHEMAS = {"power": POWER, "leg": LEG, "thermal": THERMAL}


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

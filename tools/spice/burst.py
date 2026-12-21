"""Repeated braking with continuous capacitor state. Offline comparison only.

Use the same one-leg shunt and generator as regen. An open W3 allows the
isolated KFE circuit to be solved alone. Do not drive this calculation with
the downsampled plots. Everything here uses the full transient.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from tokoguma.onboard import shunt

from . import board, regen, run
from .cases import regen_cases
from .engine import Deck, Engine, edges, truncate

# Nippon Chemi-Con KYC. Multipliers and ratings at 105 C. Sources and
# comparison limits are given in docs/main/simulation.md#sim-ripple.
FREQ = (120, 1000, 10000, 100000)
KYC = {
    1200: (3.35, (0.60, 0.87, 0.95, 1.00)),
    820: (2.70, (0.60, 0.87, 0.95, 1.00)),
    470: (2.82, (0.50, 0.85, 0.94, 1.00)),
    330: (2.15, (0.50, 0.85, 0.94, 1.00)),
    220: (1.94, (0.40, 0.82, 0.93, 1.00)),
}
COUNT = 3
STEP_US = 0.8
MIN_STEP_US = 0.2


@dataclass(frozen=True)
class Trial:
    circuit: regen.Regen
    hz: int
    uf: int
    # Each additional (mF, ESR) element has its own 12 nH and current probe.
    others: tuple[tuple[float, float], ...] = ()
    # Optional independent KFE bank with the same passives. Only the
    # comparator corner may differ. The motor and pulse source stay common.
    second: str = ""

    @property
    def bank(self):
        p = self.circuit
        first = (p.extra_mf, p.extra_esr) if self.local else (p.cap, p.esr)
        return (first, *self.others)

    @property
    def suffixes(self):
        return ("", "b", "c", "d", "e")[: len(self.bank)]

    @property
    def local(self):
        return self.circuit.cut == "W3"

    @property
    def period(self):
        return 1 / self.hz


def comparisons():
    base = {p.name: p for p in regen_cases()}
    low = base["release_2200"]
    for name in ("width_fast_10", "filter_90_2200"):
        yield Trial(base[name], 5, 1200)
    for ms, rd, hz in [
        (20, 1.90, 5),
        (20, 1.98, 5),
        (20, 2.00, 5),
        (20, 2.20, 5),
        (40, 2.00, 5),
        (40, 2.00, 2),
        (60, 2.00, 5),
        (60, 2.00, 2),
    ]:
        key = f"low_{ms}_{round(rd * 100)}_{hz}"
        yield Trial(replace(low, name=key, ms=ms, rd=rd), hz, 1200)
    for ms in (20, 40, 60):
        for mismatch in (False, True):
            # Compare the current PDB1 reservoir with two 470 uF cans.
            # +/-20% C, same ESL. ESR imbalance is a sensitivity assumption.
            key = f"two_{ms}_" + ("skew" if mismatch else "equal")
            a = replace(low, name=key, ms=ms, rd=2, cap=0.376, esr=0.037)
            b = (0.376, 0.037)
            if mismatch:
                a = replace(a, cap=0.564, esr=0.0185)
            yield Trial(a, 5, 470, (b,))
            if ms == 60 and mismatch:
                yield Trial(replace(a, name="two_60_skew_2"), 2, 470, (b,))
    # Only this added shunt can absorb energy on the KFE side of W3.
    local = base["split_kfe_W3_42"]
    yield Trial(local, 5, 820)
    # Same isolated KFE, now split the reservoir. Keep a separate
    # inductance and current probe for each can. For 700 W use the
    # reduced capacitance and raised ESR of split_pair_470 (per can).
    pair = base["split_pair_470"]
    equal = replace(
        local,
        name="kfe_700_equal",
        extra_mf=pair.extra_mf / 2,
        extra_esr=2 * pair.extra_esr,
    )
    b = (equal.extra_mf, equal.extra_esr)
    yield Trial(equal, 5, 470, (b,))
    yield Trial(
        replace(equal, name="kfe_700_skew", extra_mf=0.564, extra_esr=0.037),
        5,
        470,
        (b,),
    )
    # Long pulse with the lower release threshold. Compare the *same*
    # extra board and stimulus at two rates, with and without imbalance.
    slow = replace(local, ms=60, corner="low", rd=2.0, extra_mf=0.656, extra_esr=0.037)
    for hz in (5, 2):
        yield Trial(replace(slow, name=f"kfe_60_single_{hz}"), hz, 820)
        pair = replace(slow, name=f"kfe_60_equal_{hz}", extra_mf=0.376)
        b = (0.376, 0.037)
        yield Trial(pair, hz, 470, (b,))
        skew = replace(pair, name=f"kfe_60_skew_{hz}", extra_mf=0.564, extra_esr=0.0185)
        yield Trial(skew, hz, 470, (b,))

    # Keep the same isolated KFE, 12.234 J and 5 Hz. Compare only
    # the bank, then change the two local dump resistors. Per-can ESR
    # and capacitance are deliberately skewed in opposite directions.
    for uf, n, esr in ((470, 2, 0.037), (330, 3, 0.050), (220, 4, 0.065)):
        rest = ((round(uf * 0.0008, 6), esr),) * (n - 1)
        bank = replace(slow, extra_mf=round(uf * 0.0012, 6), extra_esr=esr / 2)
        if uf != 470:
            yield Trial(replace(bank, name=f"kfe_{uf}_series"), 5, uf, rest)
        # Each of the two 4.7 ohm resistors at -5%. Ignore additional
        # temperature drift here. The single-pulse deck also uses +5%.
        pair = replace(bank, name=f"kfe_{uf}_parallel", parallel_rd=4.465, rd_count=2)
        yield Trial(pair, 5, uf, rest)
        if uf == 220:
            yield from compact_banks(pair, rest, local.ms)


def compact_banks(pair, rest, fast_ms):
    """220 uF parts. Keep identical stimuli when comparing dump groups."""
    for width in (20, 40):
        yield Trial(
            replace(pair, name=f"kfe_220_parallel_{width}", ms=width), 5, 220, rest
        )
    yield Trial(
        replace(pair, name="kfe_220_equal", extra_mf=rest[0][0], extra_esr=rest[0][1]),
        5,
        220,
        rest,
    )
    yield Trial(replace(pair, name="kfe_220_low_r", parallel_rd=4.3), 5, 220, rest)
    yield Trial(replace(pair, name="kfe_220_2hz"), 2, 220, rest)

    # W3 open and one of the two KFE paths disconnected. The remaining
    # 20 mm branch sees the entire pulse. It has its own 3 kohm supply.
    for code, low, high in (("6r8", 6.6, 7.0), ("8r2", 8.0, 8.5)):
        for width in (20, 40, 60, 700):
            name = f"kfe_twin_{code}_{width}"
            if width == 700:
                active = replace(
                    pair,
                    name=name,
                    ms=fast_ms,
                    parallel_rd=high,
                    corner="high",
                    extra_mf=0.264,
                    extra_esr=0.065,
                )
                parts = ((0.132, 0.195),) * 2
            else:
                active = replace(pair, name=name, ms=width, parallel_rd=low)
                parts = rest[:2]
            yield Trial(active, 5, 220, parts)
            if code == "6r8":
                opposite = "low" if active.corner == "high" else "high"
                for suffix, corner in (
                    ("matched", active.corner),
                    ("offset", opposite),
                ):
                    yield Trial(
                        replace(active, name=f"{name}_{suffix}"), 5, 220, parts, corner
                    )

    # Single-pulse matrix uses the high resistance point for overvoltage.
    # Also check the lower resistance point here for charging current.
    for label, n, count, low, high, feed in (
        ("220", 4, 2, 4.465, 4.935, 3000),
        ("quad", 4, 4, 9.5, 10.5, 2626),
        ("mpt_4", 4, 4, 8.0, 8.5, 2626),
        ("mpt_5", 5, 4, 8.0, 8.5, 3000),
    ):
        prefix = f"kfe_{label}_"
        other = (rest[0],) * (n - 1)
        slow = replace(pair, rd_count=count, parallel_rd=low, extra_feed=feed)
        if label == "quad":
            yield Trial(
                replace(slow, name=prefix + "low_r", parallel_rd=9), 5, 220, other
            )
        # Cross the two bias feeds so we can isolate the effect of
        # the fifth capacitor at the same 60 ms / 5 Hz stimulus.
        if label.startswith("mpt_"):
            alternate = 3000 if n == 4 else 2626
            yield Trial(
                replace(slow, name=f"{prefix}60_{alternate}", extra_feed=alternate),
                5,
                220,
                other,
            )
        if count == 4:
            for width in (20, 40, 60):
                yield Trial(
                    replace(slow, name=prefix + str(width), ms=width), 5, 220, other
                )
            yield Trial(
                replace(slow, name=prefix + "fault", fault="leg_open"), 5, 220, other
            )
        for fault in ("", "leg_open") if count == 4 else ("",):
            fast = replace(
                slow,
                name=prefix + "700" + ("_fault" if fault else ""),
                ms=fast_ms,
                fault=fault,
                corner="high",
                parallel_rd=high,
                extra_mf=0.264,
                extra_esr=0.065,
            )
            yield Trial(fast, 5, 220, ((0.132, 0.195),) * (n - 1))


def deck(trial):
    p = trial.circuit
    if (
        p.branches
        or p.intact
        or p.source_ohm is not None
        or p.fault not in ("", "leg_open")
        or p.initial != 42
        or p.vendor
        or p.sources != ("kfe",)
        or p.extra_parallel != 1
        or p.haa_uf
        or not 0 < p.edge_us * 1e-3 < p.ms
        or trial.hz <= 0
        or not 0 < p.step_us <= 2
        or len(trial.bank)
        not in {1200: (1,), 820: (1,), 470: (2,), 330: (3,), 220: (3, 4, 5)}.get(
            trial.uf, ()
        )
        or any(
            len(part) != 2 or not all(0 < x < np.inf for x in part)
            for part in trial.others
        )
        or not p.valid_group()
        or (
            trial.second
            and (
                not trial.local
                or trial.uf != 220
                or len(trial.bank) != 3
                or p.rd_count != 2
                or p.fault
                or trial.second not in ("low", "high")
                or regen.values(trial.second)["hyst"] != regen.values(p.corner)["hyst"]
            )
        )
        or (p.parallel_rd is not None and not trial.local)
        or (trial.uf in (330, 220) and not trial.local)
        or min(p.rd, p.cap, p.esr, p.joules) <= 0
        or (trial.uf == 820 and not trial.local)
        or (trial.uf == 1200 and trial.local)
        or trial.uf not in KYC
    ):
        raise ValueError(f"{p.name}: invalid burst topology")
    duration = p.ms * 1e-3
    if trial.local:
        if (
            p.extra != "split"
            or p.tap("extra") != "kfe"
            or not p.extra_mf
            or p.extra_mf <= 0
            or not p.extra_esr
            or p.extra_esr <= 0
            or not p.stub_mm
            or p.stub_mm <= 0
        ):
            raise ValueError("missing KFE shunt")
        # W3 is an ideal open. Only the local 20 mm stubs remain.
        # Keep a single motor terminal C and its ESR.
        p = replace(p, cap=p.extra_mf, esr=p.extra_esr)
        path = "\n".join(
            [
                regen.motor_cap(p, "kfe", ""),
                regen.generator(p, duration, "kfe"),
                regen.stub(p, "extra"),
            ]
        )
        bus = "extra"
        init = "kfe"
    else:
        if p.injection != "lumped" or p.extra or p.cut:
            raise ValueError("expected an isolated XT")
        path, _ = regen.drive_path(p, duration)
        bus = init = "bus"

    def branch(circuit, node, index):
        other = "\n".join(
            f".nodeset v(x{index}.store{x})=42" for x in trial.suffixes[1:]
        )
        guesses = "\n".join(regen.brake_guesses(f"x{index}"))
        sub = f"""
.subckt brake{index} bus high
{regen.channel(circuit, name=node if trial.local else "4", others=trial.others)}
.ends brake{index}
X{index} {node} high brake{index}
{guesses}
{other}
.nodeset v({node})=42
"""
        probes = f" v({node}) v(x{index}.gate) i(l.x{index}.lrd)"
        for x in trial.suffixes:
            probes += f" v(x{index}.store{x}) i(l.x{index}.lcap{x})"
        return sub, probes

    first, probes = branch(p, bus, 4)
    body = f"""
{regen.models(p)}
{first}
.nodeset v(kfe)=42 v(drive)=42
{regen.excitation(p, COUNT, trial.period, init)}
{path}
"""
    probes = "v(kfe) i(vregen)" + probes
    if trial.second:
        other = replace(p, extra="twin", corner=trial.second)
        second, extra = branch(other, "kfe2", 5)
        body += second + regen.stub(other, "kfe2", 2) + "\n"
        probes += extra
    return Deck(p.name, body, probes, COUNT * trial.period, p.step_us * 1e-6)


def spectrum(current, seconds, uf):
    """One-sided mean-square by bin. Exclude DC from the ripple estimate."""
    amps, factors = KYC[uf]
    n = len(current)
    if n < 2 or not 0 < seconds < np.inf or not np.isfinite(current).all():
        raise ValueError("invalid current series")
    f = np.fft.rfftfreq(n, seconds / n)
    power = np.abs(np.fft.rfft(current) / n) ** 2
    power[1:] *= 2
    if n % 2 == 0:
        power[-1] /= 2
    rms = np.sqrt(power.sum())
    power[0] = 0
    lo, hi = f < FREQ[0], f > FREQ[-1]
    # The manufacturer tabulates four points. Use log-frequency
    # interpolation and, separately, the lower frequency bracket.
    mult = np.interp(np.log10(np.maximum(1, f)), np.log10(FREQ), factors)
    lower = np.array(factors)[np.maximum(0, np.searchsorted(FREQ, f, side="right") - 1)]
    eq = np.sqrt((power / mult**2).sum())
    return {
        "fft_A": rms,
        "low_A": np.sqrt(power[lo].sum()),
        "high_A": np.sqrt(power[hi].sum()),
        "equiv_A": eq,
        "lower_step_A": np.sqrt((power / lower**2).sum()),
        "rated_A": amps,
        "ratio": eq / amps,
    }


def ripple(t, current, uf):
    # Uniform samples at >= 3 MHz, no duplicate endpoint. Check the FFT
    # against the integral on the original variable-step grid. The integral
    # below is exact for linear interpolation between consecutive samples.
    if len(t) < 2 or t[0] != 0 or not np.all(np.diff(t) > 0) or len(t) != len(current):
        raise ValueError("invalid ripple time series")
    n = 1 << int(np.ceil(np.log2(max(2, t[-1] * 3e6))))
    y = np.interp(np.arange(n) * (t[-1] / n), t, current)
    result = spectrum(y, t[-1], uf)
    i, j = current[:-1], current[1:]
    mean_sq = np.sum(np.diff(t) * (i * i + i * j + j * j)) / (3 * t[-1])
    if abs(result["fft_A"] - np.sqrt(mean_sq)) > 0.01:
        raise ValueError("resampling changed RMS current")
    return {
        "rms_A": np.sqrt(mean_sq),
        "mean_A": np.trapezoid(current, t) / t[-1],
        "peak_A": np.max(abs(current)),
        **result,
    }


def _branch(trial, w, bus, index):
    p = trial.circuit
    nodes = [bus, "v(kfe)"]
    before = w["time"] < regen.START
    stores = [f"v(x{index}.store{x})" for x in trial.suffixes]
    if (
        not before.any()
        or any(
            np.max(abs(w[node][before] - p.initial)) > 0.03 for node in nodes + stores
        )
        or np.max(abs(w[f"v(x{index}.gate)"][before])) > 0.2
    ):
        raise ValueError(f"{p.name}: initial energy")
    w, stopped = truncate(w, nodes, regen.V_LIMIT)
    if stopped:
        raise ValueError(f"{p.name}: 60 V, incomplete burst, no ripple result")
    t, motor = w["time"], w["v(kfe)"]
    if not np.isclose(t[-1], COUNT * trial.period, rtol=1e-8) or t[0] != 0:
        raise ValueError(f"{p.name}: incomplete burst")
    pulses = []
    power = w["i(vregen)"] * motor
    rd = p.dump_ohm("extra") if trial.local else p.rd
    load = w[f"i(l.x{index}.lrd)"] ** 2 * rd
    count = p.parallel_count("extra")

    def energy(x, start, end, section):
        return np.trapezoid(
            np.r_[np.interp(start, t, x), x[section], np.interp(end, t, x)],
            np.r_[start, t[section], end],
        )

    for k in range(COUNT):
        start, end = k * trial.period, (k + 1) * trial.period
        a, b = np.searchsorted(t, [start, end], side="right")
        s = slice(a, b)

        joules = energy(power, start, end, s)
        if abs(joules / p.joules - 1) > 0.0005:
            raise ValueError(f"{p.name}: incorrect energy in pulse {k + 1}")
        pulses.append(
            {
                "case": p.name,
                "pulse": k + 1,
                "start_V": np.interp(start + regen.START, t, motor),
                "max_V": max(w[node][s].max() for node in nodes),
                "input_J": joules,
                "rd_J": energy(load, start, end, s),
                "end_V": np.interp(end, t, motor),
            }
        )
    total = sum(x["rd_J"] for x in pulses)
    if abs(total - np.trapezoid(load, t)) > 1e-6:
        raise ValueError(f"{p.name}: resistor energy mismatch")
    caps = []
    for suffix, (mf, esr) in zip(trial.suffixes, trial.bank, strict=True):
        side = ("" if index == 4 else "2") + (suffix or "a")
        amps = w[f"i(l.x{index}.lcap{suffix})"]
        item = ripple(t, amps, trial.uf)
        caps.append(
            dict(
                case=p.name,
                side=side,
                nominal_uF=trial.uf,
                effective_mF=mf,
                esr_mohm=esr * 1000,
                **item,
                esr_W=esr * item["rms_A"] ** 2,
            )
        )
    peak = max(x["max_V"] for x in pulses)
    ratio = max(x["ratio"] for x in caps)
    row = {
        "case": p.name,
        "hz": trial.hz,
        "ms": p.ms,
        "step_us": p.step_us,
        "rd_ohm": rd,
        "parallel_rd_each_ohm": p.parallel_rd,
        "active_rd_count": count,
        "fault": p.fault,
        "feed_ohm": p.extra_feed if trial.local else shunt.BIAS_R,
        "cap_count": len(caps),
        "nominal_uF": trial.uf,
        "peak_V": peak,
        "max_rd_J": max(x["rd_J"] for x in pulses),
        "rd_W": total / t[-1],
        "each_parallel_W": total / (count * t[-1]) if count else None,
        "each_parallel_peak_W": load.max() / count if count else None,
        "each_parallel_max_J": max(x["rd_J"] for x in pulses) / count
        if count
        else None,
        "ons": len(edges(t, w[f"v(x{index}.gate)"], 6)),
        "equiv_A": max(c["equiv_A"] for c in caps),
        "lower_step_A": max(c["lower_step_A"] for c in caps),
        "rated_A": KYC[trial.uf][0],
        "ratio": ratio,
        "over_nominal": bool(ratio > 1),
        "over_step": bool(any(c["lower_step_A"] > c["rated_A"] for c in caps)),
        "over_55V": bool(peak > regen.V_TARGET),
    }
    return row, caps, pulses


def analyze(trial, w):
    """Sum actual dump energy, keeping the hottest element and each can."""
    bus = "v(extra)" if trial.local else "v(bus)"
    row, caps, pulses = _branch(trial, w, bus, 4)
    row.update(
        branch_count=1,
        secondary_corner=trial.second,
        first_rd_W=row["rd_W"],
        second_rd_W=None,
    )
    for pulse in pulses:
        pulse.update(first_rd_J=pulse["rd_J"], second_rd_J=None)
    if trial.second:
        other, parts, energy = _branch(trial, w, "v(kfe2)", 5)
        for a, b in zip(pulses, energy, strict=True):
            a["max_V"] = max(a["max_V"], b["max_V"])
            a["second_rd_J"] = b["rd_J"]
            a["rd_J"] += b["rd_J"]
        caps.extend(parts)
        row.update(
            branch_count=2,
            second_rd_W=other["rd_W"],
            max_rd_J=max(p["rd_J"] for p in pulses),
        )
        for key in ("active_rd_count", "cap_count", "rd_W", "ons"):
            row[key] += other[key]
        for key in (
            "peak_V",
            "each_parallel_W",
            "each_parallel_peak_W",
            "each_parallel_max_J",
            "equiv_A",
            "lower_step_A",
            "ratio",
            "over_nominal",
            "over_step",
            "over_55V",
        ):
            row[key] = max(row[key], other[key])
    return row, caps, pulses


class NotConverged(ValueError):
    """Only a finite numerical discrepancy can trigger a finer repeat."""


def compare(coarse, fine):
    """Compare integral and RMS quantities. Keep switch counts and
    individual starting voltages visible, as their phase can drift.
    """
    a, ac, ap = coarse
    b, bc, bp = fine
    key = b["case"]
    if (
        a["case"] != key + "_coarse"
        or a["step_us"] != 2 * b["step_us"]
        or not 0 < a["step_us"] < np.inf
        or len(ac) != a["cap_count"]
        or len(bc) != b["cap_count"]
        or len(ap) != COUNT
        or len(bp) != COUNT
        or a["branch_count"] != b["branch_count"]
        or a["secondary_corner"] != b["secondary_corner"]
    ):
        raise ValueError(f"{key}: wrong repeat")
    for flag in ("over_nominal", "over_step", "over_55V"):
        if a[flag] != b[flag]:
            raise ValueError(f"{key}: timestep changed {flag}")
    checks = []

    def check(x, y, field, tol=None, label=""):
        delta = abs(x[field] - y[field])
        if not np.isfinite(delta):
            raise ValueError(f"{key}: nonfinite {label}{field}")
        checks.append(
            {
                "case": key,
                "coarse_us": a["step_us"],
                "fine_us": b["step_us"],
                "field": label + field,
                "coarse": x[field],
                "fine": y[field],
                "abs_delta": delta,
                "tolerance": tol,
            }
        )

    check(a, b, "peak_V", 0.1)
    check(a, b, "rd_W", 0.5)
    check(a, b, "max_rd_J", 0.15)
    if b["branch_count"] == 2:
        for field in ("first_rd_W", "second_rd_W"):
            check(a, b, field, 0.5)
    if a["active_rd_count"] != b["active_rd_count"]:
        raise ValueError(f"{key}: different resistor count")
    if b["active_rd_count"]:
        check(a, b, "each_parallel_peak_W", 2)
    check(a, b, "ons")
    for x, y in zip(ac, bc, strict=True):
        if x["side"] != y["side"] or x["nominal_uF"] != y["nominal_uF"]:
            raise ValueError(f"{key}: different capacitors")
        for field in ("rms_A", "equiv_A", "lower_step_A"):
            check(x, y, field, 0.035, y["side"] + "_")
    for i, (x, y) in enumerate(zip(ap, bp, strict=True), 1):
        if x["pulse"] != i or y["pulse"] != i:
            raise ValueError(f"{key}: different pulses")
        check(x, y, "start_V", label=f"pulse{y['pulse']}_")
        check(x, y, "rd_J", 0.15, f"pulse{y['pulse']}_")
        if b["branch_count"] == 2:
            for field in ("first_rd_J", "second_rd_J"):
                check(x, y, field, 0.15, f"pulse{i}_")
    # Validate all records before considering a retry. A changed pass/fail
    # decision, missing pulse or nonfinite result must never be retried.
    failed = [
        c
        for c in checks
        if c["tolerance"] is not None and c["abs_delta"] > c["tolerance"]
    ]
    if failed:
        raise NotConverged(
            f"{key}: check convergence of "
            + ", ".join(
                f"{c['field']} ({c['abs_delta']:.8g} > {c['tolerance']})"
                for c in failed
            )
        )
    return checks


def solve_pair(trial, test):
    """Keep the two accepted decks under the same names as their CSV rows."""
    step = STEP_US
    history = []
    name = trial.circuit.name
    while True:
        fine = test(replace(trial, circuit=replace(trial.circuit, step_us=step)))
        coarse = test(
            replace(
                trial,
                circuit=replace(trial.circuit, name=name + "_coarse", step_us=2 * step),
            )
        )
        try:
            checks = compare(coarse, fine)
        except NotConverged as exc:
            if step / 2 < MIN_STEP_US:
                raise
            history.append(
                {
                    "case": name,
                    "coarse_us": 2 * step,
                    "fine_us": step,
                    "reason": str(exc),
                }
            )
            print(f"{exc}, refining to {step / 2:g} us", flush=True)
            step /= 2
        else:
            return (fine, coarse), checks, history


def simulate(folder, executable, jobs):
    files = run.inputs()
    board.validate()
    trials = list(comparisons())
    names = [t.circuit.name for t in trials]
    if len(set(names)) != len(names) or any(name.endswith("_coarse") for name in names):
        raise ValueError("duplicate or reserved case name")
    if folder.exists() and any(folder.iterdir()):
        raise ValueError("choose an empty directory")
    solver = Engine(folder / "decks", executable)

    def test(t):
        return analyze(t, solver.run(deck(t)))

    results = {}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        # Run the longest records first.
        futures = {
            pool.submit(solve_pair, t, test): t.circuit.name
            for t in sorted(trials, key=lambda t: t.period, reverse=True)
        }
        for count, future in enumerate(as_completed(futures), 1):
            name = futures[future]
            results[name] = future.result()
            print(f"{count}/{len(trials)} {name}", flush=True)
    ordered = [item for name in names for item in results[name][0]]
    checks = [item for name in names for item in results[name][1]]
    retries = [item for name in names for item in results[name][2]]
    run.write_table(folder / "summary.csv", [row for row, _, _ in ordered])
    run.write_table(
        folder / "capacitors.csv", [cap for _, caps, _ in ordered for cap in caps]
    )
    run.write_table(
        folder / "pulses.csv", [p for _, _, pulses in ordered for p in pulses]
    )
    run.write_table(folder / "steps.csv", checks)
    if run.inputs() != files:
        raise RuntimeError("source files changed during calculation")
    info = {
        "hardware": "UNTESTED",
        "ngspice": solver.version,
        "cases": len(trials),
        "repeats": len(trials),
        "pulses_per_run": COUNT,
        "initial_fine_us": STEP_US,
        "minimum_fine_us": MIN_STEP_US,
        "refinements": retries,
        "solver_runs": 2 * (len(trials) + len(retries)),
        "frequency_Hz": FREQ,
        "rating_A_and_multipliers": KYC,
        "pulse_J": regen.PULSE_J,
        "inputs": files,
    }
    (folder / "run.json").write_text(json.dumps(info, indent=2, allow_nan=False) + "\n")
    run.archive(folder)
    return info


def main():
    parser = argparse.ArgumentParser(
        description="Repeated braking and capacitor ripple screen"
    )
    parser.add_argument("--out", type=Path, default=Path("out/braking"))
    parser.add_argument("--ngspice", default="ngspice")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.jobs <= 8:
        parser.error("use 1 to 8 workers for the long transients")
    folder = run.output_path(parser, args.out)
    info = simulate(folder, args.ngspice, args.jobs)
    print(f"{info['cases']} cases with {COUNT} pulses each, two timesteps")
    print(f"Hardware UNTESTED. {folder / 'summary.csv'}")
    print(folder.with_name(folder.name + ".zip"))


if __name__ == "__main__":
    main()

"""Repeated braking with continuous capacitor state. Offline comparison only.

The isolated XT branch retains the original PDB1 reservoir between pulses.
Use the full transient for ripple and energy calculations.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from . import board, regen, run
from .cases import regen_cases
from .engine import Deck, Engine, edges, truncate

# Nippon Chemi-Con KYC. Multipliers and ratings at 105 C. Sources and
# comparison limits are given in docs/main/simulation.md#sim-ripple.
FREQ = (120, 1000, 10000, 100000)
KYC = {
    1200: (3.35, (0.60, 0.87, 0.95, 1.00)),
}
COUNT = 3
STEP_US = 0.8
MIN_STEP_US = 0.2


@dataclass(frozen=True)
class Trial:
    circuit: regen.Regen
    hz: int
    uf: int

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


def deck(trial):
    p = trial.circuit
    if (
        p.branches
        or p.intact
        or p.source_ohm is not None
        or p.fault
        or p.initial != 42
        or p.vendor
        or p.injection != "lumped"
        or p.cut
        or not 0 < p.edge_us * 1e-3 < p.ms
        or not trial.hz > 0
        or not 0 < p.step_us <= 2
        or min(p.rd, p.cap, p.esr, p.joules) <= 0
        or trial.uf not in KYC
    ):
        raise ValueError(f"{p.name}: invalid burst topology")
    path, _ = regen.drive_path(p, p.ms * 1e-3)
    guesses = "\n".join(regen.brake_guesses("x4"))
    body = f"""
{regen.models(p)}

.subckt brake4 bus high
{regen.channel(p)}
.ends brake4
X4 bus high brake4
{guesses}

.nodeset v(bus)=42

.nodeset v(kfe)=42 v(drive)=42
{regen.excitation(p, COUNT, trial.period)}
{path}
"""
    probes = "v(kfe) i(vregen) v(bus) v(x4.gate) i(l.x4.lrd) v(x4.store) i(l.x4.lcap)"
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


def analyze(trial, w):
    p = trial.circuit
    nodes = ["v(bus)", "v(kfe)"]
    before = w["time"] < regen.START
    if (
        not before.any()
        or any(
            np.max(abs(w[node][before] - p.initial)) > 0.03
            for node in nodes + ["v(x4.store)"]
        )
        or np.max(abs(w["v(x4.gate)"][before])) > 0.2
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
    load = w["i(l.x4.lrd)"] ** 2 * p.rd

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
    item = ripple(t, w["i(l.x4.lcap)"], trial.uf)
    cap = dict(
        case=p.name,
        side="a",
        nominal_uF=trial.uf,
        effective_mF=p.cap,
        esr_mohm=p.esr * 1000,
        **item,
        esr_W=p.esr * item["rms_A"] ** 2,
    )
    peak = max(x["max_V"] for x in pulses)
    row = {
        "case": p.name,
        "hz": trial.hz,
        "ms": p.ms,
        "step_us": p.step_us,
        "rd_ohm": p.rd,
        "nominal_uF": trial.uf,
        "peak_V": peak,
        "max_rd_J": max(x["rd_J"] for x in pulses),
        "rd_W": total / t[-1],
        "ons": len(edges(t, w["v(x4.gate)"], 6)),
        "equiv_A": cap["equiv_A"],
        "lower_step_A": cap["lower_step_A"],
        "rated_A": KYC[trial.uf][0],
        "ratio": cap["ratio"],
        "over_nominal": bool(cap["ratio"] > 1),
        "over_step": bool(cap["lower_step_A"] > cap["rated_A"]),
        "over_55V": bool(peak > regen.V_TARGET),
    }
    return row, [cap], pulses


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
        or len(ac) != 1
        or len(bc) != 1
        or len(ap) != COUNT
        or len(bp) != COUNT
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

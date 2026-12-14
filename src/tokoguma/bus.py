"""Offline, one electrical island, no source absorption. No device I/O.

The return pulse is a *power*, not a phase current. Between switches
dE/dt = P - 2 E/(RC), E = CV²/2. Solve exactly up to each threshold.
Only one dump path is credited at a time. Stop extrapolating at 60 V.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import expm1, inf, isfinite, log1p, sqrt

V_START, V_TARGET, V_LIMIT = 42.0, 55.0, 60.0
PLAN_A = 12.0  # aggregate pack-side operating budget, including control power
BRANCH_FUSE_A = 5.0  # PWR1 F1..4 nameplate, not a clearing-current prediction


@dataclass(frozen=True)
class Path:
    on_v: float
    off_v: float
    ohm: float
    delay_us: float


@dataclass(frozen=True)
class Case:
    name: str
    pulse_ms: float
    path: Path | None
    cap_mf: float
    return_j: float


def _crossing(target, t, energy, slope, decay):
    """Exact first time of reaching the target energy on a monotonic segment."""
    if slope == 0:
        return inf
    dt = (target - energy) / slope
    if dt < 0 or decay * dt >= 1:
        return inf
    return t + (-log1p(-decay * dt) / decay if decay else dt)


def simulate(case: Case) -> tuple[dict, list[dict]]:
    """Return a summary and event samples. Input is a rectangular pulse."""
    p = case.path
    if not all(isfinite(x) and x > 0 for x in (case.cap_mf, case.pulse_ms, case.return_j)):
        raise ValueError("positive finite C, pulse duration and energy required")
    if p and not (
        all(map(isfinite, asdict(p).values()))
        and p.on_v > p.off_v > V_START
        and p.ohm > 0
        and p.delay_us >= 0
    ):
        raise ValueError("invalid hysteresis, resistance or delay")

    c = case.cap_mf * 1e-3
    duration = case.pulse_ms * 1e-3
    watts = case.return_j / duration
    end = duration + 0.020
    initial = energy = c * V_START**2 / 2
    limit = c * V_LIMIT**2 / 2
    t = dissipated = peak_a = 0.0
    active = False
    due = inf
    events = []

    def record(event):
        nonlocal peak_a
        v = sqrt(2 * energy / c)
        current = v / p.ohm if active else 0.0
        peak_a = max(peak_a, current)
        events.append(
            {
                "case": case.name,
                "t_ms": t * 1000,
                "event": event,
                "bus_v": v,
                "dump_a_after": current,
                "dump_j": dissipated,
            }
        )

    record("start")
    for _ in range(10000):
        if t >= end or energy >= limit:
            break
        power = watts if t < duration else 0.0
        decay = 2 / (c * p.ohm) if active else 0.0
        slope = power - decay * energy

        segment = (t, energy, slope, decay)
        choices = [(duration, "pulse_end")] if power else [(end, "end")]
        if slope > 0:
            choices.append((_crossing(limit, *segment), "limit"))
        if active and slope < 0:
            choices.append((_crossing(c * p.off_v**2 / 2, *segment), "off"))
        if due < inf:
            choices.append((due, "on"))
        elif p and not active and slope > 0:
            choices.append((_crossing(c * p.on_v**2 / 2, *segment), "trigger"))
        next_t, event = min(choices)
        dt = next_t - t
        delta = slope * (-expm1(-decay * dt) / decay if decay else dt)
        energy += delta
        t = next_t
        if active:
            dissipated += power * dt - delta
            peak_a = max(peak_a, sqrt(2 * energy / c) / p.ohm)
        if event == "trigger":
            due = t + p.delay_us * 1e-6
        elif event == "on":
            active, due = True, inf
        elif event == "off":
            active = False
        elif event == "limit":
            energy = limit
        record(event)
    else:
        raise ArithmeticError("too many switching events")
    peak = max(e["bus_v"] for e in events)
    applied = min(duration, t) * watts
    if abs(initial + applied - energy - dissipated) > 1e-8:
        raise ArithmeticError("energy balance")
    status = "STOP_60V" if energy >= limit else "OVER_55V" if peak > V_TARGET else "MODEL_ONLY"
    return dict(
        case=case.name,
        status=status,
        cap_mf=case.cap_mf,
        pulse_ms=case.pulse_ms,
        return_j=case.return_j,
        input_w=watts,
        **(asdict(p) if p else dict.fromkeys(Path.__annotations__, None)),
        simulated_ms=t * 1e3,
        applied_j=applied,
        peak_v=peak,
        peak_a=peak_a,
        peak_w=peak_a**2 * p.ohm if p else 0,
        dump_j=dissipated,
        delta_cap_j=energy - initial,
        final_v=events[-1]["bus_v"],
    ), events

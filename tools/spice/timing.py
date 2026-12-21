"""Pi sampling and U9 clock sensitivity of one successful RDY trace.

Only stretch the observed signals. The analogue solution and U9 program
stay fixed. This is not an oscillator tolerance or a transport model.
"""

from copy import copy
from itertools import accumulate, pairwise

from electronics.PWR1.firmware import host


def schedules():
    for period in range(1, host.MAX_SAMPLE_MS + 1):
        yield (period,)
    # Deliberately mix long and short polls. Try every integer translation.
    yield (1, 8, 8, 3, 7, 2, 5, 1)


def stuck_response(link, polls, high):
    """Hold one level starting at polls[0]. Ignore further U9 changes."""
    fault = copy(link)
    ready = None
    for ms in polls:
        state = fault.update(ms + 1500, healthy=True, begin=True, ready_n=high)
        if ready is None and state.bus_ready:
            ready = ms
        if fault.phase == host.Phase.OFF:
            return ready, ms
    raise ValueError("RDY fault not resolved in timing screen")


def clock_sweep(samples, tick_ms):
    """Replay the nominal ADC file with the first RDY assertion at t=0.

    Challenge the current Pi code with the r0.4 board's 80/80 ms train.
    In the opposite direction, check that the first measured pulse falls
    short of the r0.4 Pi's 60 ms minimum before it can count four edges.
    Use integer ratios to avoid rounding an edge into the previous tick.
    Force a permanent low or high on every poll from the last RS1 decision
    through qualification. A stuck signal during the third probe must
    never qualify. Measure the remaining ambiguity after the load is off.
    At each ready poll also try an inactive line. The bound is measured from
    that poll, excluding upstream detection / signal propagation delays.
    """
    legacy_edge_ms = 80
    rd = [int(row["rdy"]) for row in samples]
    start = rd.index(1)
    if any(int(row["ms"]) != (i + 1) * tick_ms for i, row in enumerate(samples)):
        raise ValueError("incomplete RDY trace")
    last_test = 1 + max(i for i, row in enumerate(samples) if int(row["probe"]))
    hold = next(i for i, row in enumerate(samples) if int(row["probe"]) and rd[i])
    if hold >= last_test:
        raise ValueError("missing current check during RDY")
    for pattern in schedules():
        span = sum(pattern)
        for phase in range(span):
            offsets = list(accumulate(pattern[:-1], initial=phase))
            polls = [
                base + dt
                for base in range(-(1400 // span) * span, 900, span)
                for dt in offsets
                if base + dt <= 900
            ]
            for speed in range(90, 111):
                link = host.Link()
                ok = first = width = rejected = None
                legacy_board = None
                first_stuck = None
                probe_faults = 0
                lag = stuck_lag = 0
                hb = []
                for i, ms in enumerate(polls):
                    if ms > 800:
                        break
                    index = start + ms * speed // (100 * tick_ms)
                    active = ms >= 0 and rd[index]
                    if active and first is None:
                        first = ms
                        legacy_board = copy(link)
                    if first is not None and not active and width is None:
                        width = ms - first
                    if legacy_board is not None and rejected is None:
                        legacy = legacy_board.update(
                            ms + 1500,
                            healthy=True,
                            begin=True,
                            ready_n=(ms * speed // (legacy_edge_ms * 100)) % 2 == 1,
                        )
                        if legacy.bus_ready:
                            raise ValueError("r0.4 RDY accepted")
                        if legacy_board.phase == host.Phase.OFF:
                            rejected = ms
                    if hold <= index and ok is None:
                        for high in (True, False):
                            qualified, revoked = stuck_response(link, polls[i:], high)
                            if index < last_test:
                                probe_faults += 1
                            if qualified is not None:
                                if high or index < last_test:
                                    raise ValueError("stuck RDY accepted during test")
                                if first_stuck is None:
                                    first_stuck = ms
                                stuck_lag = max(stuck_lag, revoked - qualified)
                    before = link.phase
                    state = link.update(
                        ms + 1500, healthy=True, begin=ms >= -1000, ready_n=not active
                    )
                    if before != host.Phase.OFF and link.phase == host.Phase.OFF:
                        raise ValueError(
                            f"healthy link dropped: {speed}% {pattern} {phase} at {ms}"
                        )
                    # First U9 sample at or after an HB transition.
                    if (len(hb) % 2) != state.heartbeat:
                        hb.append(-(-ms * speed // (100 * tick_ms)))
                    if not state.bus_ready:
                        continue
                    if ok is None:
                        ok = ms
                    _, revoked = stuck_response(link, polls[i + 1 :], True)
                    lag = max(lag, revoked - ms)
                if rejected is None or width is None or not 0 < width < 60:
                    raise ValueError("r0.4 mismatch not detected on first pulse")
                intervals = [(b - a) * tick_ms for a, b in pairwise(hb)]
                gap = (
                    None
                    if ok is None
                    else ok - (last_test - start) * tick_ms * 100 / speed
                )
                if (
                    gap is None
                    or gap <= 0
                    or min(intervals) < 12
                    or max(intervals) > 56
                ):
                    raise ValueError(
                        f"check HB and RDY timing: {speed}% {pattern} {phase}"
                    )
                yield {
                    "clock_pct": speed,
                    "poll_ms": "+".join(map(str, pattern)),
                    "phase_ms": phase,
                    "initial_low_ms": width,
                    "r04_reject_ms": rejected,
                    "probe_stuck_trials": probe_faults,
                    "first_stuck_after_probe_ms": None
                    if first_stuck is None
                    else round(
                        first_stuck - (last_test - start) * tick_ms * 100 / speed, 6
                    ),
                    "stuck_low_ready_ms": stuck_lag,
                    "pi_from_rdy_ms": ok,
                    "pi_after_probe_ms": round(gap, 6),
                    "lost_rdy_ms": lag,
                    "hb_min_u9_ms": min(intervals),
                    "hb_max_u9_ms": max(intervals),
                }

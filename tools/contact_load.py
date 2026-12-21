"""K2 loss under load and observability just after the current tests."""

import argparse
import csv
import json
import math
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from pathlib import Path

import numpy as np

from .spice import board, cases, charge, engine, run

START = 2020  # ms after K3 command, after normal qualification
END = START + 42  # 1 ms up, 40 ms flat, 1 ms down
RETURN = 1450  # ms, between tests 2 and 3 in these cases


@dataclass(frozen=True)
class TestLoad(charge.Charge):
    k2_mohm: int = 12  # both contacts together, excluding RS2
    step_a: int = 0
    return_step_ma: int = 0


def loads():
    for r in (12, 50, 100, 200, 500):
        for v, a, offset in (
            (42, 0, 0),
            (42, 4, 0),
            (42, 8, 0),
            (32, 8, 0),
            (42, 8, -2),
            (42, 8, 2),
        ):
            yield TestLoad(
                f"k2R_{r}_{v}_{a}_{offset}",
                volts=v,
                motor_a=0.216,
                adc_error=offset,
                step_a=a,
                k2_mohm=r,
            )


def turnoff_cases():
    """A decrease in net BUS current can mimic a disconnected pole."""
    base = TestLoad("base", volts=32, mf=32, backfeed_ma=55)
    for label, p in (
        ("ref", base),
        ("sense", replace(base, sense_corner=-1)),
        ("small", replace(base, mf=10.8)),
        ("idle", replace(base, backfeed_ma=0)),
        ("loaded", replace(base, motor_a=0.216, backfeed_ma=0)),
        ("light", replace(base, volts=42, mf=8.64, backfeed_ma=0)),
        ("high", replace(base, volts=42, mf=20, motor_a=0.216, backfeed_ma=0)),
    ):
        for ma in (0, 5, 20, 55, 80):
            yield replace(p, name=f"tailK2_{label}_add{ma}", return_step_ma=ma)
        for pole in ("left", "right"):
            for delay in (1, 6, 14, 23):
                yield replace(
                    p,
                    name=f"tailK2_{label}_{pole}{delay}",
                    late_pole=pole,
                    late_open_ms=charge.END_MS + delay,
                )


def loaded(deck, p):
    """Keep K1, K3 and the upstream pole unchanged. Add R inside the K2 path."""
    marker = "Vk2 k2tail bus 0"
    extra = p.k2_mohm * 0.001 - p.contact_ohm
    if (
        extra < 0
        or p.step_a < 0
        or p.return_step_ma < 0
        or deck.body.splitlines().count(marker) != 1
    ):
        raise ValueError("check the K2 connection and test conditions")
    body = deck.body
    if p.name.startswith("tailK2_"):
        if extra or p.step_a:
            raise ValueError("unexpected contact resistance or load in turn-off test")
        return replace(
            deck,
            body=body
            + f"\nIstep 0 bus pwl(0 0 {RETURN}m 0 {RETURN + 1}m {p.return_step_ma}m)\n",
        )
    if extra:
        body = body.replace(marker, f"Rwear k2tail aged {extra:g}\nVk2 aged bus 0")
    return replace(
        deck,
        body=body
        + f"""
Vrequest_load load 0 pwl(0 0 {START}m 0 {START + 1}m {p.step_a} {END - 1}m {p.step_a} {END}m 0)
Bload bus 0 i=v(load)*min(1,max(0,v(bus)/2))
""",
    )


def estimate(logic):
    """MID-BUS and RS1, using only the integer ADC readings available to U9."""
    ms = logic["ms"]
    before = (ms > START - 20) & (ms <= START)
    after = (ms > END - 22) & (ms <= END - 2)
    if before.sum() != 5 or after.sum() != 5:
        raise ValueError("need two five-sample windows")

    def change(x):
        return x[after].mean() - x[before].mean()

    dv = change(logic["mid"] - logic["bus"]) * 65 / 1024
    di = change(logic["current"]) * 5 / 1024 / charge.power.SENSE_V_PER_A
    if di < 1:
        return None
    return 1000 * dv / di - 4  # remove nominal RS2 in mΩ


def measure(p, row, w, logic):
    # A trip before this fixed synthetic pulse removes the test path.
    # Include the relay release delay in loss, even after U9 trips.
    t = w["time"] * 1000
    active = (
        row["pi_ms"] is not None
        and row["pi_ms"] < START
        and (row["trip_ms"] is None or row["trip_ms"] >= START)
    )
    if active:
        right = p.k2_mohm / 1000 - p.contact_ohm / 2
        axis = np.r_[START, t[(t > START) & (t < END)], END]
        amps = np.interp(axis, t, w["i(vk2)"])
        loss = right * amps**2
        complete = row["trip_ms"] is None or row["trip_ms"] >= END
        if (
            complete
            and p.step_a
            and not np.all(
                logic["bus_ready"][(logic["ms"] >= START) & (logic["ms"] <= END)]
            )
        ):
            raise ValueError(f"{p.name}: lost Pi indication during the plateau")
    return {
        "load_peak_A": abs(amps).max() if active else None,
        "right_W": loss.max() if active else None,
        "right_J": np.trapezoid(loss, axis) / 1000 if active else None,
        "estimate_mohm": estimate(logic) if active and complete and p.step_a else None,
    }


def turnoff(logic):
    """Offline comparison, no changes to U9 or the closed-loop run.

    At each falling edge the ADC still sees the load. The next tick
    samples PB3 and RS1 after switching off. Use integer differences so
    a fixed RS1 offset cancels. Require complete records before Pi ready.
    """
    edges = np.flatnonzero(np.diff(logic["probe"].astype(int)) == -1) + 1
    if len(edges) != 3:
        raise ValueError("expected three complete probe intervals")
    after = edges + 1
    if (
        after[-1] >= len(logic["ms"])
        or np.any(logic["probe"][after])
        or np.any(logic["bus_ready"][: after[-1] + 1])
        or np.any(logic["indeterminate"][after])
        or np.any(logic["ms"][after] - logic["ms"][edges] != charge.TICK)
        or np.any(logic["relays"][after] != 3)
    ):
        raise ValueError("missing or invalid sample after test load")
    pb = logic["k2_current"][after].astype(int)
    delta = logic["current"][edges].astype(int) - logic["current"][after].astype(int)
    return {
        "check_ms": int(logic["ms"][after[-1]]),
        "pb3_code": int(pb @ [4, 2, 1]),
        "drop1": int(delta[0]),
        "drop2": int(delta[1]),
        "drop3": int(delta[2]),
        "excess": int(delta[2] - max(delta[:2])),
    }


def inputs():
    return {
        **run.inputs(),
        "tools/contact_load.py": sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def simulate(folder, executable, jobs):
    files = inputs()
    board.validate()
    solver = engine.Engine(folder / "decks", executable)
    (folder / "adc").mkdir()

    def test(p):
        class Circuit:
            def run(self, deck):
                return solver.run(loaded(deck, p))

        row, w, logic = charge.solve(Circuit(), binary, p)
        row.update({k: v for k, v in asdict(p).items() if k != "name"})
        if p.name.startswith("tailK2_"):
            if row["pi_ms"] is not None:
                end = row["release_ms"] + charge.END_MS
                if not row["release_ms"] + 800 < RETURN < end - 105:
                    raise ValueError("unexpected current injection time")
                row.update(turnoff(logic))
        else:
            row.update(measure(p, row, w, logic))
        for key in (
            "load_peak_A",
            "right_W",
            "right_J",
            "estimate_mohm",
            "check_ms",
            "pb3_code",
            "drop1",
            "drop2",
            "drop3",
            "excess",
        ):
            row.setdefault(key, None)
        with (folder / "adc" / (p.name + ".csv")).open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(logic)
            writer.writerows(zip(*logic.values(), strict=True))
        return row

    models = [*loads(), *turnoff_cases()]
    with (
        tempfile.TemporaryDirectory() as tmp,
        ThreadPoolExecutor(max_workers=jobs) as pool,
    ):
        binary = charge.compile_replay(tmp)
        rows = {
            r["case"]: r
            for r in pool.map(test, (s for p in models for s in (p, cases.finer(p))))
        }
    checks = run.compare(rows, [p.name for p in models])
    for p in models:
        a, b = rows[p.name], rows[p.name + "_fine"]
        for field in (
            "trip_ms",
            "pi_ms",
            "pi_drop_ms",
            "fault_code",
            "check_ms",
            "pb3_code",
            "drop1",
            "drop2",
            "drop3",
            "excess",
        ):
            if a[field] != b[field]:
                raise ValueError(f"{p.name}: timestep changed {field}")
        for key, tol in (
            ("right_W", 0.05),
            ("right_J", 0.002),
            ("estimate_mohm", 2),
            ("load_peak_A", 0.02),
        ):
            x, y = a[key], b[key]
            if x is None and y is None:
                continue
            if x is None or y is None or not math.isfinite(x - y) or abs(x - y) > tol:
                raise ValueError(f"{p.name}: check convergence of {key}")
            checks.append(
                {
                    "case": p.name,
                    "field": key,
                    "base": x,
                    "fine": y,
                    "abs_delta": abs(x - y),
                    "tolerance": tol,
                    "base_us": a["step_us"],
                    "fine_us": b["step_us"],
                }
            )
    run.write_table(folder / "charge.csv", list(rows.values()))
    run.write_table(folder / "steps.csv", checks)
    if files != inputs():
        raise RuntimeError("inputs changed during study")
    info = {
        "hardware": "UNTESTED",
        "ngspice": solver.version,
        "inputs": files,
        "cases": len(models),
        "half_step_repeats": len(models),
        "start_ms": START,
        "end_ms": END,
        "return_ms": RETURN,
        "turnoff_cases": sum(p.name.startswith("tailK2_") for p in models),
    }
    (folder / "run.json").write_text(json.dumps(info, indent=2, allow_nan=False) + "\n")
    run.archive(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out/contacts"))
    parser.add_argument("--ngspice", default="ngspice")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.jobs <= 8:
        parser.error("use 1 to 8 workers")
    folder = run.output_path(parser, args.out)
    simulate(folder, args.ngspice, args.jobs)
    print(f"Hardware UNTESTED. {folder / 'charge.csv'}")


if __name__ == "__main__":
    main()

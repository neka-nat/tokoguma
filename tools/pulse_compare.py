"""Separate pulse energy, duration and location in the proposed leg brakes."""

import argparse
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from hashlib import sha256
from itertools import product
from pathlib import Path

import numpy as np

from .spice import board, burst, cases, charge, engine, regen, run


def layout_cases(twin, suffix):
    """Change one feature at a time around a damped HAA bypass.

    All surviving shunts keep the same pair of 6.8 ohm resistors
    (7 ohm upper estimate). The RC is across the HAA terminal only.
    """
    short = replace(
        twin,
        stub_mm=10,
        extra_feed=2424,
        bias_uf=0.9,
        haa_uf=3.96,
        haa_esr=0.12,
        haa_nh=10,
    )
    for label, p in (
        ("long", replace(short, stub_mm=20)),
        ("plain", replace(short, haa_esr=0.02)),
        ("slow", replace(short, extra_feed=2626)),
        ("bias", replace(short, bias_uf=1)),
        ("short", short),
    ):
        name = f"work_W1_{label}_{suffix}"
        yield replace(p, name=name)
        yield replace(p, name=name + "_edge", edge_us=0.1)

    # Vary the added impedance independently on the faster edge.
    fast = replace(short, edge_us=0.1)
    if fast.motor_uf == 1 and fast.extra_esr < 0.02:
        for uf, nh, ohm in product((3.96, 4.84), (10, 40), (0.095, 0.15)):
            yield replace(
                fast,
                name=f"work_rc_{suffix}_{uf}_{nh}_{ohm}",
                haa_uf=uf,
                haa_nh=nh,
                haa_esr=ohm,
            )

    # Moving the break changes which drives can share each resistor.
    for cut in ("", "W2", "W3"):
        yield replace(fast, name=f"work_route_{cut or 'intact'}_{suffix}", cut=cut)
    if fast.fault == "kfe_lost":
        for label, ms in (("700", regen.PULSE_J / 0.7), ("full", 5)):
            yield replace(
                fast,
                name=f"work_knee_{label}_{suffix}",
                cut="W3",
                injection="kfe",
                ms=ms,
            )


def pulses():
    base = {p.name: p for p in cases.regen_cases()}
    knee = base["twin_kfe_4.7_195_kfe_W3_42"]
    fast = replace(knee, extra_feed=2626, parallel_rd=5.8)
    # Compare equal power, then equal energy. All three axes inject into
    # their own terminals even with W3 open. No power crosses the cut.
    for label, p in (
        ("pdb", base["work_cut_700"]),
        ("both", base["twin_ok_4.7_195_kfe_W3_42"]),
        ("lost", knee),
        ("5r6", fast),
        ("split", replace(base["split_route_kfe_4.7_39_kfe_W3_42"], cut="W1")),
    ):
        for injection in ("all",) if p.cut == "W1" else ("kfe", "all"):
            source = replace(p, injection=injection)
            kw = 0.7 * len(source.sources)
            for mode, ms, joules in (
                ("short", 5, 5 * kw),
                ("same", regen.PULSE_J / kw, regen.PULSE_J),
                ("full", 5, regen.PULSE_J),
            ):
                if p.cut == "W1" and mode == "full":
                    continue  # covered by the matrix below
                name = f"work_{label}_{injection}_{mode}"
                yield replace(source, name=name, ms=ms, joules=joules)

    # All three drives isolated together. The single-path reference
    # loses one resistor. The twin loses a whole group with its reservoir.
    for axis, uf, esr, initial in product(
        ("kfe", "hfe"), (1, 4.7), (32.5, 195), (0, 42)
    ):
        split = base[f"split_route_{axis}_4.7_39_kfe_W3_42"]
        twin = base[f"twin_{axis}_4.7_195_kfe_W3_42"]
        feed = replace(twin, extra_feed=2626)
        for label, p in (
            ("split", split),
            ("twin", twin),
            ("feed", feed),
            ("pad", replace(feed, haa_uf=5.94)),
            ("rd", replace(twin, parallel_rd=5.8)),
            ("5r8", replace(feed, parallel_rd=5.8)),
            ("5r4", replace(feed, parallel_rd=5.4)),
        ):
            suffix = f"{axis}_{uf}_{esr}_{initial}"
            name = f"work_W1_{label}_{suffix}"
            model = replace(
                p,
                name=name,
                ms=5,
                cut="W1",
                injection="all",
                initial=initial,
                motor_uf=uf,
                extra_esr=esr / 1000 / p.extra_parallel,
            )
            yield model
            if label in ("pad", "5r8") and esr == 32.5:
                yield replace(model, name=name + "_edge", edge_us=0.1)
            if label == "twin":
                yield from layout_cases(model, suffix)


def starts():
    # Lowest feed R (+load) and highest C for four shunts per leg.
    for p in cases.redundant_startup():
        if p.name in (
            "cap_twin_42_19",
            "cap_twin_42_20",
            "cap_twin_32_19",
            "cap_twin_32_20",
        ):
            yield replace(p, name=p.name.replace("twin", "feed"), extra_feed=2574)
    for v, m in product((32, 42), (18, 19, 20)):
        yield charge.Charge(
            f"cap_short_{v}_{m}",
            volts=v,
            mf=m + 8 * 2.42 / 1000,
            motor_a=0.216,
            local=4,
            local_mf=0.792,
            extra_feed=2376,
        )


def repeated():
    for t in burst.comparisons():
        c = t.circuit
        if c.name.startswith("kfe_twin_6r8_"):
            name = c.name.replace("6r8", "5r6")
            rd = 5.8 if c.corner == "high" else 5.4
            yield replace(
                t, circuit=replace(c, name=name, parallel_rd=rd, extra_feed=2626)
            )
            # W3 separates the HAA bypass from this KFE-only test.
            # Keep the reference bias capacitance and discharge thresholds.
            yield replace(
                t,
                circuit=replace(
                    c, name=c.name.replace("6r8", "short"), stub_mm=10, extra_feed=2424
                ),
            )


def analyze(p, data):
    row, w = regen.analyze(p, data)
    t = (w["time"] - regen.START) * 1e6
    gates = (engine.edges(t, w[f"v(x{n}.gate)"], 6) for n in p.added)
    end = 1000 * p.ms
    # Include the interpolated boundary in both maxima. A truncated
    # transient has no samples after the trip, even if SPICE ran longer.
    haa = w["v(haa)"]
    boundary = np.interp(end, t, haa)
    row.update(
        axis_W=p.joules * 1000 / p.ms / len(p.sources),
        peak_us=t[np.argmax(w[row["peak_node"]])],
        gate_us=min((g[0] for g in gates if len(g)), default=None),
        haa_before_V=haa[t < end].max(initial=boundary),
        haa_fall_V=haa[t > end].max(initial=boundary) if t[-1] >= end else None,
        banks=p.intact,
        **{k: v for k, v in asdict(p).items() if k not in ("name", "banks")},
    )
    return row


def inputs():
    return {
        **run.inputs(),
        "tools/pulse_compare.py": sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def simulate(folder, executable, jobs):
    files = inputs()
    board.validate()
    models = [*pulses(), *starts()]
    trials = list(repeated())
    names = [p.name for p in models] + [t.circuit.name for t in trials]
    if len(set(names)) != len(names) or any(
        s.endswith(("_fine", "_coarse")) for s in names
    ):
        raise ValueError("duplicate or reserved case name")
    solver = engine.Engine(folder / "decks", executable)
    (folder / "adc").mkdir()
    (folder / "waves").mkdir()

    def test(p):
        if isinstance(p, charge.Charge):
            return run.simulate(solver, binary, folder, p)
        return analyze(p, solver.run(regen.deck(p)))

    def pair(p):
        rows = {q.name: test(q) for q in (p, cases.finer(p))}
        groups = [(p.name,)] if isinstance(p, regen.Regen) else []
        history = run.refine(rows, {p.name: p}, lambda ps: map(test, ps), groups)
        return list(rows.values()), run.compare(rows, [p.name]), history

    def repeat(t):
        return burst.analyze(t, solver.run(burst.deck(t)))

    with tempfile.TemporaryDirectory() as tmp:
        binary = charge.compile_replay(tmp)
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            heat = [pool.submit(burst.solve_pair, t, repeat) for t in trials]
            pairs = list(pool.map(pair, models))
            print(f"{len(pairs)} single pulses and startups", flush=True)
            cycles = [f.result() for f in heat]
    for key, cls in (("regen", regen.Regen), ("charge", charge.Charge)):
        run.write_table(
            folder / f"{key}.csv",
            [
                r
                for p, (rows, _, _) in zip(models, pairs, strict=True)
                if isinstance(p, cls)
                for r in rows
            ],
        )
    hot = [row for rows, _, _ in cycles for row in rows]
    run.write_table(folder / "braking.csv", [s for s, _, _ in hot])
    run.write_table(folder / "capacitors.csv", [c for _, caps, _ in hot for c in caps])
    run.write_table(folder / "pulses.csv", [p for _, _, ps in hot for p in ps])
    run.write_table(folder / "steps.csv", [v for _, checks, _ in pairs for v in checks])
    run.write_table(
        folder / "braking_steps.csv", [v for _, checks, _ in cycles for v in checks]
    )
    if files != inputs():
        raise RuntimeError("source files changed during calculation")
    retries = [v for _, _, history in pairs + cycles for v in history]
    info = {
        "hardware": "UNTESTED",
        "ngspice": solver.version,
        "inputs": files,
        "single_pulses": sum(isinstance(p, regen.Regen) for p in models),
        "starts": sum(isinstance(p, charge.Charge) for p in models),
        "trains": len(trials),
        "pulses_per_train": burst.COUNT,
        "half_step_repeats": len(names),
        "refinements": retries,
        "paired_runs": 2 * (len(names) + len(retries)),
    }
    (folder / "run.json").write_text(json.dumps(info, indent=2, allow_nan=False) + "\n")
    run.archive(folder)
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out/pulses"))
    parser.add_argument("--ngspice", default="ngspice")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.jobs <= 8:
        parser.error("use 1 to 8 workers for the long transients")
    folder = run.output_path(parser, args.out)
    info = simulate(folder, args.ngspice, args.jobs)
    print(
        f"{info['half_step_repeats']} cases compared at two timesteps. Hardware UNTESTED."
    )
    print(folder.with_name(folder.name + ".zip"))


if __name__ == "__main__":
    main()

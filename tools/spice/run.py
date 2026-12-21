"""Write the decks, sampled U9 runs and analysis used for the local report."""

import csv
import json
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, replace
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from . import board, charge, midpoint, pack, regen, timing
from .cases import CHECKS, ROUTES, finer, matrix
from .engine import ROOT, TI_SHA256, Engine

# Thresholds for numerical agreement only. An expected failure of an
# electrical screen is data. Solver failures and incomplete data are errors.
TOLERANCES = {
    "max_V": 0.1,
    "bus_V": 0.1,
    "kfe_V": 0.1,
    "limit_ms": 0.005,
    "switches": 5,
    "open_peak_V": 0.1,
    "peak_A": 0.1,
    "clear_ms": 0.01,
    "min_pack_V": 0.02,
    "min_clear_V": 0.02,
    "low_ms": 0.01,
    "supply_peak_A": 0.1,
    "tail_A": 0.02,
    "k2_ms": 4,
    "rdy_ms": 4,
    "pi_ms": 4,
    "pi_drop_ms": 4,
    "probe_end_ms": 4,
    "trip_ms": 4,
    "u17_delay_us": 0.1,
    "guard_peak_V": 0.01,
    "mask_margin_V": 0.01,
    "u17_ms": 0.0001,
    "rdy_cut_ms": 0.0001,
    "fault_code": 0,
    "gap_rise_counts": 0.4,
    "gap_close_counts": 0.4,
    "k2_gap_V": 0.02,
    "k2_peak_A": 0.02,
    "w11_J": 0.005,
    "f7_A2s": 0.001,
    "min_vb_V": 0.1,
    "cap_loss_J": 0.005,
    "mos_J": 0.005,
    "rd_A": 0.25,
    "fuse_A2s": 0.05,
    "proof_A": 0.005,
    "proof_V": 0.02,
    "proof_filter_V": 0.005,
    "load_min_counts": 0.4,
    "load_max_counts": 0.4,
    "test_A": 0.005,
    "r99_W": 0.01,
    "test_J": 0.005,
    "probes": 0,
    "rechecks": 0,
    "vetoes": 0,
    "rs2_J": 0.001,
    "haa_V": 0.1,
    "pad_A": 0.25,
    "pad_V_us": 0.1,
    "pad_k0_V2_us": 10,
    "pad_A2s": 0.005,
    "hfe_V": 0.1,
    "extra_J": 0.005,
    "extra_each_J": 0.005,
    "spare_each_J": 0.005,
    "extra_each_peak_W": 2,
    "spare_each_peak_W": 2,
    "spare_J": 0.005,
    "hip_J": 0.005,
    "kfe2_J": 0.005,
    "hfe2_J": 0.005,
    "kfe2_each_J": 0.005,
    "hfe2_each_J": 0.005,
    "kfe2_each_peak_W": 2,
    "hfe2_each_peak_W": 2,
    "extra_A": 0.25,
    "extra_mos_J": 0.005,
    "extra_cap_A2s": 0.005,
    "extra_on": 5,
    "stub_A": 0.25,
    "tap_A": 0.25,
    "stub_A2s": 0.025,
}


DECISIONS = (
    "status",
    "pad_over_mks2_slope",
    "pad_over_b32522_slope",
    "pad_over_b32522_k0",
)


class NotConverged(ValueError):
    """Only finite numerical differences may trigger another timestep."""


def compare(results, keys=None):
    output = []
    failed = []
    for key in sorted(CHECKS if keys is None else keys):
        a, b = results[key], results[key + "_fine"]
        if not a.get("status") or not b.get("status"):
            raise ValueError(f"{key}: missing status")
        for flag in DECISIONS:
            if a.get(flag) != b.get(flag):
                raise ValueError(f"{key}: time step changes {flag}")
        count = len(output)
        tolerances = TOLERANCES.copy()
        if key.startswith("tail_"):
            tolerances.update(min_after_V=0.1, min_store_V=0.1)
        if key.startswith(
            (
                "compare_",
                "pair_",
                "shared_",
                "axis_",
                "spread_",
                "split_",
                "twin_",
                "work_",
            )
        ):
            tolerances.update(line_A=0.25, harness_A=0.25)
        for name, tol in tolerances.items():
            if a.get(name) is None and b.get(name) is None:
                continue
            if (
                a.get(name) is None
                or b.get(name) is None
                or not np.isfinite(a[name])
                or not np.isfinite(b[name])
                or not np.isfinite(a[name] - b[name])
            ):
                raise ValueError(f"{key}: incomplete or nonfinite {name}")
            delta = abs(a[name] - b[name])
            if delta > tol:
                failed.append(f"{key} {name} ({delta:.8g} > {tol:g})")
            output.append(
                {
                    "case": key,
                    "field": name,
                    "base": a[name],
                    "fine": b[name],
                    "abs_delta": delta,
                    "tolerance": tol,
                    "base_us": a.get("step_us", a.get("step_ns", 0) / 1000),
                    "fine_us": b.get("step_us", b.get("step_ns", 0) / 1000),
                }
            )
        if count == len(output):
            raise ValueError(f"{key}: no numerical checks")
    if failed:
        raise NotConverged("check convergence of " + ", ".join(failed))
    return output


def refine_routes(results, circuits, simulate):
    """Repeat *both* sides of a comparison at identical, finer timesteps."""
    pairs = []
    for after, before in ROUTES.items():
        if after in circuits or before in circuits:
            if after not in circuits or before not in circuits:
                raise ValueError(f"{after}: missing route or control")
            pairs.append((after, before))
    return refine(results, circuits, simulate, pairs)


def refine(results, circuits, simulate, groups):
    """Retry a single topology or an inseparable matched comparison."""
    retries = []
    while groups:
        rerun = []
        pending = []
        for keys in groups:
            step = results[keys[0]]["step_us"]
            for key in keys:
                if (
                    not 0 < step < np.inf
                    or results[key]["step_us"] != step
                    or results[key + "_fine"]["step_us"] != step / 2
                ):
                    raise ValueError(f"{key}: unmatched timestep")
            try:
                compare(results, keys)
            except NotConverged as exc:
                if step <= 0.025:
                    raise
                labels = ("case",) if len(keys) == 1 else ("with_pad", "without_pad")
                retries.append(
                    {
                        **dict(zip(labels, keys, strict=True)),
                        "base_us": step,
                        "fine_us": step / 2,
                        "reason": str(exc),
                    }
                )
                print(
                    f"{exc}, refining to {step / 2:g} and {step / 4:g} us",
                    flush=True,
                )
                for key in keys:
                    p = replace(circuits[key], step_us=step / 2)
                    rerun.extend((p, finer(p)))
                pending.append(keys)
        if rerun:
            for p, row in zip(rerun, simulate(rerun), strict=True):
                if (
                    row["case"] != p.name
                    or row["step_us"] != p.step_us
                    or any(row.get(k) != results[p.name].get(k) for k in DECISIONS)
                ):
                    raise ValueError(f"{p.name}: inconsistent retry result")
                results[p.name] = row
        groups = pending
    return retries


def write_table(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def output_path(parser, path):
    folder = path.resolve()
    if (
        not folder.name
        or folder.with_name(folder.name + ".zip").exists()
        or (folder.exists() and (not folder.is_dir() or any(folder.iterdir())))
    ):
        parser.error("choose a new --out path, preserving existing results and ZIP")
    return folder


def archive(folder):
    paths = [
        p for p in sorted(folder.rglob("*")) if p.is_file() and p.name != "SHA256SUMS"
    ]
    sums = "".join(
        f"{sha256(p.read_bytes()).hexdigest()}  {p.relative_to(folder).as_posix()}\n"
        for p in paths
    )
    (folder / "SHA256SUMS").write_text(sums)
    with ZipFile(folder.with_name(folder.name + ".zip"), "x", ZIP_DEFLATED) as z:
        for path in [*paths, folder / "SHA256SUMS"]:
            z.write(path, path.relative_to(folder.parent))


def compact(w, keys, buckets=240, *, origin=0, detail=None, windows=()):
    """Shared time axis. Preserve both extrema of *each* trace in every
    time bin even for a narrow pulse on an otherwise quiet net."""
    t = w["time"]
    bounds = np.unique(
        np.r_[np.searchsorted(t, np.linspace(t[0], t[-1], buckets + 1)), len(t)]
    )
    indices = [bounds[:-1], bounds[1:] - 1]
    for key in keys:
        v = w[key]
        for op in (np.argmin, np.argmax):
            indices.append([lo + op(v[lo:hi]) for lo, hi in pairwise(bounds)])
    if detail is not None:
        # Preserve the µs-scale contact or noise event through the next
        # supervisor sample, even if the load stays on for many more ticks.
        indices.append(np.flatnonzero((t >= detail - 0.001) & (t <= detail + 0.0041)))
    for start, stop in windows:
        indices.append(np.flatnonzero((t >= start) & (t <= stop)))
    keep = np.unique(np.concatenate(indices))
    return {
        "ms": np.round(1000 * (t[keep] - origin), 9).tolist(),
        **{key: np.round(w[key][keep], 6).tolist() for key in keys},
    }


def traces(p, w, logic):
    if isinstance(p, regen.Regen):
        origin = regen.START
        keys = [
            "v(kfe)",
            "v(bus)",
            "v(x4.store)",
            "v(x4.gate)",
            "i(l.x4.lrd)",
            "i(l.x4.lcap)",
            "v(x4.bias)",
            "i(vregen)",
            "i(lmotor)",
        ]
        if p.branches:
            keys += ["v(main)", "i(lfeed4)"]
        if p.source_ohm is not None:
            keys.append("i(vpack)")
        if p.haa_uf:
            keys += ["v(endpad)", "i(lpad)"]
        if "haa" in p.drives:
            keys += ["v(haa)", "v(hfe)", "i(lmotorhaa)", "i(lmotorhfe)"]
        if p.injection == "all":
            w = {**w, "i(vregen)": w["i(vregen)"] + w["i(vregen1)"] + w["i(vregen2)"]}
        for n in p.added:
            keys += [
                f"i(l.x{n}.lrd)",
                f"v(x{n}.gate)",
                f"i(l.x{n}.lcap)",
                f"v(x{n}.bias)",
            ]
        for node, suffix in zip(p.stubs, p.stub_suffixes, strict=True):
            keys += [f"v({node})", f"i(lstub{suffix})"]
    elif isinstance(p, charge.Charge):
        origin = 0
        keys = [
            "v(vb)",
            "v(mid)",
            "v(bus)",
            "v(pole_a)",
            "v(pole_b)",
            "v(link2b)",
            "v(k2_p)",
            "v(k2_n)",
            "v(clr)",
            "v(drv3)",
            "v(cmd2)",
            "v(c3)",
            "i(vmeter)",
            "i(vf7)",
            "i(vk2)",
            "i(vs2)",
            "v(k2_f)",
            "v(k2_i)",
            "v(k2_lo)",
            "v(k2_hi)",
            "v(mosi)",
            "i(vtest)",
            "v(test_g)",
        ]
    elif isinstance(p, pack.Loss):
        origin = pack.START
        keys = ["v(pack)", "v(clear_n)", "v(uv)", "v(ov)"]
    else:
        origin = pack.ENABLE_US * 1e-6
        keys = ["v(src)", "v(pack)", "v(block)", "i(lw10)", "i(lw12)"]
    if "v(notch)" in w:
        keys.append("v(notch)")
    detail = None
    if logic and (
        p.late_open_ms is not None
        or p.notch_us
        or p.bounce_us
        or p.fault.startswith("k2_open")
    ):
        released = np.flatnonzero((logic["relays"] & 4) == 0)
        if released.size:
            event = p.late_open_ms or 0
            if p.bounce_us:
                event = midpoint.BOUNCE_MS
            elif p.notch_us:
                event = charge.EDGE_MS
            detail = (logic["ms"][released[0]] + event) / 1000
    # Preserve both pulse edges at full resolution when comparing
    # capacitor current with the HAA terminal voltage.
    windows = ()
    if isinstance(p, regen.Regen) and p.haa_uf:
        windows = tuple(
            (edge - 2e-6, edge + (p.edge_us + 5) * 1e-6)
            for edge in (origin, origin + p.ms * 1e-3)
        )
    waves = compact(w, keys, origin=origin, detail=detail, windows=windows)
    if logic:
        waves["logic"] = {
            k: logic[k].tolist()
            for k in (
                "ms",
                "rdy",
                "bus_ready",
                "relays",
                "mid",
                "bus",
                "current",
                "k2_current",
                "k2_final",
                "recheck",
                "probe",
            )
        }
    return waves


def simulate(engine, binary, folder, p):
    logic = None
    if isinstance(p, charge.Charge):
        row, w, logic = charge.solve(engine, binary, p)
        with (folder / "adc" / (p.name + ".csv")).open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(logic)
            writer.writerows(zip(*logic.values(), strict=True))
    elif isinstance(p, regen.Regen):
        row, w = regen.analyze(p, engine.run(regen.deck(p)))
    elif isinstance(p, pack.Loss):
        w = engine.run(pack.loss(p))
        row = pack.loss_metrics(p, w)
        if row["uv_ms"] is not None and abs(row["uv_ms"] - row["ideal_ms"]) > 0.02:
            raise ValueError(f"{p.name}: U13 crossing disagrees with RC solution")
    else:
        w = engine.run(pack.enable(p))
        row = pack.enable_metrics(p, w)
    row.update({k: v for k, v in asdict(p).items() if k != "name"})
    if isinstance(p, regen.Regen):
        row["banks"] = p.intact
    if not p.name.endswith("_fine"):
        waves = traces(p, w, logic)
        (folder / "waves" / (p.name + ".json")).write_text(
            json.dumps(waves, separators=(",", ":"), allow_nan=False)
        )
    return row


def group(p):
    return type(p).__name__.lower()


def inputs():
    paths = [ROOT / "docs/main" / s for s in ("wire_stock.csv", "purchases.csv")]
    for pcb in ("PDB1", "PWR1"):
        src = ROOT / "electronics" / pcb
        paths.extend(
            src / s for s in ("bom.csv", pcb + ".kicad_pcb", pcb + ".kicad_sch")
        )
    paths += [
        charge.FIRMWARE / s
        for s in ("avr.c", "test.c", "supervisor.c", "supervisor.h", "host.py")
    ]
    paths += [
        ROOT / "src" / "tokoguma" / s
        for s in (
            "bus.py",
            "onboard/power.py",
            "onboard/battery.py",
            "onboard/contact.py",
            "onboard/shunt.py",
            "onboard/protection.py",
            "onboard/pwr1_layout.csv",
        )
    ]
    paths += [ROOT / "tools" / s for s in ("export_pdb1.py", "export_pwr1.py")]
    paths += sorted(Path(__file__).parent.glob("*.py"))
    paths.append(Path(__file__).with_name("report.html"))
    return {
        p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest()
        for p in paths
    }


def run(folder, executable, model, jobs):
    files = inputs()
    board.validate()
    cases = matrix(bool(model))
    if len({p.name for p in cases}) != len(cases):
        raise ValueError("duplicate case name")
    if folder.exists() and any(folder.iterdir()):
        raise ValueError(f"{folder}: choose an empty directory")
    engine = Engine(folder / "decks", executable, model)
    (folder / "adc").mkdir()
    (folder / "waves").mkdir()
    ramps = []
    for ti in [False, True] if model else [False]:
        d = regen.ramp(ti)
        w = engine.run(d)
        row = regen.ramp_metrics(w)
        on, off = regen.shunt.thresholds()
        if max(abs(row["on_v"] - on), abs(row["off_v"] - off)) > 0.1:
            raise ValueError(f"{d.name}: check threshold bias")
        ramps.append(dict(case=d.name, static_on_V=on, static_off_V=off, **row))
    write_table(folder / "ramp.csv", ramps)
    with tempfile.TemporaryDirectory() as tmp:
        binary = charge.compile_replay(tmp)

        def task(p):
            return simulate(engine, binary, folder, p)

        # Start the slow vendor models first.
        order = sorted(cases, key=lambda p: not getattr(p, "vendor", False))
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = {pool.submit(task, p): p.name for p in order}
            results = {}
            for n, future in enumerate(as_completed(futures), 1):
                results[futures[future]] = future.result()
                if n % 25 == 0 or n == len(cases):
                    print(f"{n}/{len(cases)} transients", flush=True)

            def repeat(records):
                return pool.map(task, records)

            circuits = {p.name: p for p in cases}
            retries = refine_routes(results, circuits, repeat)
            twins = [
                (p.name,)
                for p in cases
                if p.name in CHECKS and isinstance(p, regen.Regen) and p.extra == "twin"
            ]
            twin_retries = refine(results, circuits, repeat, twins)
    checks = compare(results)
    write_table(folder / "steps.csv", checks)
    # The phase sweep only changes observation of the same RDY train.
    polling = []
    clocks = []
    for p in cases:
        if (
            isinstance(p, charge.Charge)
            and not p.name.endswith("_fine")
            and (p.late_open_ms is not None or p.name == "nominal")
        ):
            with (folder / "adc" / (p.name + ".csv")).open() as f:
                samples = list(csv.DictReader(f))
            if p.name == "nominal":
                clocks = list(timing.clock_sweep(samples, charge.TICK))
                write_table(folder / "timing.csv", clocks)
            sweep = list(
                charge.polling(
                    p,
                    results[p.name],
                    [int(x["ms"]) for x in samples],
                    [int(x["rdy"]) for x in samples],
                )
            )
            polling.extend(sweep)
            results[p.name].update(
                poll_count=len(sweep),
                poll_false=sum(x["false_ready"] for x in sweep),
                poll_max_ms=max(x["exposed_ms"] for x in sweep),
                poll_censored=sum(x["censored"] for x in sweep),
            )
    if polling:
        write_table(folder / "polling.csv", polling)
    for key in sorted({group(p) for p in cases}):
        write_table(
            folder / (key + ".csv"), [results[p.name] for p in cases if group(p) == key]
        )
    if files != inputs():
        raise RuntimeError("source files changed during calculation")
    info = {
        "hardware": "UNTESTED",
        "ngspice": engine.version,
        "tlv1805_sha256": TI_SHA256 if model else None,
        "mass_kg": regen.MASS_KG,
        "pulse_J": regen.PULSE_J,
        "cases": len(cases) - len(CHECKS),
        "half_step_repeats": len(CHECKS),
        "route_refinements": retries,
        "twin_refinements": twin_retries,
        "transient_runs": len(cases) + 4 * len(retries) + 2 * len(twin_retries),
        "polling_replays": len(polling),
        "timing_replays": len(clocks),
        "timing": {
            "edge_ms": charge.EDGE_MS,
            "end_ms": charge.END_MS,
            "bounce_ms": midpoint.BOUNCE_MS,
            "pi_ms": charge.PI_MS,
        },
        "midpoint": midpoint.limits(),
        "ramps": ramps,
        "status": Counter(
            r["status"] for k, r in results.items() if not k.endswith("_fine")
        ),
        "inputs": files,
    }
    (folder / "run.json").write_text(json.dumps(info, indent=2, allow_nan=False) + "\n")
    return info

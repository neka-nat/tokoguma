"""Build an offline comparison of the SPICE runs and optional load studies."""

import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
from urllib.parse import quote

from . import contact_load, pack_decay, pulse_compare
from .spice import burst, cases, regen, run
from .spice.__main__ import QUICK, parse
from .spice.engine import TI_SHA256


class Results:
    """Check the actual bytes used in the comparison and its local links."""

    def __init__(self, folder, inputs):
        self.folder = folder
        self.digests = {}
        for entry in (folder / "SHA256SUMS").read_text().splitlines():
            digest, name = entry.split("  ", 1)
            if name in self.digests:
                raise ValueError(f"{folder}: duplicate digest for {name}")
            self.digests[name] = digest
        self.info = json.loads(self.read("run.json"))
        if self.info["hardware"] != "UNTESTED" or self.info["inputs"] != inputs:
            raise ValueError(f"{folder}: unexpected hardware status or stale inputs")

    def read(self, name, *, check_only=False):
        path = self.folder / name
        with path.open("rb") as stream:
            if check_only:
                digest = hashlib.file_digest(stream, "sha256")
                data = None
            else:
                data = stream.read()
                digest = hashlib.sha256(data)
        if self.digests.get(name) != digest.hexdigest():
            raise ValueError(f"{path}: missing or incorrect SHA-256")
        return data

    def rows(self, name, expected, suffix):
        result = {}
        reader = csv.DictReader(io.StringIO(self.read(name).decode("utf-8-sig")))
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(
            reader.fieldnames
        ):
            raise ValueError(f"{name}: missing or duplicate header")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{name}: malformed row {reader.line_num}")
            key = row["case"]
            if key in result or key not in expected:
                raise ValueError(f"{name}: duplicate or unexpected case {key}")
            parsed = {k: parse(v) for k, v in row.items()}
            if any(
                isinstance(v, float) and not math.isfinite(v) for v in parsed.values()
            ):
                raise ValueError(f"{name}: nonfinite value in {key}")
            result[key] = parsed
        if expected != result.keys():
            raise ValueError(f"{name}: incomplete case list")
        return {k: r for k, r in result.items() if not k.endswith(suffix)}


def subset(rows, keys, fields, *, optional=()):
    """Only numeric measurements and known circuit labels go into the tables."""
    result = {}
    for key in keys:
        result[key] = {}
        for field in fields.split():
            value = rows[key][field]
            if not (value is None and field in optional) and not isinstance(
                value, float
            ):
                raise ValueError(f"{key}: invalid measurement for {field}")
            result[key][field] = value
    return result


def route_steps(info, rows, circuits, paired):
    """Replay the halving history before pairing the peak currents."""
    steps = {key: circuits[key].step_us for key in paired}
    refined = set()
    for retry in info["route_refinements"]:
        key = retry["with_pad"]
        if (
            paired[key] != retry["without_pad"]
            or retry["base_us"] != steps[key]
            or retry["fine_us"] != steps[key] / 2
        ):
            raise ValueError(f"{key}: inconsistent refinement")
        steps[key] /= 2
        refined.add(key)
    for key, control in paired.items():
        if rows[key]["step_us"] != steps[key] or rows[control]["step_us"] != steps[key]:
            raise ValueError(f"{key}: unmatched timestep")
    return len(refined)


def twin_steps(info, rows, circuits):
    """Account for the retries of individual two-path circuits."""
    steps = {
        k: p.step_us
        for k, p in circuits.items()
        if k in cases.CHECKS and isinstance(p, regen.Regen) and p.extra == "twin"
    }
    refined = set()
    for retry in info["twin_refinements"]:
        k = retry["case"]
        if (
            k not in steps
            or retry["base_us"] != steps[k]
            or retry["fine_us"] != steps[k] / 2
            or steps[k] <= 0.025
        ):
            raise ValueError(f"{k}: inconsistent refinement")
        steps[k] /= 2
        refined.add(k)
    for k, step in steps.items():
        if rows[k]["step_us"] != step:
            raise ValueError(f"{k}: unmatched timestep")
    return len(refined)


def verify_banks(trial, row):
    """Do not let combined numbers hide unequal sharing or a lost bank."""
    expected = 2 if trial.second else 1
    second = row["second_rd_W"]
    if (
        row["branch_count"] != expected
        or row["cap_count"] != expected * len(trial.bank)
        or (row["secondary_corner"] or "") != trial.second
        or (second is None) != (expected == 1)
        or not math.isclose(row["rd_W"], row["first_rd_W"] + (second or 0))
    ):
        raise ValueError(f"{trial.circuit.name}: inconsistent branches")
    if expected == 2 and not math.isclose(
        row["each_parallel_W"], max(row["first_rd_W"], second) / trial.circuit.rd_count
    ):
        raise ValueError(f"{trial.circuit.name}: incorrect branch power")


def collect(spice, braking):
    inputs = run.inputs()
    a, b = Results(spice, inputs), Results(braking, inputs)
    model = a.info["tlv1805_sha256"]
    if (
        model not in (None, TI_SHA256)
        or a.info["ngspice"] != b.info["ngspice"]
        or a.info["pulse_J"] != b.info["pulse_J"]
        or a.info["pulse_J"] != regen.PULSE_J
    ):
        raise ValueError("incompatible models, ngspice versions or pulse energies")
    matrix = cases.matrix(bool(model))
    groups = {
        key: a.rows(
            key + ".csv", {p.name for p in matrix if run.group(p) == key}, "_fine"
        )
        for key in ("regen", "charge", "loss", "enable")
    }
    trials = {t.circuit.name: t for t in burst.comparisons()}
    repeated = b.rows(
        "summary.csv", set(trials) | {k + "_coarse" for k in trials}, "_coarse"
    )
    for key, trial in trials.items():
        verify_banks(trial, repeated[key])
    if (
        a.info["cases"] != sum(map(len, groups.values()))
        or a.info["half_step_repeats"] != len(cases.CHECKS)
        or a.info["transient_runs"]
        != len(matrix)
        + 4 * len(a.info["route_refinements"])
        + 2 * len(a.info["twin_refinements"])
        or b.info["cases"] != len(repeated)
        or b.info["repeats"] != len(repeated)
        or b.info["solver_runs"] != 2 * (len(repeated) + len(b.info["refinements"]))
        or b.info["pulses_per_run"] != burst.COUNT
    ):
        raise ValueError("inconsistent run counts")
    for page in ("quick.html", "index.html"):
        a.read(page, check_only=True)
    pack_decay.compare_loss(groups["loss"])
    g = groups["regen"]
    paired = cases.ROUTES
    circuits = {p.name: p for p in matrix}
    refined = route_steps(a.info, g, circuits, paired)
    twin_refined = twin_steps(a.info, g, circuits)
    twins = [k for k in g if k.startswith(("twin_", "pair_mpt_"))]
    routes = [k for k in twins if k.startswith(("twin_ok_", "twin_hfe_", "twin_kfe_"))]
    edge = [k for k in g if k.startswith("split_edge_")]
    examples = [
        "split_mpt_esr_hfe_0",
        "split_pad_hfe_0_10",
        "split_edge_0.1",
        "split_edge_1.98_5_40_0",
        "split_edge_2.42_5_40_0",
        "work_cut_700",
        "split_mpt_kfe_W3_42",
        "split_mpt_lost_kfe_kfe_W3_42",
        "split_mpt_open",
        "split_mpt_stress",
    ]
    regen_keys = sorted(
        set(examples + edge + twins) | set(paired) | set(paired.values())
    )
    transient = subset(
        g,
        regen_keys,
        "max_V limit_ms harness_A stub_A pad_A pad_V_us pad_k0_V2_us input_J "
        "motor_uf initial extra_esr haa_uf haa_esr haa_nh edge_us step_us",
        optional=(
            "limit_ms",
            "stub_A",
            "pad_A",
            "pad_V_us",
            "pad_k0_V2_us",
            "extra_esr",
        ),
    )
    for key, row in transient.items():
        for field in ("cut", "injection", "fault"):
            label = getattr(circuits[key], field)
            if (g[key][field] or "") != label:
                raise ValueError(f"{key}: inconsistent {field}")
            row[field] = label
    for key, row in subset(
        g,
        twins,
        "tap_A extra_J spare_J kfe2_J hfe2_J",
        optional=("spare_J", "kfe2_J", "hfe2_J"),
    ).items():
        for name, field in (
            ("extra", "extra_J"),
            ("spare", "spare_J"),
            ("kfe2", "kfe2_J"),
            ("hfe2", "hfe2_J"),
        ):
            if (name in circuits[key].added) != (row[field] is not None):
                raise ValueError(f"{key}: unexpected bank for {field}")
        transient[key].update(row)
    charge = [
        "bypass_end_edge_2",
        "end_edge_2",
        "mid_left_1321",
        "mid_left_edge_5",
        "mid_left_edge_2",
        "mid_left_1337",
        "pi_load_670_5",
        "mid_leak_39_300",
        "mid_leak_39_330",
    ]
    return {
        "version": a.info["ngspice"],
        "cases": a.info["cases"],
        "half": a.info["half_step_repeats"],
        "refined": refined,
        "ti": bool(model),
        "energy": a.info["pulse_J"],
        "pulses": b.info["pulses_per_run"],
        "quick": sorted(QUICK & set().union(*groups.values())),
        "limit": regen.V_LIMIT,
        "target": regen.V_TARGET,
        "mks": regen.MKS2_SLOPE,
        "tdk": regen.B32522_SLOPE,
        "k0": regen.B32522_K0,
        "charge": subset(
            groups["charge"],
            charge,
            "poll_false poll_count poll_max_ms poll_censored trip_ms u17_delay_us",
            optional=("trip_ms", "u17_delay_us"),
        ),
        "boot": subset(
            groups["charge"],
            [
                "cap_pad_42_23",
                "cap_pad_42_24",
                *[p.name for p in cases.redundant_startup()],
            ],
            "total_mf k2_ms trip_ms fault_code volts w11 source_ohm motor_w motor_a "
            "peak_A w11_J f7_A2s min_vb_V k2_peak_A",
            optional=("k2_ms", "trip_ms"),
        ),
        "decay": pack_decay.sensitivity(),
        "loss": subset(
            groups["loss"],
            ["loss_10_0", "loss_10_3"],
            "clear_ms min_pack_V",
            optional=("clear_ms",),
        ),
        "enable": subset(
            groups["enable"],
            ["start_large_1", "start_large_1000"],
            "rise_us open_peak_V peak_A",
        ),
        "paired": paired,
        "twin_routes": routes,
        "twin_refined": twin_refined,
        "examples": examples,
        "edge": edge,
        "regen": transient,
        "burst": subset(
            repeated,
            repeated,
            "hz ms nominal_uF cap_count peak_V "
            "equiv_A lower_step_A rated_A feed_ohm active_rd_count parallel_rd_each_ohm "
            "each_parallel_W each_parallel_peak_W each_parallel_max_J rd_W "
            "branch_count first_rd_W second_rd_W",
            optional=(
                "second_rd_W",
                "parallel_rd_each_ohm",
                "each_parallel_W",
                "each_parallel_peak_W",
                "each_parallel_max_J",
            ),
        ),
    }


def pulse_results(folder, version):
    result = Results(folder, pulse_compare.inputs())
    models = {p.name: p for p in pulse_compare.pulses()}
    starts = {p.name: p for p in pulse_compare.starts()}
    trials = {t.circuit.name: t for t in pulse_compare.repeated()}
    counts = len(models), len(starts), len(trials)
    info = result.info
    if (
        info["ngspice"] != version
        or (info["single_pulses"], info["starts"], info["trains"]) != counts
        or info["pulses_per_train"] != burst.COUNT
        or info["half_step_repeats"] != sum(counts)
        or info["paired_runs"] != 2 * (sum(counts) + len(info["refinements"]))
    ):
        raise ValueError("inconsistent pulse run")

    def read(filename, expected, suffix="_fine"):
        return result.rows(
            filename, set(expected) | {k + suffix for k in expected}, suffix
        )

    rows = read("regen.csv", models)
    hot = read("braking.csv", trials, "_coarse")
    for key, t in trials.items():
        verify_banks(t, hot[key])
    for key, p in models.items():
        r = rows[key]
        if (
            (r["fault"] or "") != p.fault
            or (r["cut"] or "") != p.cut
            or r["injection"] != p.injection
            or (r["extra"] or "") != p.extra
            or not math.isclose(r["axis_W"] * p.ms * len(p.sources), 1000 * p.joules)
            or any(
                r[k] != getattr(p, k)
                for k in (
                    "joules",
                    "ms",
                    "initial",
                    "parallel_rd",
                    "extra_feed",
                    "motor_uf",
                    "haa_uf",
                    "haa_esr",
                    "haa_nh",
                    "stub_mm",
                    "bias_uf",
                    "edge_us",
                    "extra_esr",
                    "extra_parallel",
                )
            )
        ):
            raise ValueError(f"{key}: inconsistent input pulse or circuit")
    single = subset(
        rows,
        rows,
        "axis_W ms joules max_V input_J limit_ms peak_us gate_us haa_before_V "
        "haa_fall_V tap_A stub_A pad_A pad_A2s",
        optional=(
            "limit_ms",
            "gate_us",
            "haa_fall_V",
            "tap_A",
            "stub_A",
            "pad_A",
            "pad_A2s",
        ),
    )
    for key, p in models.items():
        if p.extra:
            single[key].update(
                groups=2 if p.extra == "twin" else 1,
                rd=p.parallel_rd,
                feed=p.extra_feed,
                pad=p.haa_uf,
                esr=p.haa_esr,
                lead=p.stub_mm,
                bias=p.bias_uf,
            )
    return {
        "single": single,
        "starts": subset(
            read("charge.csv", starts),
            starts,
            "volts total_mf k2_ms trip_ms peak_A w11_J",
            optional=("k2_ms", "trip_ms"),
        ),
        "hot": subset(
            hot,
            hot,
            "ms peak_V lower_step_A rated_A each_parallel_W each_parallel_peak_W",
        ),
        "count": sum(counts),
    }


def contact_results(folder, version):
    result = Results(folder, contact_load.inputs())
    tail = list(contact_load.turnoff_cases())
    models = {p.name: p for p in [*contact_load.loads(), *tail]}
    if (
        result.info["ngspice"] != version
        or result.info["cases"] != len(models)
        or result.info["half_step_repeats"] != len(models)
        or result.info["start_ms"] != contact_load.START
        or result.info["end_ms"] != contact_load.END
        or result.info["return_ms"] != contact_load.RETURN
        or result.info["turnoff_cases"] != len(tail)
    ):
        raise ValueError("inconsistent K2 load run")
    rows = result.rows(
        "charge.csv", set(models) | {k + "_fine" for k in models}, "_fine"
    )
    for k, p in models.items():
        if any(
            rows[k][f] != getattr(p, f)
            for f in (
                "k2_mohm",
                "step_a",
                "return_step_ma",
                "backfeed_ma",
                "late_open_ms",
                "late_pole",
                "mf",
                "sense_corner",
                "volts",
                "adc_error",
                "motor_a",
                "contact_ohm",
            )
        ):
            raise ValueError(f"{k}: inconsistent K2 resistance or load")
    for p in tail:
        r = rows[p.name]
        if r["pi_ms"] is None:
            if r["check_ms"] is not None or r["trip_ms"] is None:
                raise ValueError(f"{p.name}: inconsistent pre-qualification trip")
            continue
        if (
            r["check_ms"] != r["probe_end_ms"] + contact_load.charge.TICK
            or r["check_ms"] >= r["pi_ms"]
            or r["pb3_code"] not in range(8)
            or r["excess"] != r["drop3"] - max(r["drop1"], r["drop2"])
        ):
            raise ValueError(f"{p.name}: inconsistent turn-off observations")
    return subset(
        rows,
        rows,
        "k2_mohm step_a volts adc_error pi_ms pi_drop_ms trip_ms "
        "proof_A right_W right_J estimate_mohm load_peak_A "
        "check_ms pb3_code drop1 drop2 drop3 excess",
        optional=(
            "pi_ms",
            "pi_drop_ms",
            "trip_ms",
            "right_W",
            "right_J",
            "estimate_mohm",
            "load_peak_A",
            "check_ms",
            "pb3_code",
            "drop1",
            "drop2",
            "drop3",
            "excess",
        ),
    )


def write_report(spice, braking, out, pulses=None, contacts=None):
    folders = {"spice": spice, "braking": braking}
    if pulses is not None:
        folders["pulse_dir"] = pulses
    if contacts is not None:
        folders["contact_dir"] = contacts
    if out.suffix.lower() != ".html" or any(
        out.resolve().is_relative_to(d.resolve()) for d in folders.values()
    ):
        raise ValueError("choose a new HTML file outside the results directories")
    if out.exists():
        raise FileExistsError(out)
    data = collect(spice, braking)
    if pulses is not None:
        data["pulse"] = pulse_results(pulses, data["version"])
    if contacts is not None:
        data["contact_load"] = contact_results(contacts, data["version"])
    for key, folder in folders.items():
        relative = Path(os.path.relpath(folder.resolve(), out.resolve().parent))
        data[key] = quote(relative.as_posix())
    payload = json.dumps(
        data, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as stream:
        stream.write(template.replace("PAYLOAD", payload.replace("<", r"\u003c")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spice", type=Path, default=Path("out/spice"))
    parser.add_argument("--braking", type=Path, default=Path("out/braking"))
    parser.add_argument(
        "--pulses", type=Path, help="optional output of tools.pulse_compare"
    )
    parser.add_argument(
        "--contacts", type=Path, help="optional output of tools.contact_load"
    )
    parser.add_argument("--out", type=Path, default=Path("out/power-review.html"))
    args = parser.parse_args()
    try:
        write_report(args.spice, args.braking, args.out, args.pulses, args.contacts)
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    print(f"Hardware UNTESTED. {args.out}")


if __name__ == "__main__":
    main()

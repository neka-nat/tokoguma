"""Offline only. No instrument, relay, firmware or network access."""

import argparse
import csv
import json
from html import escape
from pathlib import Path

from .run import archive, output_path, run

# Keep a small offline companion for the examples linked from the report.
QUICK = {
    "xt5",
    "width_fast_5",
    "pair_fast",
    "axis_upstream_cut",
    "spread_hfe_W2",
    "work_cut_250",
    "split_all_W1_0",
    "split_bias_492_737",
    "split_pair_470",
    "split_terminal_all_1",
    "split_stress",
    "split_220_all_W1_0",
    "split_220_kfe_W3_42",
    "split_220_fault_500",
    "split_220_fault_700",
    "split_220_bias",
    "split_quad_standard_feed",
    "split_quad_all_W1_0",
    "split_quad_fault_kfe_W3_42",
    "split_quad_open",
    "cap_quad_42_25",
    "cap_quad_42_26",
    "cap_mpt_42_23",
    "cap_mpt_42_24",
    "split_quad_fault_all_W1_0",
    "split_mpt_all_W1_0",
    "split_mpt_lost_kfe_all_W1_0",
    "split_mpt_five_hfe_1u_0",
    "split_mpt_stress",
    "split_mpt_open",
    "work_cut_700",
    "twin_kfe_1_32.5_all_W1_0",
    "twin_hfe_1_32.5_all_W1_0",
    "twin_kfe_4.7_195_kfe_W3_42",
    "twin_ok_1_32.5_kfe_W3_42",
    "twin_ok_4.7_195_kfe_W3_42",
    "twin_fault_leg_open_42",
    "twin_fault_extra_open_42",
    "twin_skew_kfe_ok_42",
    "twin_stress_ok_42",
    "twin_stress_kfe_lost_42",
    "pair_mpt_ok_42",
    "pair_mpt_stub_open_42",
    "cap_twin_42_19",
    "cap_twin_42_20",
    "cap_twin_slow_4.3_22",
    "cap_twin_slow_4.3_23",
    "cap_twin_peak_4.3_22",
    "cap_twin_load_42_4.3_0.3_22_0",
    "cap_twin_load_32_4.3_0.3_20_0",
    "cap_twin_load_42_4.3_0.15_20_24",
    "twin_8r2_42",
    "twin_two_0",
    "twin_stress_leg_open_42",
    "twin_stress_extra_open_42",
    "split_mpt_kfe_W3_42",
    "split_mpt_lost_kfe_kfe_W3_42",
    "start_large_1",
    "loss_10_0",
    "split_route_hfe_1_6.5_all_W2_0",
    "split_route_kfe_1_6.5_kfe_W3_42",
    "split_edge_0.1",
    "split_edge_0.3",
    "split_edge_0.5",
    "split_edge_1.98_5_40_0",
    "split_edge_2.42_5_40_0",
    "split_mpt_esr_kfe_0",
    "split_mpt_esr_hfe_42",
    "split_mpt_esr_kfe_42",
    "split_pad_kfe_0_10",
    "split_pad_hfe_42_10",
    "split_pad_kfe_42_10",
    "split_mpt_esr_hfe_0",
    "split_pad_hfe_0_10",
    "cap_pad_42_23",
    "cap_pad_42_24",
    "split_kfe_W3_42",
    "filter_90_2200",
    "xt10_ti",
    "filter_90_2200_ti",
    "k2_32_32",
    "nominal",
    "return_55",
    "return_55_healthy",
    "weld_0",
    "test_load_open_4",
    "test_leg_short_4",
    "pickup_23",
    "edge_2.2_300",
    "edge_2.2_2",
    "edge_2.2_5",
    "load_edge_670_2.31_10",
    "load_edge_670_2.31_5",
    "feed_-1_65",
    "feed_-1_75",
    "feed_0_75",
    "mid_left_1335",
    "mid_left_1337",
    "mid_left_edge_2",
    "mid_left_edge_5",
    "bypass_end_edge_2",
    "mid_left_1321",
    "mid_leak_39_300",
    "mid_leak_39_330",
    "mid_after_1373",
    "mid_bounce_2.2_5",
    "mid_bounce_2.2_10",
    "mid_delay_100_125",
    "cap470_42_25",
    "cap470_42_26",
    "cap220_42_25",
    "cap220_42_26",
    "end_edge_2",
    "end_edge_5",
    "end_load_216_5",
    "pi_load_670_5",
    "notch_2.09_2",
    "standby_32_20_984",
    "bound_42_26",
    "bound_42_27",
    "loss_10_3",
    "long",
    "start_stiff_1",
    "start_large_1000",
}


def parse(value):
    if not value:
        return None
    if value in ("True", "False"):
        return value == "True"
    try:
        return float(value)
    except ValueError:
        return value


def report(folder):
    info = json.loads((folder / "run.json").read_text())
    rows = {}
    waves = {}
    for group in ("regen", "charge", "loss", "enable"):
        with (folder / (group + ".csv")).open(encoding="utf-8-sig") as stream:
            rows[group] = [
                {k: parse(v) for k, v in row.items()}
                for row in csv.DictReader(stream)
                if not row["case"].endswith("_fine")
            ]
        for row in rows[group]:
            k = row["case"]
            if k in waves:
                raise ValueError(f"duplicate waveform {k}")
            waves[k] = folder / "waves" / (k + ".json")
    if len(waves) != info["cases"]:
        raise ValueError("incomplete waveform set")
    template = Path(__file__).with_name("report.html").read_text()
    for name, selected in (("index", waves.keys()), ("quick", QUICK & waves.keys())):
        data = json.dumps(
            {
                "info": info,
                "rows": {
                    k: [r for r in v if r["case"] in selected] for k, v in rows.items()
                },
            },
            separators=(",", ":"),
            allow_nan=False,
        )
        # The full run exceeds the single-string limit in some browsers.
        # Stream one JSON block per case. Only decode the selected trace.
        first, last = template.split("WAVEFORMS")
        with (folder / f"{name}.html").open("w", encoding="utf-8") as stream:
            stream.write(first.replace("PAYLOAD", data.replace("<", "\\u003c")))
            for key, path in waves.items():
                if key not in selected:
                    continue
                raw = path.read_text()
                trace = json.loads(raw)
                if not trace.get("ms"):
                    raise ValueError(f"empty waveform {key}")
                stream.write(
                    f'<script id="trace-{escape(key)}" type="application/json">'
                    + raw.replace("<", "\\u003c")
                    + "</script>\n"
                )
            stream.write(last)
    archive(folder)


def main():
    parser = argparse.ArgumentParser(
        description="PWR1 / PDB1 offline transient screens"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("out/spice"),
        help="empty directory for results",
    )
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--ngspice", default="ngspice")
    parser.add_argument(
        "--tlv1805", type=Path, help="optional original TI SNOM764 tlv1805.lib"
    )
    args = parser.parse_args()
    folder = output_path(parser, args.out)
    if not 1 <= args.jobs <= 16:
        parser.error("use 1 to 16 workers")
    info = run(folder, args.ngspice, args.tlv1805, args.jobs)
    report(folder)
    print(
        f"{info['cases']} cases, {info['half_step_repeats']} repeats, {len(info['ramps'])} ramps"
    )
    print(f"Hardware UNTESTED. {folder / 'index.html'}")
    print(f"Examples only. {folder / 'quick.html'}")
    print(folder.with_name(folder.name + ".zip"))


if __name__ == "__main__":
    main()
